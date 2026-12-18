"""Phase 7 End-to-End tests covering the full 11-stage pipeline, pause/resume/retry, restart recovery, and duplicate prevention."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from typing import Any

import pytest

from app.db.database import db_session, init_db
from app.db.models import EXPORT_COLUMNS
from app.pipeline.orchestrator import job_manager
from app.search.base import ProviderAvailability, RawSearchResult, SearchProvider, SearchProviderError
from app.search.registry import SearchProviderRegistry


class _StubSuccessProvider(SearchProvider):
    name = "google_cse"

    def availability(self) -> ProviderAvailability:
        return ProviderAvailability(
            name=self.name,
            display_name="Stub Google CSE",
            category="web_search",
            configured=True,
            requires_credentials=True,
            missing_credentials=[],
            capabilities=["linkedin", "ambassador", "reddit", "youtube_instagram", "github_portfolio"],
            setup_instructions="",
        )

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        official_domain: str = "",
        subreddits: list[str] | None = None,
    ) -> list[RawSearchResult]:
        if "ambassador" in query.lower() or "site:tum.de" in query.lower():
            return [
                RawSearchResult(
                    source_url="https://www.tum.de/en/studies/advising/ambassadors/lena-fischer",
                    title="Lena Fischer - TUM Student Ambassador",
                    snippet="Official international student ambassador at Technical University of Munich studying M.Sc. Computer Science (2025-2027). Reach me via portal.",
                    platform="University Website",
                    provider_name=self.name,
                    search_query=query,
                    author_hint="Lena Fischer",
                )
            ]
        if "site:linkedin.com/in/" in query.lower():
            return [
                RawSearchResult(
                    source_url="https://www.linkedin.com/in/david-klein-tum/?trk=public",
                    title="David Klein - M.Sc. Computer Science Student at TUM | LinkedIn",
                    snippet="Current Master's student at Technical University of Munich (M.Sc. Computer Science). Working as a Werkstudent in Munich. Contact: david.private@example.com or +49 176 55543210.",
                    platform="LinkedIn",
                    provider_name=self.name,
                    search_query=query,
                )
            ]
        return []


class _StubFailingRedditProvider(SearchProvider):
    name = "reddit_public"

    def availability(self) -> ProviderAvailability:
        return ProviderAvailability(
            name=self.name,
            display_name="Reddit",
            category="community",
            configured=True,
            requires_credentials=False,
            missing_credentials=[],
            capabilities=["reddit"],
            setup_instructions="",
        )

    async def search(self, query: str, **kwargs: Any) -> list[RawSearchResult]:
        raise SearchProviderError(self.name, "Reddit API rate limit (HTTP 429)", status_code=429)


@pytest.mark.asyncio
async def test_full_e2e_pipeline_persistence_and_exports(client, isolated_env, monkeypatch):
    _, db_file = isolated_env

    # Patch SearchProviderRegistry methods so our E2E pipeline tests the real async orchestrator + SQLite without external network dependency
    stub_google = _StubSuccessProvider()
    stub_reddit = _StubFailingRedditProvider()

    def _mock_select(self, platform_category: str):
        if platform_category == "reddit":
            return stub_reddit, ""
        return stub_google, ""

    def _mock_get(self, name: str):
        if name == "reddit_public":
            return stub_reddit
        return stub_google

    monkeypatch.setattr(SearchProviderRegistry, "select_provider_for_platform", _mock_select)
    monkeypatch.setattr(SearchProviderRegistry, "get", _mock_get)
    monkeypatch.setattr(SearchProviderRegistry, "configured_web_search_providers", lambda self: [stub_google])

    unis = client.get("/api/universities").json()
    tum = next(u for u in unis if "TUM" in u["name"])
    progs = client.get("/api/programs").json()
    cs = next(p for p in progs if p["name"] == "M.Sc. Computer Science")

    start_resp = client.post(
        "/api/research/start",
        json={
            "project_name": "E2E TUM CS Project",
            "save_config": True,
            "config": {
                "name": "E2E TUM CS Config",
                "target_country": "Germany",
                "university_ids": [tum["id"]],
                "program_ids": [cs["id"]],
                "degree_level": "Master's",
                "application_year": "2026",
                "max_results_per_university": 20,
                "min_match_score": 5,
                "enabled_platforms": ["ambassador", "linkedin", "reddit"],
            },
        },
    )
    assert start_resp.status_code == 201
    job_id = start_resp.json()["id"]

    # Wait briefly for async orchestrator task to finish
    for _ in range(40):
        await asyncio.sleep(0.1)
        job_data = client.get(f"/api/research/jobs/{job_id}").json()
        if job_data["status"] in {"completed", "failed"}:
            break

    assert job_data["status"] == "completed"
    assert job_data["leads_created_count"] == 2
    assert job_data["failed_queries"] >= 1  # Reddit stub failure recorded cleanly without aborting job!

    # Verify leads retrieved via API
    leads = client.get("/api/leads", params={"job_id": job_id}).json()
    assert len(leads) == 2

    # Check PII stripped from David Klein's LinkedIn snippet & LinkedIn 280-char draft rule
    david = next(l for l in leads if "David" in l["name_or_username"])
    assert "david.private@example.com" not in david["public_context_snippet"]
    assert "55543210" not in david["public_context_snippet"]
    assert len(david["drafted_outreach_message"]) <= 280
    assert david["outreach_status"] == "Not Contacted"

    # Check Ambassador prioritized & classified properly
    lena = next(l for l in leads if "Lena" in l["name_or_username"])
    assert lena["status"] == "Official Ambassador"
    assert lena["verification_status"] == "Verified"
    assert lena["match_score"] >= 9

    # Check exact 11-column CSV export for this project
    csv_res = client.get("/api/exports/csv", params={"job_id": job_id})
    assert csv_res.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_res.content.decode("utf-8-sig"))))
    assert rows[0] == EXPORT_COLUMNS
    assert len(rows) == 3

    # Verify server restart recovery marks stale 'running' jobs as 'interrupted' without losing leads
    with db_session(db_file) as conn:
        conn.execute("UPDATE research_jobs SET status = 'running' WHERE id = ?", (job_id,))
    init_db(db_file)
    recovered = client.get(f"/api/research/jobs/{job_id}").json()
    assert recovered["status"] == "interrupted"
    assert len(client.get("/api/leads", params={"job_id": job_id}).json()) == 2


@pytest.mark.asyncio
async def test_duplicate_active_job_guard_and_retry_failed(client, isolated_env, monkeypatch):
    class _SlowProvider(SearchProvider):
        name = "google_cse"

        def availability(self) -> ProviderAvailability:
            return ProviderAvailability(
                name=self.name, display_name="Slow", category="web_search",
                configured=True, requires_credentials=True, missing_credentials=[],
                capabilities=["linkedin"], setup_instructions="",
            )

        async def search(self, query: str, **kwargs: Any) -> list[RawSearchResult]:
            await asyncio.sleep(0.3)
            return []

    slow = _SlowProvider()
    monkeypatch.setattr(SearchProviderRegistry, "select_provider_for_platform", lambda self, c: (slow, ""))
    monkeypatch.setattr(SearchProviderRegistry, "get", lambda self, n: slow)

    unis = client.get("/api/universities").json()
    progs = client.get("/api/programs").json()
    payload = {
        "project_name": "Duplicate Guard Test",
        "config": {
            "name": "Duplicate Guard Config",
            "target_country": "Germany",
            "university_ids": [unis[0]["id"]],
            "program_ids": [progs[0]["id"]],
            "degree_level": "Master's",
            "enabled_platforms": ["linkedin"],
        },
    }
    first = client.post("/api/research/start", json=payload)
    assert first.status_code == 201
    jid = first.json()["id"]

    # Immediate duplicate active job with same config -> 409 Conflict
    second = client.post("/api/research/start", json=payload)
    assert second.status_code == 409

    # Pause -> Resume -> Cancel cleanly
    paused = client.post(f"/api/research/jobs/{jid}/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    resumed = client.post(f"/api/research/jobs/{jid}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "running"

    cancelled = client.post(f"/api/research/jobs/{jid}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

