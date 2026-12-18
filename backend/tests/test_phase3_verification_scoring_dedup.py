"""Phase 3 tests: profile verification, anti-hallucination guardrails, scoring rubric, and deduplication."""

from __future__ import annotations

import pytest

from app.db.database import db_session
from app.pipeline.deduplicator import merge_leads_manually, upsert_lead_with_dedup
from app.pipeline.scorer import RelevanceScorer
from app.pipeline.verifier import ProfileVerifier
from app.search.base import RawSearchResult


TUM_UNI = {
    "id": "u-tum",
    "name": "Technical University of Munich (TUM)",
    "aliases": ["TUM", "Technical University of Munich", "TU München"],
    "official_domain": "tum.de",
}

CS_PROG = {
    "id": "p-cs",
    "name": "M.Sc. Computer Science",
    "department_keywords": ["Computer Science", "Informatics", "Informatik"],
}


@pytest.mark.asyncio
async def test_verifier_anti_hallucination_and_reddit_rule(isolated_env):
    verifier = ProfileVerifier()

    # 1. Strong LinkedIn profile -> Verified
    li_res = RawSearchResult(
        source_url="https://de.linkedin.com/in/anna-schmidt-tum",
        title="Anna Schmidt - M.Sc. Informatics Student at TUM | LinkedIn",
        snippet="Current Master's student in Informatics at Technical University of Munich (2025-2027). Sharing coursework and Werkstudent tips.",
        platform="LinkedIn",
        provider_name="google_cse",
        search_query='site:linkedin.com/in/ "TUM" "Informatics"',
    )
    vp_li = await verifier.verify(li_res, target_university=TUM_UNI, target_program=CS_PROG, degree_level="Master's", use_llm=False)
    assert vp_li.name_or_username == "Anna Schmidt"
    assert vp_li.university == "Technical University of Munich (TUM)"
    assert vp_li.verification_status == "Verified"
    assert vp_li.student_status == "Current Student"

    # 2. Reddit commenter WITHOUT first-person attendance evidence -> NOT assumed Current Student!
    rd_res = RawSearchResult(
        source_url="https://www.reddit.com/r/masters_germany/comments/abc123/tum_cs/",
        title="Should I apply to TUM M.Sc. Computer Science?",
        snippet="[r/masters_germany by u/curious_applicant] Does anyone know how hard TUM Computer Science admissions are this year?",
        platform="Reddit",
        provider_name="reddit_public",
        search_query="TUM Computer Science",
        author_hint="u/curious_applicant",
        published_date="2026-03-10",
    )
    vp_rd = await verifier.verify(rd_res, target_university=TUM_UNI, target_program=CS_PROG, degree_level="Master's", use_llm=False)
    assert vp_rd.student_status != "Current Student"
    assert vp_rd.verification_status in {"Partially Verified", "Unverified"}

    # 3. Result mentioning neither university nor program -> Unknown & Unverified
    weak_res = RawSearchResult(
        source_url="https://example.com/random-blog",
        title="Software Engineering Notes",
        snippet="Random technical blog post about Python loops.",
        platform="Personal Website",
        provider_name="brave_search",
        search_query="TUM",
    )
    vp_weak = await verifier.verify(weak_res, target_university=TUM_UNI, target_program=CS_PROG, degree_level="Master's", use_llm=False)
    assert vp_weak.university == "Unknown"
    assert vp_weak.program_degree == "Unknown"
    assert vp_weak.verification_status == "Unverified"
    assert vp_weak.publication_date == "Unknown"


@pytest.mark.asyncio
async def test_scorer_rubric_and_unverified_cap(isolated_env):
    verifier = ProfileVerifier()
    scorer = RelevanceScorer()

    strong_raw = RawSearchResult(
        source_url="https://www.linkedin.com/in/lukas-weber-123",
        title="Lukas Weber - M.Sc. Computer Science at TUM | LinkedIn",
        snippet="Master's student at Technical University of Munich studying Computer Science (2024-2026). Happy to share coursework, Werkstudent, and housing experience.",
        platform="LinkedIn",
        provider_name="google_cse",
        search_query="TUM CS",
    )
    vp_strong = await verifier.verify(strong_raw, target_university=TUM_UNI, target_program=CS_PROG, degree_level="Master's", use_llm=False)
    sc_strong = await scorer.score(vp_strong, target_university_name=TUM_UNI["name"], target_program_name=CS_PROG["name"], use_llm=False)
    assert sc_strong.match_score >= 9
    assert sc_strong.score_breakdown["university_match"] == 2
    assert sc_strong.score_breakdown["program_match"] == 3

    weak_raw = RawSearchResult(
        source_url="https://example.com/other",
        title="Unrelated post",
        snippet="No university or degree mentioned.",
        platform="Personal Website",
        provider_name="brave_search",
        search_query="TUM",
    )
    vp_weak = await verifier.verify(weak_raw, target_university=TUM_UNI, target_program=CS_PROG, degree_level="Master's", use_llm=False)
    sc_weak = await scorer.score(vp_weak, target_university_name=TUM_UNI["name"], target_program_name=CS_PROG["name"], use_llm=False)
    assert sc_weak.match_score <= 4


@pytest.mark.asyncio
async def test_deduplication_merges_same_url_and_flags_same_name_without_merging(isolated_env):
    _, db_file = isolated_env
    verifier = ProfileVerifier()
    scorer = RelevanceScorer()

    with db_session(db_file) as conn:
        conn.execute(
            """
            INSERT INTO research_jobs (
                id, project_name, config_snapshot_json, status, current_stage,
                created_at, updated_at
            ) VALUES ('job-1', 'Test Job', '{}', 'running', 'deduplication', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """
        )

        # Person A on LinkedIn (country subdomain de.linkedin.com)
        r1 = RawSearchResult(
            source_url="https://de.linkedin.com/in/max-mustermann-tum/?trk=123",
            title="Max Mustermann - M.Sc. Computer Science at TUM | LinkedIn",
            snippet="Current Master's student at TUM in Computer Science.",
            platform="LinkedIn",
            provider_name="google_cse",
            search_query="query 1",
        )
        vp1 = await verifier.verify(r1, target_university=TUM_UNI, target_program=CS_PROG, degree_level="Master's", use_llm=False)
        sc1 = await scorer.score(vp1, target_university_name=TUM_UNI["name"], target_program_name=CS_PROG["name"], use_llm=False)
        out1 = upsert_lead_with_dedup(
            conn, job_id="job-1", raw=r1, profile=vp1, score_res=sc1,
            drafted_message="Hi Max!", outreach_needs_review=False,
        )
        assert out1.action == "created"

        # Same Person A found again with www.linkedin.com and different query -> MUST auto-merge & preserve both sources!
        r2 = RawSearchResult(
            source_url="https://www.linkedin.com/in/max-mustermann-tum",
            title="Max Mustermann - TUM | LinkedIn",
            snippet="Working student at TUM Computer Science sharing coursework tips.",
            platform="LinkedIn",
            provider_name="brave_search",
            search_query="query 2",
        )
        vp2 = await verifier.verify(r2, target_university=TUM_UNI, target_program=CS_PROG, degree_level="Master's", use_llm=False)
        sc2 = await scorer.score(vp2, target_university_name=TUM_UNI["name"], target_program_name=CS_PROG["name"], use_llm=False)
        out2 = upsert_lead_with_dedup(
            conn, job_id="job-1", raw=r2, profile=vp2, score_res=sc2,
            drafted_message="Hi Max!", outreach_needs_review=False,
        )
        assert out2.action == "merged"
        assert out2.lead_id == out1.lead_id

        # Another person ALSO named Max Mustermann on GitHub with NO cross-platform URL link -> MUST NOT auto-merge!
        r3 = RawSearchResult(
            source_url="https://github.com/max-mustermann-dev",
            title="Max Mustermann (@max-mustermann-dev) - GitHub",
            snippet="M.Sc. Computer Science student at TUM working on robotics.",
            platform="GitHub",
            provider_name="github_public",
            search_query="TUM Computer Science",
            author_hint="Max Mustermann",
            extra_metadata={"login": "max-mustermann-dev"},
        )
        vp3 = await verifier.verify(r3, target_university=TUM_UNI, target_program=CS_PROG, degree_level="Master's", use_llm=False)
        sc3 = await scorer.score(vp3, target_university_name=TUM_UNI["name"], target_program_name=CS_PROG["name"], use_llm=False)
        out3 = upsert_lead_with_dedup(
            conn, job_id="job-1", raw=r3, profile=vp3, score_res=sc3,
            drafted_message="Hi Max!", outreach_needs_review=False,
        )
        assert out3.action == "created"
        assert out3.possible_duplicate_of == out1.lead_code

        # Check lead_sources count for merged lead 1
        src_count = conn.execute("SELECT COUNT(*) FROM lead_sources WHERE lead_id = ?", (out1.lead_id,)).fetchone()[0]
        assert src_count == 2

        # Manual merge works cleanly
        merge_res = merge_leads_manually(conn, out3.lead_id, out1.lead_id)
        assert merge_res["into"] == out1.lead_code
        src_count_after = conn.execute("SELECT COUNT(*) FROM lead_sources WHERE lead_id = ?", (out1.lead_id,)).fetchone()[0]
        assert src_count_after == 3
