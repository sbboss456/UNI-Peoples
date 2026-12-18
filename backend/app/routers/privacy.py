"""GDPR privacy controls, retention enforcement, and Lawful-Basis Review endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.config import get_settings, update_env_credentials
from app.db.database import db_session
from app.db.models import GdprReviewCreate, GdprReviewOut
from app.privacy.gdpr import create_gdpr_review, list_gdpr_reviews, purge_expired_leads

router = APIRouter(prefix="/api/privacy", tags=["Privacy & GDPR"])


class RetentionUpdate(BaseModel):
    data_retention_days: int = Field(..., ge=1, le=3650)


@router.get("/status")
def get_privacy_status() -> dict[str, Any]:
    settings = get_settings()
    retention_days = settings.data_retention_days
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
    with db_session() as conn:
        total_leads = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        expired_leads = conn.execute(
            "SELECT COUNT(*) FROM leads WHERE discovered_at < ?",
            (cutoff,),
        ).fetchone()[0]
        reviews = list_gdpr_reviews(conn)

    return {
        "data_retention_days": retention_days,
        "total_leads": total_leads,
        "expired_leads_count": expired_leads,
        "gdpr_reviews_count": len(reviews),
        "legal_review_recommended": True,
        "guardrails": [
            "Public web indexing only — no login bypass, no cookies, no CAPTCHA circumvention.",
            "Public accessibility does not establish GDPR lawful basis; document LIA & consult legal counsel before deployment.",
            "Private emails, phone numbers, and street addresses are scrubbed prior to storage.",
            "Automated outreach sending is strictly prohibited by system design.",
        ],
    }


@router.put("/retention")
def update_retention(payload: RetentionUpdate) -> dict[str, Any]:
    new_settings = update_env_credentials({"DATA_RETENTION_DAYS": str(payload.data_retention_days)})
    return {"data_retention_days": new_settings.data_retention_days}


@router.post("/purge")
def purge_expired() -> dict[str, int]:
    settings = get_settings()
    with db_session() as conn:
        return purge_expired_leads(conn, settings.data_retention_days)


@router.get("/reviews", response_model=list[GdprReviewOut])
def get_reviews() -> list[GdprReviewOut]:
    with db_session() as conn:
        return list_gdpr_reviews(conn)


@router.post("/reviews", response_model=GdprReviewOut, status_code=201)
def add_review(payload: GdprReviewCreate) -> GdprReviewOut:
    with db_session() as conn:
        return create_gdpr_review(conn, payload)
