"""Phase 2 tests: modular search registry, missing credential diagnostics, and dynamic query generator."""

from __future__ import annotations

import pytest

from app.search.base import SearchProviderError
from app.search.google_cse import GoogleCseProvider
from app.search.query_generator import QueryGenerator
from app.search.registry import SearchProviderRegistry
from app.search.university_pages import OfficialUniversityPageProvider


def test_integrations_report_missing_credentials_clearly(client):
    res = client.get("/api/integrations")
    assert res.status_code == 200
    data = res.json()
    assert data["web_search_ready"] is False
    assert data["llm_ready"] is False
    assert len(data["unavailable_features"]) >= 2
    # Secret values must never appear
    for k in data["keys"]:
        if k["is_secret"]:
            assert k["value_preview"] is None


@pytest.mark.asyncio
async def test_query_generator_diversity_aliases_and_priority(isolated_env):
    settings, _ = isolated_env
    gen = QueryGenerator()
    universities = [
        {
            "id": "u1",
            "name": "Technical University of Munich (TUM)",
            "aliases": ["TUM", "Technical University of Munich", "TU München"],
            "official_domain": "tum.de",
            "subreddits": ["tum", "masters_germany"],
            "ambassador_urls": [],
        },
        {
            "id": "u2",
            "name": "RWTH Aachen University",
            "aliases": ["RWTH", "RWTH Aachen"],
            "official_domain": "rwth-aachen.de",
            "subreddits": ["rwth", "masters_germany"],
            "ambassador_urls": [],
        },
    ]
    programs = [
        {
            "id": "p1",
            "name": "M.Sc. Computer Science",
            "department_keywords": ["Computer Science", "Informatics", "Informatik"],
        }
    ]

    queries = await gen.generate_for_job(
        universities=universities,
        programs=programs,
        degree_level="Master's",
        enabled_platforms=["linkedin", "ambassador", "reddit", "youtube_instagram", "github_portfolio"],
        research_interests="Machine Learning",
        application_year="2026",
        use_llm=False,
    )

    assert len(queries) >= 16
    # Highest priority should be official ambassadors (10)
    assert queries[0].platform_category == "ambassador"
    assert queries[0].priority == 10
    # Different universities produce distinct queries
    tum_queries = {q.query_text for q in queries if q.university_id == "u1"}
    rwth_queries = {q.query_text for q in queries if q.university_id == "u2"}
    assert tum_queries.isdisjoint(rwth_queries)
    # LinkedIn X-Ray queries exist
    assert any("site:linkedin.com/in/" in q.query_text for q in queries)
    # Ambassador queries target official domain
    assert any("site:tum.de" in q.query_text for q in queries)
    assert any("site:rwth-aachen.de" in q.query_text for q in queries)


@pytest.mark.asyncio
async def test_missing_credentials_produce_explicit_error_not_fake_results(isolated_env):
    settings, _ = isolated_env
    provider = GoogleCseProvider(settings)
    assert provider.availability().configured is False
    with pytest.raises(SearchProviderError) as exc:
        await provider.search("site:linkedin.com/in/ TUM")
    assert "GOOGLE_CSE_API_KEY" in exc.value.missing_credentials

    registry = SearchProviderRegistry(settings)
    prov, reason = registry.select_provider_for_platform("linkedin")
    assert prov is None
    assert "Web Search API" in reason


def test_official_university_html_extractor_sanitizes_pii():
    html = """
    <html><head><title>TUM Student Ambassadors</title></head>
    <body>
      <article>
        <h3>Lukas Weber - M.Sc. Informatics Ambassador</h3>
        <p>Hi! I am a current M.Sc. Informatics student ambassador at Technical University of Munich. Contact: lukas@example.com or +49 170 9876543.</p>
        <a href="/ambassadors/lukas">Profile</a>
      </article>
    </body></html>
    """
    provider = OfficialUniversityPageProvider()
    extracted = provider._extract_public_ambassador_entries(
        "https://www.tum.de/en/studies/advising/ambassadors",
        html,
        "site:tum.de student ambassador",
        "tum.de",
    )
    assert len(extracted) >= 1
    assert extracted[0].platform == "University Website"
    assert "lukas@example.com" not in extracted[0].snippet
    assert "9876543" not in extracted[0].snippet
    assert extracted[0].source_url.startswith("https://www.tum.de/")
