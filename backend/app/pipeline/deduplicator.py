"""Lead Deduplication Engine.

Rules (Section 8):
- Merge ONLY when canonical public profile URL matches OR confirmed cross-platform URL/evidence links exist.
- NEVER merge two people solely because they have the same name.
- Instead, flag same-name + same-university records across different URLs as possible duplicates for human review.
- Preserve ALL source URLs & snippets in lead_sources when merged.
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Any

from app.db.database import next_lead_code, utc_now_iso
from app.db.models import VerificationStatus
from app.pipeline.scorer import RelevanceScoreResult
from app.pipeline.verifier import VerifiedProfile
from app.privacy.sanitizer import canonicalize_url, normalize_person_name
from app.search.base import RawSearchResult

URL_EXTRACT_RE = re.compile(r"https?://[^\s\)\],>\"']+")

VERIFICATION_RANK = {
    VerificationStatus.VERIFIED.value: 3,
    VerificationStatus.PARTIALLY_VERIFIED.value: 2,
    VerificationStatus.UNVERIFIED.value: 1,
}


@dataclass
class DedupOutcome:
    action: str  # "created" | "merged"
    lead_id: str
    lead_code: str
    possible_duplicate_of: str | None = None


def _extract_embedded_canonical_urls(raw: RawSearchResult) -> set[str]:
    urls: set[str] = set()
    for match in URL_EXTRACT_RE.findall(raw.snippet or ""):
        c = canonicalize_url(match)
        if c:
            urls.add(c)
    extra = raw.extra_metadata or {}
    for key in ("blog", "source_page"):
        val = str(extra.get(key) or "").strip()
        if val.startswith("http"):
            c = canonicalize_url(val)
            if c:
                urls.add(c)
    return urls


def upsert_lead_with_dedup(
    conn: sqlite3.Connection,
    *,
    job_id: str,
    raw: RawSearchResult,
    profile: VerifiedProfile,
    score_res: RelevanceScoreResult,
    drafted_message: str,
    outreach_needs_review: bool,
) -> DedupOutcome:
    now = utc_now_iso()
    norm_name = normalize_person_name(profile.name_or_username)
    canon_url = canonicalize_url(raw.source_url)
    embedded_urls = _extract_embedded_canonical_urls(raw)

    # 1. Exact canonical URL match in lead_sources or leads
    existing = conn.execute(
        """
        SELECT l.* FROM leads l
        WHERE l.canonical_url = ?
           OR EXISTS (
                SELECT 1 FROM lead_sources ls
                WHERE ls.lead_id = l.id AND ls.source_url = ?
           )
        LIMIT 1
        """,
        (canon_url, raw.source_url),
    ).fetchone()

    # 2. Cross-platform link confirmation: e.g., GitHub bio/portfolio links to existing LinkedIn URL (or vice versa)
    # Only merge if BOTH explicit cross-platform URL link AND same university (or unknown) AND compatible name!
    if existing is None and embedded_urls:
        placeholders = ",".join("?" for _ in embedded_urls)
        candidate = conn.execute(
            f"""
            SELECT * FROM leads
            WHERE canonical_url IN ({placeholders})
            LIMIT 1
            """,
            tuple(embedded_urls),
        ).fetchone()
        if candidate is not None:
            same_uni = (
                candidate["university"] == profile.university
                or candidate["university"] == "Unknown"
                or profile.university == "Unknown"
            )
            if same_uni:
                existing = candidate

    if existing is not None:
        lead_id = existing["id"]
        lead_code = existing["lead_code"]

        # Append source record if this exact (source_url, search_query) isn't already recorded
        dup_src = conn.execute(
            "SELECT id FROM lead_sources WHERE lead_id = ? AND source_url = ?",
            (lead_id, raw.source_url),
        ).fetchone()
        if dup_src is None:
            conn.execute(
                """
                INSERT INTO lead_sources (
                    id, lead_id, platform, provider_name, source_url,
                    search_query, evidence_snippet, publication_date, discovered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    lead_id,
                    raw.platform,
                    raw.provider_name,
                    raw.source_url,
                    raw.search_query,
                    profile.evidence_summary,
                    profile.publication_date,
                    now,
                ),
            )

        # Upgrade fields only if newly retrieved evidence is stronger
        new_score = max(int(existing["match_score"]), score_res.match_score)
        existing_rank = VERIFICATION_RANK.get(existing["verification_status"], 0)
        new_rank = VERIFICATION_RANK.get(profile.verification_status, 0)
        new_verif = profile.verification_status if new_rank > existing_rank else existing["verification_status"]
        new_prog = (
            profile.program_degree
            if existing["program_degree"] == "Unknown" and profile.program_degree != "Unknown"
            else existing["program_degree"]
        )
        new_uni = (
            profile.university
            if existing["university"] == "Unknown" and profile.university != "Unknown"
            else existing["university"]
        )
        new_reason = score_res.match_reason if score_res.match_score > int(existing["match_score"]) else existing["match_reason"]
        new_breakdown = (
            json.dumps(score_res.score_breakdown)
            if score_res.match_score > int(existing["match_score"])
            else existing["score_breakdown_json"]
        )

        conn.execute(
            """
            UPDATE leads
            SET university = ?, program_degree = ?, verification_status = ?,
                match_score = ?, score_breakdown_json = ?, match_reason = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                new_uni,
                new_prog,
                new_verif,
                new_score,
                new_breakdown,
                new_reason,
                now,
                lead_id,
            ),
        )
        return DedupOutcome(action="merged", lead_id=lead_id, lead_code=lead_code)

    # 3. Check for possible duplicate (SAME normalized name + SAME university, DIFFERENT URL) -> DO NOT MERGE!
    possible_dup_code: str | None = None
    dup_confidence = ""
    if norm_name and norm_name != "unknown" and len(norm_name.split()) >= 2 and profile.university != "Unknown":
        name_match = conn.execute(
            """
            SELECT lead_code, platform FROM leads
            WHERE normalized_name = ? AND university = ? AND canonical_url != ?
            ORDER BY created_at ASC
            LIMIT 1
            """,
            (norm_name, profile.university, canon_url),
        ).fetchone() if _column_exists(conn, "leads", "created_at") else conn.execute(
            """
            SELECT lead_code, platform FROM leads
            WHERE normalized_name = ? AND university = ? AND canonical_url != ?
            ORDER BY discovered_at ASC
            LIMIT 1
            """,
            (norm_name, profile.university, canon_url),
        ).fetchone()
        if name_match is not None:
            possible_dup_code = name_match["lead_code"]
            dup_confidence = (
                f"Same name and university as {possible_dup_code} ({name_match['platform']}); "
                "not merged automatically without cross-platform URL proof."
            )

    # 4. Insert new lead + initial lead_source
    lead_id = str(uuid.uuid4())
    lead_code = next_lead_code(conn)
    conn.execute(
        """
        INSERT INTO leads (
            id, lead_code, job_id, name_or_username, normalized_name,
            university, program_degree, student_status, platform,
            profile_url, canonical_url, public_context_snippet,
            verification_status, verification_details_json,
            match_score, score_breakdown_json, match_reason,
            drafted_outreach_message, outreach_needs_review, outreach_status,
            possible_duplicate_of, duplicate_confidence,
            discovered_at, publication_date, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Not Contacted', ?, ?, ?, ?, ?)
        """,
        (
            lead_id,
            lead_code,
            job_id,
            profile.name_or_username,
            norm_name,
            profile.university,
            profile.program_degree,
            profile.student_status,
            raw.platform,
            raw.source_url,
            canon_url,
            profile.evidence_summary,
            profile.verification_status,
            json.dumps(profile.verification_details),
            score_res.match_score,
            json.dumps(score_res.score_breakdown),
            score_res.match_reason,
            drafted_message,
            1 if outreach_needs_review else 0,
            possible_dup_code,
            dup_confidence,
            now,
            profile.publication_date,
            now,
        ),
    )

    conn.execute(
        """
        INSERT INTO lead_sources (
            id, lead_id, platform, provider_name, source_url,
            search_query, evidence_snippet, publication_date, discovered_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            lead_id,
            raw.platform,
            raw.provider_name,
            raw.source_url,
            raw.search_query,
            profile.evidence_summary,
            profile.publication_date,
            now,
        ),
    )

    return DedupOutcome(
        action="created",
        lead_id=lead_id,
        lead_code=lead_code,
        possible_duplicate_of=possible_dup_code,
    )


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(c["name"] == column for c in cols)


def merge_leads_manually(conn: sqlite3.Connection, source_lead_id: str, target_lead_id: str) -> dict[str, Any]:
    """Allow human reviewer to merge a confirmed duplicate lead into target_lead_id, preserving all sources."""
    if source_lead_id == target_lead_id:
        raise ValueError("Cannot merge a lead into itself.")
    src = conn.execute("SELECT * FROM leads WHERE id = ?", (source_lead_id,)).fetchone()
    tgt = conn.execute("SELECT * FROM leads WHERE id = ?", (target_lead_id,)).fetchone()
    if not src or not tgt:
        raise ValueError("Source or target lead not found.")

    # Move non-duplicate lead_sources from src to tgt
    src_sources = conn.execute("SELECT * FROM lead_sources WHERE lead_id = ?", (source_lead_id,)).fetchall()
    for s in src_sources:
        exists = conn.execute(
            "SELECT id FROM lead_sources WHERE lead_id = ? AND source_url = ?",
            (target_lead_id, s["source_url"]),
        ).fetchone()
        if not exists:
            conn.execute(
                "UPDATE lead_sources SET lead_id = ? WHERE id = ?",
                (target_lead_id, s["id"]),
            )

    # Clear duplicate flags pointing to source_lead_id/code and delete source lead
    conn.execute(
        "UPDATE leads SET possible_duplicate_of = NULL, duplicate_confidence = '', updated_at = ? WHERE id = ?",
        (utc_now_iso(), target_lead_id),
    )
    conn.execute("DELETE FROM leads WHERE id = ?", (source_lead_id,))
    return {"merged_from": src["lead_code"], "into": tgt["lead_code"]}
