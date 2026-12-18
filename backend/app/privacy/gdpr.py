"""GDPR data retention enforcement and Lawful-Basis / Legitimate Interest Assessment (LIA) records."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

from app.db.database import utc_now_iso
from app.db.models import GdprReviewCreate, GdprReviewOut


def purge_expired_leads(conn: sqlite3.Connection, retention_days: int) -> dict[str, int]:
    """Delete leads and raw results older than retention_days."""
    if retention_days <= 0:
        return {"deleted_leads": 0, "deleted_raw_results": 0}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
    cur_leads = conn.execute(
        "DELETE FROM leads WHERE discovered_at < ?",
        (cutoff,),
    )
    cur_raw = conn.execute(
        "DELETE FROM raw_results WHERE discovered_at < ?",
        (cutoff,),
    )
    return {
        "deleted_leads": cur_leads.rowcount,
        "deleted_raw_results": cur_raw.rowcount,
    }


def list_gdpr_reviews(conn: sqlite3.Connection) -> list[GdprReviewOut]:
    rows = conn.execute(
        "SELECT * FROM gdpr_reviews ORDER BY created_at DESC"
    ).fetchall()
    return [
        GdprReviewOut(
            id=r["id"],
            purpose=r["purpose"],
            lawful_basis=r["lawful_basis"],
            balancing_test_notes=r["balancing_test_notes"],
            legal_review_completed=bool(r["legal_review_completed"]),
            reviewer_name=r["reviewer_name"],
            created_at=r["created_at"],
        )
        for r in rows
    ]


def create_gdpr_review(conn: sqlite3.Connection, payload: GdprReviewCreate) -> GdprReviewOut:
    review_id = str(uuid.uuid4())
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO gdpr_reviews (
            id, purpose, lawful_basis, balancing_test_notes,
            legal_review_completed, reviewer_name, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            review_id,
            payload.purpose.strip(),
            payload.lawful_basis.strip(),
            payload.balancing_test_notes.strip(),
            1 if payload.legal_review_completed else 0,
            payload.reviewer_name.strip(),
            now,
        ),
    )
    return GdprReviewOut(
        id=review_id,
        purpose=payload.purpose.strip(),
        lawful_basis=payload.lawful_basis.strip(),
        balancing_test_notes=payload.balancing_test_notes.strip(),
        legal_review_completed=payload.legal_review_completed,
        reviewer_name=payload.reviewer_name.strip(),
        created_at=now,
    )
