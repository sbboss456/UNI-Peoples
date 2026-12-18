"""Phase 5 tests: Lead dashboard APIs, filtering, editing, 280-char check, and duplicate job guard."""

from __future__ import annotations

from app.db.database import db_session
from app.pipeline.deduplicator import upsert_lead_with_dedup
from app.pipeline.scorer import RelevanceScoreResult
from app.pipeline.verifier import VerifiedProfile
from app.search.base import RawSearchResult


def _seed_sample_leads(db_file):
    with db_session(db_file) as conn:
        conn.execute(
            """
            INSERT INTO research_jobs (
                id, project_name, config_snapshot_json, status, current_stage,
                created_at, updated_at
            ) VALUES ('job-demo', 'Germany CS', '{}', 'completed', 'completed', '2026-02-01T10:00:00Z', '2026-02-01T10:05:00Z')
            """
        )
        raw1 = RawSearchResult(
            source_url="https://www.linkedin.com/in/jonas-becker",
            title="Jonas Becker - TUM",
            snippet="M.Sc. Computer Science at TU München, Werkstudent.",
            platform="LinkedIn",
            provider_name="google_cse",
            search_query="site:linkedin.com/in/ TUM",
        )
        vp1 = VerifiedProfile(
            name_or_username="Jonas Becker",
            university="Technical University of Munich (TUM)",
            program_degree="M.Sc. Computer Science",
            student_status="Current Student",
            verification_status="Verified",
            publication_date="2026-01-10",
            evidence_summary="M.Sc. Computer Science at TU München, Werkstudent.",
            verification_details={"mentions_target_university": True, "program_identifiable": True},
        )
        sc1 = RelevanceScoreResult(
            match_score=9,
            score_breakdown={"university_match": 2, "program_match": 3, "status_match": 2, "activity_match": 1, "prospective_info_match": 1},
            match_reason="Verified current student at TUM in M.Sc. Computer Science.",
        )
        upsert_lead_with_dedup(
            conn, job_id="job-demo", raw=raw1, profile=vp1, score_res=sc1,
            drafted_message="Hi Jonas! I saw you're in M.Sc. Computer Science at TUM.", outreach_needs_review=False,
        )

        raw2 = RawSearchResult(
            source_url="https://www.fau.eu/ambassadors/clara",
            title="Clara Hoffmann - FAU Erlangen-Nürnberg",
            snippet="Official international student ambassador for FAU Erlangen-Nürnberg.",
            platform="University Website",
            provider_name="official_university",
            search_query="site:fau.eu ambassador",
        )
        vp2 = VerifiedProfile(
            name_or_username="Clara Hoffmann",
            university="FAU Erlangen-Nürnberg",
            program_degree="M.Sc. Media Informatics",
            student_status="Official Ambassador",
            verification_status="Verified",
            publication_date="Unknown",
            evidence_summary="Official international student ambassador for FAU Erlangen-Nürnberg.",
            verification_details={"mentions_target_university": True, "program_identifiable": True},
        )
        sc2 = RelevanceScoreResult(
            match_score=10,
            score_breakdown={"university_match": 2, "program_match": 3, "status_match": 2, "activity_match": 2, "prospective_info_match": 1},
            match_reason="Official ambassador at FAU Erlangen-Nürnberg.",
        )
        upsert_lead_with_dedup(
            conn, job_id="job-demo", raw=raw2, profile=vp2, score_res=sc2,
            drafted_message="Hello Clara! Found your ambassador profile at FAU.", outreach_needs_review=False,
        )


def test_dashboard_overview_filtering_and_lead_updates(client, isolated_env):
    _, db_file = isolated_env
    _seed_sample_leads(db_file)

    ov = client.get("/api/dashboard/overview").json()
    assert ov["total_leads"] == 2
    assert ov["verified_leads"] == 2
    assert ov["official_ambassadors"] == 1
    assert ov["current_students"] == 1
    assert ov["average_match_score"] == 9.5
    assert ov["leads_not_contacted"] == 2

    # Filter by university & search
    tum_leads = client.get("/api/leads", params={"university": "Technical University of Munich (TUM)"}).json()
    assert len(tum_leads) == 1
    jonas = tum_leads[0]
    assert jonas["lead_code"] == "LD-0001"
    assert jonas["outreach_status"] == "Not Contacted"

    # LinkedIn 280-char enforcement on manual edit
    too_long = "A" * 281
    bad_edit = client.patch(f"/api/leads/{jonas['id']}", json={"drafted_outreach_message": too_long})
    assert bad_edit.status_code == 400

    # Valid edit + status update
    ok_edit = client.patch(
        f"/api/leads/{jonas['id']}",
        json={"drafted_outreach_message": "Hi Jonas! Quick question on TUM CS coursework.", "outreach_status": "Ready to Contact"},
    )
    assert ok_edit.status_code == 200
    assert ok_edit.json()["outreach_status"] == "Ready to Contact"

    # Regenerate outreach
    regen = client.post(f"/api/leads/{jonas['id']}/regenerate-outreach")
    assert regen.status_code == 200
    assert len(regen.json()["drafted_outreach_message"]) <= 280

    # Delete individual lead
    d_res = client.delete(f"/api/leads/{jonas['id']}")
    assert d_res.status_code == 204
    remaining = client.get("/api/leads").json()
    assert len(remaining) == 1
    assert remaining[0]["lead_code"] == "LD-0002"  # Stable ID preserved!
