"""CSV and XLSX export endpoints honoring active lead filters."""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.db.database import db_session
from app.exports.exporter import generate_csv_bytes, generate_xlsx_bytes
from app.routers.leads import query_filtered_leads

router = APIRouter(prefix="/api/exports", tags=["Exports"])


@router.get("/csv")
def export_csv(
    search: str | None = None,
    job_id: str | None = None,
    university: str | None = None,
    program: str | None = None,
    platform: str | None = None,
    student_status: str | None = None,
    verification_status: str | None = None,
    outreach_status: str | None = None,
    min_score: int | None = Query(default=None, ge=1, le=10),
) -> Response:
    with db_session() as conn:
        rows = query_filtered_leads(
            conn,
            search=search,
            job_id=job_id,
            university=university,
            program=program,
            platform=platform,
            student_status=student_status,
            verification_status=verification_status,
            outreach_status=outreach_status,
            min_score=min_score,
        )
    content = generate_csv_bytes(rows)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="university_student_leads.csv"'},
    )


@router.get("/xlsx")
def export_xlsx(
    search: str | None = None,
    job_id: str | None = None,
    university: str | None = None,
    program: str | None = None,
    platform: str | None = None,
    student_status: str | None = None,
    verification_status: str | None = None,
    outreach_status: str | None = None,
    min_score: int | None = Query(default=None, ge=1, le=10),
) -> Response:
    with db_session() as conn:
        rows = query_filtered_leads(
            conn,
            search=search,
            job_id=job_id,
            university=university,
            program=program,
            platform=platform,
            student_status=student_status,
            verification_status=verification_status,
            outreach_status=outreach_status,
            min_score=min_score,
        )
    content = generate_xlsx_bytes(rows)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="university_student_leads.xlsx"'},
    )
