"""Dashboard KPI overview endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from app.db.database import db_session
from app.db.models import DashboardOverviewOut

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/overview", response_model=DashboardOverviewOut)
def get_overview(job_id: str | None = None) -> DashboardOverviewOut:
    where_clause = "WHERE job_id = ?" if job_id else ""
    params: tuple[str, ...] = (job_id,) if job_id else ()

    with db_session() as conn:
        row = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_leads,
                SUM(CASE WHEN verification_status = 'Verified' THEN 1 ELSE 0 END) AS verified_leads,
                SUM(CASE WHEN verification_status = 'Partially Verified' THEN 1 ELSE 0 END) AS partially_verified_leads,
                SUM(CASE WHEN verification_status = 'Unverified' THEN 1 ELSE 0 END) AS unverified_leads,
                SUM(CASE WHEN student_status = 'Official Ambassador' THEN 1 ELSE 0 END) AS official_ambassadors,
                SUM(CASE WHEN student_status = 'Current Student' THEN 1 ELSE 0 END) AS current_students,
                SUM(CASE WHEN student_status = 'Recent Alumni' THEN 1 ELSE 0 END) AS recent_alumni,
                SUM(CASE WHEN student_status = 'Community Poster' THEN 1 ELSE 0 END) AS community_posters,
                COALESCE(AVG(match_score), 0.0) AS average_match_score,
                SUM(CASE WHEN outreach_status = 'Not Contacted' THEN 1 ELSE 0 END) AS leads_not_contacted,
                SUM(CASE WHEN TRIM(drafted_outreach_message) != '' AND outreach_needs_review = 0 THEN 1 ELSE 0 END) AS messages_drafted,
                SUM(CASE WHEN possible_duplicate_of IS NOT NULL AND possible_duplicate_of != '' THEN 1 ELSE 0 END) AS possible_duplicates
            FROM leads
            {where_clause}
            """,
            params,
        ).fetchone()

        total_projects = conn.execute("SELECT COUNT(*) FROM research_jobs").fetchone()[0]
        active_jobs = conn.execute(
            "SELECT COUNT(*) FROM research_jobs WHERE status IN ('queued', 'running', 'paused')"
        ).fetchone()[0]

    return DashboardOverviewOut(
        total_leads=row["total_leads"] or 0,
        verified_leads=row["verified_leads"] or 0,
        partially_verified_leads=row["partially_verified_leads"] or 0,
        unverified_leads=row["unverified_leads"] or 0,
        official_ambassadors=row["official_ambassadors"] or 0,
        current_students=row["current_students"] or 0,
        recent_alumni=row["recent_alumni"] or 0,
        community_posters=row["community_posters"] or 0,
        average_match_score=round(float(row["average_match_score"] or 0.0), 2),
        leads_not_contacted=row["leads_not_contacted"] or 0,
        messages_drafted=row["messages_drafted"] or 0,
        total_projects=total_projects,
        active_jobs=active_jobs,
        possible_duplicates=row["possible_duplicates"] or 0,
    )
