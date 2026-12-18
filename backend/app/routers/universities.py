"""CRUD endpoints for German universities and target academic programs."""

from __future__ import annotations

import json
import sqlite3
import uuid

from fastapi import APIRouter, HTTPException

from app.db.database import db_session, utc_now_iso
from app.db.models import (
    ProgramCreate,
    ProgramOut,
    ProgramUpdate,
    UniversityCreate,
    UniversityOut,
    UniversityUpdate,
)

router = APIRouter(tags=["Catalog"])


def _row_to_university(r: sqlite3.Row) -> UniversityOut:
    return UniversityOut(
        id=r["id"],
        name=r["name"],
        country=r["country"],
        aliases=json.loads(r["aliases_json"]),
        official_domain=r["official_domain"],
        ambassador_urls=json.loads(r["ambassador_urls_json"]),
        subreddits=json.loads(r["subreddits_json"]),
        created_at=r["created_at"],
        updated_at=r["updated_at"],
    )


def _row_to_program(r: sqlite3.Row) -> ProgramOut:
    return ProgramOut(
        id=r["id"],
        name=r["name"],
        degree_level=r["degree_level"],
        department_keywords=json.loads(r["department_keywords_json"]),
        created_at=r["created_at"],
    )


@router.get("/api/universities", response_model=list[UniversityOut])
def list_universities() -> list[UniversityOut]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM universities ORDER BY name ASC").fetchall()
        return [_row_to_university(r) for r in rows]


@router.post("/api/universities", response_model=UniversityOut, status_code=201)
def create_university(payload: UniversityCreate) -> UniversityOut:
    uni_id = str(uuid.uuid4())
    now = utc_now_iso()
    aliases = [a.strip() for a in payload.aliases if a.strip()]
    if payload.name.strip() not in aliases:
        aliases.insert(0, payload.name.strip())
    domain = payload.official_domain.strip().lower().removeprefix("https://").removeprefix("http://").strip("/")
    with db_session() as conn:
        try:
            conn.execute(
                """
                INSERT INTO universities (
                    id, name, country, aliases_json, official_domain,
                    ambassador_urls_json, subreddits_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uni_id,
                    payload.name.strip(),
                    payload.country.strip(),
                    json.dumps(aliases),
                    domain,
                    json.dumps([u.strip() for u in payload.ambassador_urls if u.strip()]),
                    json.dumps([s.strip().removeprefix("r/") for s in payload.subreddits if s.strip()]),
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="A university with this name already exists.") from exc
        row = conn.execute("SELECT * FROM universities WHERE id = ?", (uni_id,)).fetchone()
        return _row_to_university(row)


@router.patch("/api/universities/{uni_id}", response_model=UniversityOut)
def update_university(uni_id: str, payload: UniversityUpdate) -> UniversityOut:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM universities WHERE id = ?", (uni_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="University not found.")
        name = payload.name.strip() if payload.name is not None else existing["name"]
        country = payload.country.strip() if payload.country is not None else existing["country"]
        aliases = (
            [a.strip() for a in payload.aliases if a.strip()]
            if payload.aliases is not None
            else json.loads(existing["aliases_json"])
        )
        domain = (
            payload.official_domain.strip().lower().removeprefix("https://").removeprefix("http://").strip("/")
            if payload.official_domain is not None
            else existing["official_domain"]
        )
        ambassador_urls = (
            [u.strip() for u in payload.ambassador_urls if u.strip()]
            if payload.ambassador_urls is not None
            else json.loads(existing["ambassador_urls_json"])
        )
        subreddits = (
            [s.strip().removeprefix("r/") for s in payload.subreddits if s.strip()]
            if payload.subreddits is not None
            else json.loads(existing["subreddits_json"])
        )
        now = utc_now_iso()
        try:
            conn.execute(
                """
                UPDATE universities
                SET name = ?, country = ?, aliases_json = ?, official_domain = ?,
                    ambassador_urls_json = ?, subreddits_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    name,
                    country,
                    json.dumps(aliases),
                    domain,
                    json.dumps(ambassador_urls),
                    json.dumps(subreddits),
                    now,
                    uni_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="University name conflicts with existing entry.") from exc
        row = conn.execute("SELECT * FROM universities WHERE id = ?", (uni_id,)).fetchone()
        return _row_to_university(row)


@router.delete("/api/universities/{uni_id}", status_code=204)
def delete_university(uni_id: str) -> None:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM universities WHERE id = ?", (uni_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="University not found.")


@router.get("/api/programs", response_model=list[ProgramOut])
def list_programs() -> list[ProgramOut]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM programs ORDER BY name ASC").fetchall()
        return [_row_to_program(r) for r in rows]


@router.post("/api/programs", response_model=ProgramOut, status_code=201)
def create_program(payload: ProgramCreate) -> ProgramOut:
    prog_id = str(uuid.uuid4())
    now = utc_now_iso()
    keywords = [k.strip() for k in payload.department_keywords if k.strip()]
    if not keywords:
        keywords = [payload.name.strip()]
    with db_session() as conn:
        try:
            conn.execute(
                """
                INSERT INTO programs (id, name, degree_level, department_keywords_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (prog_id, payload.name.strip(), payload.degree_level.value, json.dumps(keywords), now),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="A program with this name already exists.") from exc
        row = conn.execute("SELECT * FROM programs WHERE id = ?", (prog_id,)).fetchone()
        return _row_to_program(row)


@router.patch("/api/programs/{prog_id}", response_model=ProgramOut)
def update_program(prog_id: str, payload: ProgramUpdate) -> ProgramOut:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM programs WHERE id = ?", (prog_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Program not found.")
        name = payload.name.strip() if payload.name is not None else existing["name"]
        degree_level = payload.degree_level.value if payload.degree_level is not None else existing["degree_level"]
        keywords = (
            [k.strip() for k in payload.department_keywords if k.strip()]
            if payload.department_keywords is not None
            else json.loads(existing["department_keywords_json"])
        )
        try:
            conn.execute(
                """
                UPDATE programs
                SET name = ?, degree_level = ?, department_keywords_json = ?
                WHERE id = ?
                """,
                (name, degree_level, json.dumps(keywords), prog_id),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Program name conflicts with existing entry.") from exc
        row = conn.execute("SELECT * FROM programs WHERE id = ?", (prog_id,)).fetchone()
        return _row_to_program(row)


@router.delete("/api/programs/{prog_id}", status_code=204)
def delete_program(prog_id: str) -> None:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM programs WHERE id = ?", (prog_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Program not found.")
