"""Background Research Orchestrator with persistent SQLite checkpoints, pause/resume/cancel, and retry."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import uuid
from typing import Any

from app.ai.llm_client import LLMClient
from app.config import Settings, get_settings
from app.db.database import db_session, utc_now_iso
from app.db.models import JobStatus, ResearchConfigCreate
from app.pipeline.deduplicator import upsert_lead_with_dedup
from app.pipeline.outreach import OutreachGenerator
from app.pipeline.scorer import RelevanceScorer
from app.pipeline.verifier import ProfileVerifier
from app.privacy.sanitizer import canonicalize_url, redact_secrets_for_log, sanitize_text
from app.search.base import RawSearchResult, SearchProviderError
from app.search.query_generator import QueryGenerator
from app.search.registry import SearchProviderRegistry


class DuplicateActiveJobError(RuntimeError):
    """Raised when an identical research configuration already has an active running/paused job."""


class ResearchJobManager:
    """Coordinates long-running background research jobs with pause/resume/cancel and checkpoint recovery."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._control_flags: dict[str, str] = {}  # job_id -> "running" | "paused" | "cancelled"

    def _log(self, conn: sqlite3.Connection, job_id: str, level: str, stage: str, message: str) -> None:
        conn.execute(
            """
            INSERT INTO job_logs (job_id, level, stage, message, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (job_id, level, stage, redact_secrets_for_log(message)[:500], utc_now_iso()),
        )

    def _config_fingerprint(self, snapshot: dict[str, Any]) -> str:
        relevant = {
            "universities": sorted(u["id"] for u in snapshot.get("universities", [])),
            "programs": sorted(p["id"] for p in snapshot.get("programs", [])),
            "degree_level": snapshot.get("degree_level", ""),
            "enabled_platforms": sorted(snapshot.get("enabled_platforms", [])),
            "application_year": snapshot.get("application_year", ""),
        }
        return hashlib.sha256(json.dumps(relevant, sort_keys=True).encode("utf-8")).hexdigest()

    async def create_and_start_job(
        self,
        *,
        project_name: str,
        config_id: str | None,
        config_data: ResearchConfigCreate,
        universities: list[dict[str, Any]],
        programs: list[dict[str, Any]],
    ) -> str:
        snapshot = {
            "target_country": config_data.target_country,
            "degree_level": config_data.degree_level.value,
            "undergrad_field": config_data.undergrad_field,
            "home_country": config_data.home_country,
            "research_interests": config_data.research_interests,
            "application_year": config_data.application_year,
            "max_results_per_university": config_data.max_results_per_university,
            "min_match_score": config_data.min_match_score,
            "enabled_platforms": config_data.enabled_platforms,
            "universities": universities,
            "programs": programs,
        }
        fingerprint = self._config_fingerprint(snapshot)
        snapshot["fingerprint"] = fingerprint

        now = utc_now_iso()
        job_id = str(uuid.uuid4())

        with db_session() as conn:
            # Prevent accidental duplicate active jobs
            active_rows = conn.execute(
                "SELECT id, project_name, config_snapshot_json FROM research_jobs WHERE status IN ('queued', 'running', 'paused')"
            ).fetchall()
            for r in active_rows:
                snap = json.loads(r["config_snapshot_json"])
                if snap.get("fingerprint") == fingerprint:
                    raise DuplicateActiveJobError(
                        f"An active research job ('{r['project_name']}') with the same configuration is already {r['id']}."
                    )

            conn.execute(
                """
                INSERT INTO research_jobs (
                    id, project_name, config_id, config_snapshot_json,
                    status, current_stage, current_message,
                    started_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'queued', 'planning', 'Generating search plan...', ?, ?, ?)
                """,
                (job_id, project_name, config_id, json.dumps(snapshot), now, now, now),
            )
            self._log(conn, job_id, "info", "planning", f"Initialized research project: {project_name}")

        self._spawn_worker(job_id, is_resume=False)
        return job_id

    def _spawn_worker(self, job_id: str, *, is_resume: bool) -> None:
        existing = self._tasks.get(job_id)
        if existing and not existing.done():
            return
        self._control_flags[job_id] = "running"
        task = asyncio.create_task(self._run_job(job_id, is_resume=is_resume))
        self._tasks[job_id] = task

    def pause_job(self, job_id: str) -> None:
        self._control_flags[job_id] = "paused"
        with db_session() as conn:
            conn.execute(
                """
                UPDATE research_jobs
                SET status = 'paused', current_message = 'Research paused by user.', updated_at = ?
                WHERE id = ? AND status IN ('queued', 'running')
                """,
                (utc_now_iso(), job_id),
            )
            self._log(conn, job_id, "info", "control", "Job paused by user.")

    def cancel_job(self, job_id: str) -> None:
        self._control_flags[job_id] = "cancelled"
        with db_session() as conn:
            conn.execute(
                """
                UPDATE research_jobs
                SET status = 'cancelled', current_message = 'Research cancelled by user.',
                    completed_at = ?, updated_at = ?
                WHERE id = ? AND status IN ('queued', 'running', 'paused', 'interrupted')
                """,
                (utc_now_iso(), utc_now_iso(), job_id),
            )
            self._log(conn, job_id, "warning", "control", "Job cancelled by user.")

    def resume_job(self, job_id: str) -> None:
        with db_session() as conn:
            row = conn.execute("SELECT status FROM research_jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                raise ValueError("Research job not found.")
            if row["status"] not in {"paused", "interrupted", "failed"}:
                raise ValueError(f"Cannot resume job in status '{row['status']}'.")
            conn.execute(
                "UPDATE search_tasks SET status = 'pending' WHERE job_id = ? AND status = 'running'",
                (job_id,),
            )
            conn.execute(
                """
                UPDATE research_jobs
                SET status = 'running', current_message = 'Resuming research from checkpoint...', updated_at = ?
                WHERE id = ?
                """,
                (utc_now_iso(), job_id),
            )
            self._log(conn, job_id, "info", "control", "Resuming research from saved checkpoint.")
        self._spawn_worker(job_id, is_resume=True)

    def retry_failed_tasks(self, job_id: str) -> int:
        with db_session() as conn:
            cur = conn.execute(
                """
                UPDATE search_tasks
                SET status = 'pending', error_message = ''
                WHERE job_id = ? AND status = 'failed'
                """,
                (job_id,),
            )
            count = cur.rowcount
            if count > 0:
                conn.execute(
                    """
                    UPDATE research_jobs
                    SET status = 'running', failed_queries = 0,
                        current_message = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (f"Retrying {count} failed search task(s)...", utc_now_iso(), job_id),
                )
                self._log(conn, job_id, "info", "retry", f"Re-queued {count} failed search task(s).")
        if count > 0:
            self._spawn_worker(job_id, is_resume=True)
        return count

    def _is_stopped(self, job_id: str) -> str | None:
        flag = self._control_flags.get(job_id)
        if flag in {"paused", "cancelled"}:
            return flag
        return None

    async def _run_job(self, job_id: str, *, is_resume: bool) -> None:
        try:
            settings: Settings = get_settings()
            llm = LLMClient(settings)
            registry = SearchProviderRegistry(settings)
            query_gen = QueryGenerator(llm)
            verifier = ProfileVerifier(llm)
            scorer = RelevanceScorer(llm)
            outreach_gen = OutreachGenerator(llm)

            with db_session() as conn:
                job_row = conn.execute("SELECT * FROM research_jobs WHERE id = ?", (job_id,)).fetchone()
                if not job_row:
                    return
                snapshot = json.loads(job_row["config_snapshot_json"])
                conn.execute(
                    "UPDATE research_jobs SET status = 'running', updated_at = ? WHERE id = ?",
                    (utc_now_iso(), job_id),
                )

            universities: list[dict[str, Any]] = snapshot["universities"]
            programs: list[dict[str, Any]] = snapshot["programs"]
            uni_by_name = {u["name"]: u for u in universities}
            prog_by_name = {p["name"]: p for p in programs}

            # --- STAGE 1: RESEARCH PLANNING ---
            with db_session() as conn:
                existing_tasks_count = conn.execute(
                    "SELECT COUNT(*) FROM search_tasks WHERE job_id = ?", (job_id,)
                ).fetchone()[0]

            if not is_resume or existing_tasks_count == 0:
                with db_session() as conn:
                    conn.execute(
                        "UPDATE research_jobs SET current_stage = 'planning', current_message = 'Planning dynamic multi-platform search queries...', updated_at = ? WHERE id = ?",
                        (utc_now_iso(), job_id),
                    )
                generated = await query_gen.generate_for_job(
                    universities=universities,
                    programs=programs,
                    degree_level=snapshot["degree_level"],
                    enabled_platforms=snapshot["enabled_platforms"],
                    undergrad_field=snapshot.get("undergrad_field", ""),
                    home_country=snapshot.get("home_country", ""),
                    research_interests=snapshot.get("research_interests", ""),
                    application_year=snapshot.get("application_year", ""),
                )

                with db_session() as conn:
                    for q in generated:
                        provider, unavailable_reason = registry.select_provider_for_platform(q.platform_category)
                        provider_name = provider.name if provider else f"unconfigured:{q.platform_category}"
                        conn.execute(
                            """
                            INSERT INTO search_tasks (
                                id, job_id, university_id, university_name, program_name,
                                platform, provider_name, query_text, intent_label, priority, status
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                            """,
                            (
                                str(uuid.uuid4()),
                                job_id,
                                q.university_id,
                                q.university_name,
                                q.program_name,
                                q.platform_label,
                                provider_name,
                                q.query_text,
                                q.intent_label,
                                q.priority,
                            ),
                        )
                    conn.execute(
                        """
                        UPDATE research_jobs
                        SET total_queries = ?, current_stage = 'discovery',
                            current_message = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (len(generated), f"Planned {len(generated)} search queries across selected platforms.", utc_now_iso(), job_id),
                    )
                    self._log(conn, job_id, "info", "planning", f"Generated {len(generated)} search queries.")

            # --- STAGE 2: PUBLIC WEB DISCOVERY ---
            max_per_uni = int(snapshot.get("max_results_per_university", 20))
            while True:
                stop_reason = self._is_stopped(job_id)
                if stop_reason:
                    return

                with db_session() as conn:
                    task_row = conn.execute(
                        """
                        SELECT * FROM search_tasks
                        WHERE job_id = ? AND status = 'pending'
                        ORDER BY priority DESC, university_name ASC
                        LIMIT 1
                        """,
                        (job_id,),
                    ).fetchone()
                    if not task_row:
                        break

                    uni_collected = conn.execute(
                        "SELECT COUNT(*) FROM raw_results WHERE job_id = ? AND university_name = ?",
                        (job_id, task_row["university_name"]),
                    ).fetchone()[0]

                    if uni_collected >= max_per_uni:
                        conn.execute(
                            "UPDATE search_tasks SET status = 'skipped', error_message = 'University result cap reached', executed_at = ? WHERE id = ?",
                            (utc_now_iso(), task_row["id"]),
                        )
                        continue

                    conn.execute(
                        "UPDATE search_tasks SET status = 'running' WHERE id = ?",
                        (task_row["id"],),
                    )
                    short_uni = task_row["university_name"].split("(")[0].strip()
                    conn.execute(
                        """
                        UPDATE research_jobs
                        SET current_stage = 'discovery',
                            current_message = ?,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (f"{short_uni}: Searching {task_row['platform']} ({task_row['intent_label']})", utc_now_iso(), job_id),
                    )

                # Execute outside DB lock
                uni_obj = uni_by_name.get(task_row["university_name"], {})
                pname = task_row["provider_name"]
                if pname.startswith("unconfigured:"):
                    plat_cat = pname.split(":", 1)[1]
                    provider, reason = registry.select_provider_for_platform(plat_cat)
                else:
                    provider = registry.get(pname)
                    reason = f"Provider {pname} unavailable."

                if provider is None:
                    with db_session() as conn:
                        conn.execute(
                            "UPDATE search_tasks SET status = 'failed', error_message = ?, executed_at = ? WHERE id = ?",
                            (reason, utc_now_iso(), task_row["id"]),
                        )
                        conn.execute(
                            "UPDATE research_jobs SET failed_queries = failed_queries + 1, updated_at = ? WHERE id = ?",
                            (utc_now_iso(), job_id),
                        )
                        self._log(conn, job_id, "warning", "discovery", f"[{task_row['platform']}] {reason}")
                    continue

                try:
                    if provider.name == "official_university":
                        found: list[RawSearchResult] = await provider.search(  # type: ignore[call-arg]
                            task_row["query_text"],
                            limit=min(8, max_per_uni - uni_collected),
                            official_domain=uni_obj.get("official_domain", ""),
                            ambassador_urls=uni_obj.get("ambassador_urls", []),
                        )
                    else:
                        found = await provider.search(
                            task_row["query_text"],
                            limit=min(8, max_per_uni - uni_collected),
                            official_domain=uni_obj.get("official_domain", ""),
                            subreddits=uni_obj.get("subreddits", []),
                        )

                    with db_session() as conn:
                        inserted = 0
                        for r in found:
                            # Deduplicate exact raw URL within same job before insertion
                            dup_raw = conn.execute(
                                "SELECT id FROM raw_results WHERE job_id = ? AND canonical_url = ?",
                                (job_id, canonicalize_url(r.source_url)),
                            ).fetchone()
                            if dup_raw:
                                continue
                            conn.execute(
                                """
                                INSERT INTO raw_results (
                                    id, job_id, search_task_id, university_name, program_name,
                                    platform, provider_name, search_query, source_url, canonical_url,
                                    title, snippet, author_hint, published_date, extra_metadata_json,
                                    processed, discovered_at
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                                """,
                                (
                                    str(uuid.uuid4()),
                                    job_id,
                                    task_row["id"],
                                    task_row["university_name"],
                                    task_row["program_name"],
                                    r.platform,
                                    r.provider_name,
                                    r.search_query,
                                    r.source_url,
                                    r.canonical_url,
                                    r.title,
                                    r.snippet,
                                    r.author_hint,
                                    r.published_date,
                                    json.dumps(r.extra_metadata),
                                    utc_now_iso(),
                                ),
                            )
                            inserted += 1

                        conn.execute(
                            "UPDATE search_tasks SET status = 'completed', result_count = ?, executed_at = ? WHERE id = ?",
                            (inserted, utc_now_iso(), task_row["id"]),
                        )
                        conn.execute(
                            """
                            UPDATE research_jobs
                            SET completed_queries = completed_queries + 1,
                                raw_results_count = raw_results_count + ?,
                                updated_at = ?
                            WHERE id = ?
                            """,
                            (inserted, utc_now_iso(), job_id),
                        )
                        if inserted > 0:
                            self._log(
                                conn,
                                job_id,
                                "info",
                                "discovery",
                                f"{task_row['university_name']} [{task_row['platform']}]: collected {inserted} new result(s).",
                            )
                except SearchProviderError as exc:
                    with db_session() as conn:
                        err_msg = redact_secrets_for_log(str(exc))[:350]
                        conn.execute(
                            "UPDATE search_tasks SET status = 'failed', error_message = ?, executed_at = ? WHERE id = ?",
                            (err_msg, utc_now_iso(), task_row["id"]),
                        )
                        conn.execute(
                            "UPDATE research_jobs SET failed_queries = failed_queries + 1, updated_at = ? WHERE id = ?",
                            (utc_now_iso(), job_id),
                        )
                        self._log(conn, job_id, "error", "discovery", f"{task_row['platform']} search failed: {err_msg}")
                except Exception as exc:
                    with db_session() as conn:
                        err_msg = redact_secrets_for_log(str(exc))[:350]
                        conn.execute(
                            "UPDATE search_tasks SET status = 'failed', error_message = ?, executed_at = ? WHERE id = ?",
                            (err_msg, utc_now_iso(), task_row["id"]),
                        )
                        conn.execute(
                            "UPDATE research_jobs SET failed_queries = failed_queries + 1, updated_at = ? WHERE id = ?",
                            (utc_now_iso(), job_id),
                        )
                        self._log(conn, job_id, "error", "discovery", f"Unexpected error: {err_msg}")

            # --- STAGE 3-6: VERIFICATION, SCORING, DEDUPLICATION, OUTREACH ---
            min_score = int(snapshot.get("min_match_score", 5))
            with db_session() as conn:
                unprocessed = conn.execute(
                    "SELECT * FROM raw_results WHERE job_id = ? AND processed = 0 ORDER BY discovered_at ASC",
                    (job_id,),
                ).fetchall()
                total_raw = len(unprocessed)

            for idx, rrow in enumerate(unprocessed, start=1):
                if self._is_stopped(job_id):
                    return

                with db_session() as conn:
                    conn.execute(
                        """
                        UPDATE research_jobs
                        SET current_stage = 'verification',
                            current_message = ?,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (f"Verification, scoring & outreach: {idx}/{total_raw} results reviewed", utc_now_iso(), job_id),
                    )

                raw_obj = RawSearchResult(
                    source_url=rrow["source_url"],
                    title=rrow["title"],
                    snippet=rrow["snippet"],
                    platform=rrow["platform"],
                    provider_name=rrow["provider_name"],
                    search_query=rrow["search_query"],
                    author_hint=rrow["author_hint"],
                    published_date=rrow["published_date"],
                    extra_metadata=json.loads(rrow["extra_metadata_json"]),
                )
                uni_obj = uni_by_name.get(rrow["university_name"], {"name": rrow["university_name"], "aliases": [rrow["university_name"]], "official_domain": ""})
                prog_obj = prog_by_name.get(rrow["program_name"], {"name": rrow["program_name"], "department_keywords": [rrow["program_name"]]})

                profile = await verifier.verify(
                    raw_obj,
                    target_university=uni_obj,
                    target_program=prog_obj,
                    degree_level=snapshot["degree_level"],
                )
                score_res = await scorer.score(
                    profile,
                    target_university_name=uni_obj["name"],
                    target_program_name=prog_obj["name"],
                )

                # Keep leads meeting min_match_score, plus any Partially Verified / Official Ambassador leads >= max(1, min_score - 1)
                passes_threshold = score_res.match_score >= min_score or (
                    profile.verification_status in {"Verified", "Partially Verified"}
                    and score_res.match_score >= max(1, min_score - 1)
                )

                if passes_threshold:
                    draft = await outreach_gen.generate(
                        profile,
                        platform=raw_obj.platform,
                        target_program=prog_obj["name"],
                        undergrad_field=snapshot.get("undergrad_field", ""),
                        research_interests=snapshot.get("research_interests", ""),
                    )
                    with db_session() as conn:
                        outcome = upsert_lead_with_dedup(
                            conn,
                            job_id=job_id,
                            raw=raw_obj,
                            profile=profile,
                            score_res=score_res,
                            drafted_message=draft.message,
                            outreach_needs_review=draft.needs_human_review,
                        )
                        conn.execute("UPDATE raw_results SET processed = 1 WHERE id = ?", (rrow["id"],))
                        conn.execute(
                            """
                            UPDATE research_jobs
                            SET verified_count = verified_count + 1,
                                leads_created_count = leads_created_count + ?,
                                updated_at = ?
                            WHERE id = ?
                            """,
                            (1 if outcome.action == "created" else 0, utc_now_iso(), job_id),
                        )
                else:
                    with db_session() as conn:
                        conn.execute("UPDATE raw_results SET processed = 1 WHERE id = ?", (rrow["id"],))
                        conn.execute(
                            "UPDATE research_jobs SET verified_count = verified_count + 1, updated_at = ? WHERE id = ?",
                            (utc_now_iso(), job_id),
                        )

            # --- FINALIZE JOB ---
            with db_session() as conn:
                stats = conn.execute(
                    """
                    SELECT
                        SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS ok_cnt,
                        SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS fail_cnt
                    FROM search_tasks WHERE job_id = ?
                    """,
                    (job_id,),
                ).fetchone()
                ok_cnt = stats["ok_cnt"] or 0
                fail_cnt = stats["fail_cnt"] or 0
                raw_cnt = conn.execute("SELECT raw_results_count, leads_created_count FROM research_jobs WHERE id = ?", (job_id,)).fetchone()

                error_summary = ""
                final_status = JobStatus.COMPLETED.value
                if ok_cnt == 0 and fail_cnt > 0:
                    final_status = JobStatus.FAILED.value
                    error_summary = (
                        f"All {fail_cnt} search task(s) failed. Check API Integrations to configure Search API keys "
                        "(Google CSE, Brave Search, Serper, or Bing) or inspect search errors below."
                    )
                elif fail_cnt > 0:
                    error_summary = f"{fail_cnt} search task(s) encountered errors while {ok_cnt} succeeded."

                msg = (
                    f"Completed: {raw_cnt['leads_created_count']} lead(s) saved from {raw_cnt['raw_results_count']} public result(s)."
                    if final_status == JobStatus.COMPLETED.value
                    else error_summary
                )

                conn.execute(
                    """
                    UPDATE research_jobs
                    SET status = ?, current_stage = 'completed', current_message = ?,
                        error_summary = ?, completed_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (final_status, msg, error_summary, utc_now_iso(), utc_now_iso(), job_id),
                )
                self._log(conn, job_id, "info" if final_status == "completed" else "error", "completed", msg)

        except Exception as exc:
            with db_session() as conn:
                err = redact_secrets_for_log(str(exc))[:400]
                conn.execute(
                    """
                    UPDATE research_jobs
                    SET status = 'failed', current_message = ?, error_summary = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (f"Job aborted: {err}", err, utc_now_iso(), job_id),
                )
                self._log(conn, job_id, "error", "orchestrator", f"Fatal job error: {err}")


job_manager = ResearchJobManager()
