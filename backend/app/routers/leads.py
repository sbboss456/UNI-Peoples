"""Lead database CRUD, filtering, sorting, outreach editing/regeneration, and duplicate management."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.config import get_settings
from app.db.database import db_session, utc_now_iso
from app.db.models import LeadOut, LeadSourceOut, LeadUpdateRequest, MergeDuplicateRequest
from app.pipeline.deduplicator import merge_leads_manually
from app.pipeline.outreach import LINKEDIN_MAX_CHARS, OutreachGenerator, enforce_linkedin_limit
from app.pipeline.verifier import VerifiedProfile
from app.privacy.sanitizer import sanitize_text

router = APIRouter(prefix="/api/leads", tags=["Leads"])


def row_to_lead(conn: sqlite3.Connection, r: sqlite3.Row, include_sources: bool = True) -> LeadOut:
    sources: list[LeadSourceOut] = []
    if include_sources:
        srows = conn.execute(
            "SELECT * FROM lead_sources WHERE lead_id = ? ORDER BY discovered_at ASC",
            (r["id"],),
        ).fetchall()
        sources = [
            LeadSourceOut(
                id=s["id"],
                lead_id=s["lead_id"],
                platform=s["platform"],
                provider_name=s["provider_name"],
                source_url=s["source_url"],
                search_query=s["search_query"],
                evidence_snippet=s["evidence_snippet"],
                publication_date=s["publication_date"],
                discovered_at=s["discovered_at"],
            )
            for s in srows
        ]

    return LeadOut(
        id=r["id"],
        lead_code=r["lead_code"],
        job_id=r["job_id"],
        name_or_username=r["name_or_username"],
        university=r["university"],
        program_degree=r["program_degree"],
        status=r["student_status"],
        platform=r["platform"],
        profile_url=r["profile_url"],
        public_context_snippet=r["public_context_snippet"],
        verification_status=r["verification_status"],
        verification_details=json.loads(r["verification_details_json"] or "{}"),
        match_score=r["match_score"],
        score_breakdown=json.loads(r["score_breakdown_json"] or "{}"),
        match_reason=r["match_reason"],
        drafted_outreach_message=r["drafted_outreach_message"],
        outreach_needs_review=bool(r["outreach_needs_review"]),
        outreach_status=r["outreach_status"],
        possible_duplicate_of=r["possible_duplicate_of"],
        duplicate_confidence=r["duplicate_confidence"],
        discovered_at=r["discovered_at"],
        publication_date=r["publication_date"],
        updated_at=r["updated_at"],
        sources=sources,
    )


def query_filtered_leads(
    conn: sqlite3.Connection,
    *,
    search: str | None = None,
    job_id: str | None = None,
    university: str | None = None,
    program: str | None = None,
    platform: str | None = None,
    student_status: str | None = None,
    verification_status: str | None = None,
    outreach_status: str | None = None,
    min_score: int | None = None,
    max_score: int | None = None,
    duplicates_only: bool = False,
    sort_by: str = "match_score",
    sort_dir: str = "desc",
) -> list[sqlite3.Row]:
    clauses: list[str] = []
    params: list[Any] = []

    if job_id:
        clauses.append("job_id = ?")
        params.append(job_id)
    if university:
        clauses.append("university = ?")
        params.append(university)
    if program:
        clauses.append("LOWER(program_degree) LIKE ?")
        params.append(f"%{program.lower()}%")
    if platform:
        clauses.append("platform = ?")
        params.append(platform)
    if student_status:
        clauses.append("student_status = ?")
        params.append(student_status)
    if verification_status:
        clauses.append("verification_status = ?")
        params.append(verification_status)
    if outreach_status:
        clauses.append("outreach_status = ?")
        params.append(outreach_status)
    if min_score is not None:
        clauses.append("match_score >= ?")
        params.append(min_score)
    if max_score is not None:
        clauses.append("match_score <= ?")
        params.append(max_score)
    if duplicates_only:
        clauses.append("possible_duplicate_of IS NOT NULL AND possible_duplicate_of != ''")
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        clauses.append(
            "(LOWER(lead_code) LIKE ? OR LOWER(name_or_username) LIKE ? OR LOWER(university) LIKE ? "
            "OR LOWER(program_degree) LIKE ? OR LOWER(public_context_snippet) LIKE ? OR LOWER(profile_url) LIKE ?)"
        )
        params.extend([q, q, q, q, q, q])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    allowed_sort = {
        "match_score": "match_score",
        "discovered_at": "discovered_at",
        "lead_code": "lead_code",
        "name_or_username": "name_or_username",
        "university": "university",
    }
    col = allowed_sort.get(sort_by, "match_score")
    direction = "ASC" if sort_dir.lower() == "asc" else "DESC"

    return conn.execute(
        f"SELECT * FROM leads {where_sql} ORDER BY {col} {direction}, discovered_at DESC",
        tuple(params),
    ).fetchall()


@router.get("", response_model=list[LeadOut])
def list_leads(
    search: str | None = None,
    job_id: str | None = None,
    university: str | None = None,
    program: str | None = None,
    platform: str | None = None,
    student_status: str | None = None,
    verification_status: str | None = None,
    outreach_status: str | None = None,
    min_score: int | None = Query(default=None, ge=1, le=10),
    max_score: int | None = Query(default=None, ge=1, le=10),
    duplicates_only: bool = False,
    sort_by: str = "match_score",
    sort_dir: str = "desc",
) -> list[LeadOut]:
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
            max_score=max_score,
            duplicates_only=duplicates_only,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )
        return [row_to_lead(conn, r, include_sources=True) for r in rows]


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: str) -> LeadOut:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Lead not found.")
        return row_to_lead(conn, row, include_sources=True)


@router.patch("/{lead_id}", response_model=LeadOut)
def update_lead(lead_id: str, payload: LeadUpdateRequest) -> LeadOut:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Lead not found.")

        msg = existing["drafted_outreach_message"]
        if payload.drafted_outreach_message is not None:
            msg = sanitize_text(payload.drafted_outreach_message)
            if existing["platform"] == "LinkedIn" and len(msg) > LINKEDIN_MAX_CHARS:
                raise HTTPException(
                    status_code=400,
                    detail=f"LinkedIn connection notes must not exceed {LINKEDIN_MAX_CHARS} characters (got {len(msg)}).",
                )

        outreach_status = payload.outreach_status.value if payload.outreach_status is not None else existing["outreach_status"]
        needs_review = (
            (1 if payload.outreach_needs_review else 0)
            if payload.outreach_needs_review is not None
            else existing["outreach_needs_review"]
        )
        verif_status = (
            payload.verification_status.value
            if payload.verification_status is not None
            else existing["verification_status"]
        )

        conn.execute(
            """
            UPDATE leads
            SET drafted_outreach_message = ?, outreach_status = ?,
                outreach_needs_review = ?, verification_status = ?, updated_at = ?
            WHERE id = ?
            """,
            (msg, outreach_status, needs_review, verif_status, utc_now_iso(), lead_id),
        )
        updated = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return row_to_lead(conn, updated, include_sources=True)


@router.post("/{lead_id}/regenerate-outreach", response_model=LeadOut)
async def regenerate_outreach(lead_id: str) -> LeadOut:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Lead not found.")
        profile = VerifiedProfile(
            name_or_username=row["name_or_username"],
            university=row["university"],
            program_degree=row["program_degree"],
            student_status=row["student_status"],
            verification_status=row["verification_status"],
            publication_date=row["publication_date"],
            evidence_summary=row["public_context_snippet"],
            verification_details=json.loads(row["verification_details_json"] or "{}"),
        )
        platform = row["platform"]
        prog = row["program_degree"] if row["program_degree"] != "Unknown" else "Master's program"

    gen = OutreachGenerator()
    draft = await gen.generate(profile, platform=platform, target_program=prog)
    final_msg = enforce_linkedin_limit(draft.message) if platform == "LinkedIn" else draft.message

    with db_session() as conn:
        conn.execute(
            """
            UPDATE leads
            SET drafted_outreach_message = ?, outreach_needs_review = ?, updated_at = ?
            WHERE id = ?
            """,
            (final_msg, 1 if draft.needs_human_review else 0, utc_now_iso(), lead_id),
        )
        updated = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return row_to_lead(conn, updated, include_sources=True)


@router.post("/{lead_id}/merge-duplicate")
def merge_duplicate(lead_id: str, payload: MergeDuplicateRequest) -> dict[str, Any]:
    with db_session() as conn:
        try:
            return merge_leads_manually(conn, lead_id, payload.target_lead_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{lead_id}/dismiss-duplicate", response_model=LeadOut)
def dismiss_duplicate(lead_id: str) -> LeadOut:
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Lead not found.")
        conn.execute(
            "UPDATE leads SET possible_duplicate_of = NULL, duplicate_confidence = '', updated_at = ? WHERE id = ?",
            (utc_now_iso(), lead_id),
        )
        updated = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return row_to_lead(conn, updated, include_sources=True)


@router.delete("/{lead_id}", status_code=204)
def delete_lead(lead_id: str) -> None:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Lead not found.")
