"""Saved research configuration presets CRUD."""

from __future__ import annotations

import json
import sqlite3
import uuid

from fastapi import APIRouter, HTTPException

from app.db.database import db_session, utc_now_iso
from app.db.models import ResearchConfigCreate, ResearchConfigOut

router = APIRouter(prefix="/api/configs", tags=["Research Configurations"])


def _row_to_config(r: sqlite3.Row) -> ResearchConfigOut:
    return ResearchConfigOut(
        id=r["id"],
        name=r["name"],
        target_country=r["target_country"],
        university_ids=json.loads(r["university_ids_json"]),
        program_ids=json.loads(r["program_ids_json"]),
        degree_level=r["degree_level"],
        undergrad_field=r["undergrad_field"],
        home_country=r["home_country"],
        research_interests=r["research_interests"],
        application_year=r["application_year"],
        max_results_per_university=r["max_results_per_university"],
        min_match_score=r["min_match_score"],
        enabled_platforms=json.loads(r["enabled_platforms_json"]),
        created_at=r["created_at"],
        updated_at=r["updated_at"],
    )


@router.get("", response_model=list[ResearchConfigOut])
def list_configs() -> list[ResearchConfigOut]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM research_configs ORDER BY updated_at DESC").fetchall()
        return [_row_to_config(r) for r in rows]


@router.post("", response_model=ResearchConfigOut, status_code=201)
def create_config(payload: ResearchConfigCreate) -> ResearchConfigOut:
    cfg_id = str(uuid.uuid4())
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO research_configs (
                id, name, target_country, university_ids_json, program_ids_json,
                degree_level, undergrad_field, home_country, research_interests,
                application_year, max_results_per_university, min_match_score,
                enabled_platforms_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cfg_id,
                payload.name.strip(),
                payload.target_country.strip(),
                json.dumps(payload.university_ids),
                json.dumps(payload.program_ids),
                payload.degree_level.value,
                payload.undergrad_field.strip(),
                payload.home_country.strip(),
                payload.research_interests.strip(),
                payload.application_year.strip(),
                payload.max_results_per_university,
                payload.min_match_score,
                json.dumps(payload.enabled_platforms),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM research_configs WHERE id = ?", (cfg_id,)).fetchone()
        return _row_to_config(row)


@router.get("/{config_id}", response_model=ResearchConfigOut)
def get_config(config_id: str) -> ResearchConfigOut:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM research_configs WHERE id = ?", (config_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Configuration not found.")
        return _row_to_config(row)


@router.delete("/{config_id}", status_code=204)
def delete_config(config_id: str) -> None:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM research_configs WHERE id = ?", (config_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Configuration not found.")
