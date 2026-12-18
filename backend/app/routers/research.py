"""Research execution, job monitoring, pause/resume/cancel, and history endpoints."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException

from app.db.database import db_session
from app.db.models import (
    JobLogOut,
    ResearchConfigCreate,
    ResearchJobOut,
    SearchTaskOut,
    StartResearchRequest,
)
from app.pipeline.orchestrator import DuplicateActiveJobError, job_manager
from app.routers.configs import create_config

router = APIRouter(prefix="/api/research", tags=["Research Execution"])


def _row_to_job(r: sqlite3.Row) -> ResearchJobOut:
    return ResearchJobOut(
        id=r["id"],
        project_name=r["project_name"],
        config_id=r["config_id"],
        config_snapshot=json.loads(r["config_snapshot_json"]),
        status=r["status"],
        current_stage=r["current_stage"],
        current_message=r["current_message"],
        total_queries=r["total_queries"],
        completed_queries=r["completed_queries"],
        failed_queries=r["failed_queries"],
        raw_results_count=r["raw_results_count"],
        verified_count=r["verified_count"],
        leads_created_count=r["leads_created_count"],
        error_summary=r["error_summary"],
        started_at=r["started_at"],
        completed_at=r["completed_at"],
        created_at=r["created_at"],
        updated_at=r["updated_at"],
    )


def _row_to_task(r: sqlite3.Row) -> SearchTaskOut:
    return SearchTaskOut(
        id=r["id"],
        job_id=r["job_id"],
        university_id=r["university_id"],
        university_name=r["university_name"],
        program_name=r["program_name"],
        platform=r["platform"],
        provider_name=r["provider_name"],
        query_text=r["query_text"],
        intent_label=r["intent_label"],
        priority=r["priority"],
        status=r["status"],
        result_count=r["result_count"],
        error_message=r["error_message"],
        executed_at=r["executed_at"],
    )


@router.get("/jobs", response_model=list[ResearchJobOut])
def list_jobs() -> list[ResearchJobOut]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM research_jobs ORDER BY created_at DESC").fetchall()
        return [_row_to_job(r) for r in rows]


@router.post("/start", response_model=ResearchJobOut, status_code=201)
async def start_research(payload: StartResearchRequest) -> ResearchJobOut:
    cfg_data: ResearchConfigCreate | None = payload.config
    config_id = payload.config_id

    if config_id and cfg_data is None:
        with db_session() as conn:
            crow = conn.execute("SELECT * FROM research_configs WHERE id = ?", (config_id,)).fetchone()
            if not crow:
                raise HTTPException(status_code=404, detail="Saved configuration not found.")
            cfg_data = ResearchConfigCreate(
                name=crow["name"],
                target_country=crow["target_country"],
                university_ids=json.loads(crow["university_ids_json"]),
                program_ids=json.loads(crow["program_ids_json"]),
                degree_level=crow["degree_level"],
                undergrad_field=crow["undergrad_field"],
                home_country=crow["home_country"],
                research_interests=crow["research_interests"],
                application_year=crow["application_year"],
                max_results_per_university=crow["max_results_per_university"],
                min_match_score=crow["min_match_score"],
                enabled_platforms=json.loads(crow["enabled_platforms_json"]),
            )

    if cfg_data is None:
        raise HTTPException(status_code=400, detail="Either config_id or config payload must be provided.")

    if payload.save_config and config_id is None:
        saved = create_config(cfg_data)
        config_id = saved.id

    # Resolve universities and programs from DB
    with db_session() as conn:
        u_placeholders = ",".join("?" for _ in cfg_data.university_ids)
        u_rows = conn.execute(
            f"SELECT * FROM universities WHERE id IN ({u_placeholders})",
            tuple(cfg_data.university_ids),
        ).fetchall()
        p_placeholders = ",".join("?" for _ in cfg_data.program_ids)
        p_rows = conn.execute(
            f"SELECT * FROM programs WHERE id IN ({p_placeholders})",
            tuple(cfg_data.program_ids),
        ).fetchall()

    if not u_rows:
        raise HTTPException(status_code=400, detail="At least one valid university must be selected.")
    if not p_rows:
        raise HTTPException(status_code=400, detail="At least one valid program must be selected.")

    universities = [
        {
            "id": r["id"],
            "name": r["name"],
            "country": r["country"],
            "aliases": json.loads(r["aliases_json"]),
            "official_domain": r["official_domain"],
            "ambassador_urls": json.loads(r["ambassador_urls_json"]),
            "subreddits": json.loads(r["subreddits_json"]),
        }
        for r in u_rows
    ]
    programs = [
        {
            "id": r["id"],
            "name": r["name"],
            "degree_level": r["degree_level"],
            "department_keywords": json.loads(r["department_keywords_json"]),
        }
        for r in p_rows
    ]

    project_name = (payload.project_name or cfg_data.name or f"{cfg_data.target_country} – {programs[0]['name']}").strip()

    try:
        job_id = await job_manager.create_and_start_job(
            project_name=project_name,
            config_id=config_id,
            config_data=cfg_data,
            universities=universities,
            programs=programs,
        )
    except DuplicateActiveJobError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    with db_session() as conn:
        row = conn.execute("SELECT * FROM research_jobs WHERE id = ?", (job_id,)).fetchone()
        return _row_to_job(row)


@router.get("/jobs/{job_id}", response_model=ResearchJobOut)
def get_job(job_id: str) -> ResearchJobOut:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM research_jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Research job not found.")
        return _row_to_job(row)


@router.get("/jobs/{job_id}/tasks", response_model=list[SearchTaskOut])
def list_job_tasks(job_id: str, status: str | None = None) -> list[SearchTaskOut]:
    with db_session() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM search_tasks WHERE job_id = ? AND status = ? ORDER BY priority DESC",
                (job_id, status),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM search_tasks WHERE job_id = ? ORDER BY priority DESC",
                (job_id,),
            ).fetchall()
        return [_row_to_task(r) for r in rows]


@router.get("/jobs/{job_id}/logs", response_model=list[JobLogOut])
def list_job_logs(job_id: str, limit: int = 100) -> list[JobLogOut]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM job_logs WHERE job_id = ? ORDER BY id DESC LIMIT ?",
            (job_id, max(1, min(limit, 500))),
        ).fetchall()
        return [
            JobLogOut(
                id=r["id"],
                job_id=r["job_id"],
                level=r["level"],
                stage=r["stage"],
                message=r["message"],
                created_at=r["created_at"],
            )
            for r in rows
        ]


@router.post("/jobs/{job_id}/pause", response_model=ResearchJobOut)
def pause_job(job_id: str) -> ResearchJobOut:
    job_manager.pause_job(job_id)
    return get_job(job_id)


@router.post("/jobs/{job_id}/resume", response_model=ResearchJobOut)
def resume_job(job_id: str) -> ResearchJobOut:
    try:
        job_manager.resume_job(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return get_job(job_id)


@router.post("/jobs/{job_id}/cancel", response_model=ResearchJobOut)
def cancel_job(job_id: str) -> ResearchJobOut:
    job_manager.cancel_job(job_id)
    return get_job(job_id)


@router.post("/jobs/{job_id}/retry-failed")
def retry_failed(job_id: str) -> dict[str, Any]:
    count = job_manager.retry_failed_tasks(job_id)
    return {"requeued": count, "job": get_job(job_id).model_dump()}


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str) -> None:
    job_manager.cancel_job(job_id)
    with db_session() as conn:
        cur = conn.execute("DELETE FROM research_jobs WHERE id = ?", (job_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Research job not found.")
