"""SQLite persistence layer with WAL mode, schema migrations, and default seed catalog."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.config import get_settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS app_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS universities (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    country TEXT NOT NULL DEFAULT 'Germany',
    aliases_json TEXT NOT NULL DEFAULT '[]',
    official_domain TEXT NOT NULL DEFAULT '',
    ambassador_urls_json TEXT NOT NULL DEFAULT '[]',
    subreddits_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS programs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    degree_level TEXT NOT NULL DEFAULT 'Master''s',
    department_keywords_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS research_configs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    target_country TEXT NOT NULL DEFAULT 'Germany',
    university_ids_json TEXT NOT NULL,
    program_ids_json TEXT NOT NULL,
    degree_level TEXT NOT NULL DEFAULT 'Master''s',
    undergrad_field TEXT NOT NULL DEFAULT '',
    home_country TEXT NOT NULL DEFAULT '',
    research_interests TEXT NOT NULL DEFAULT '',
    application_year TEXT NOT NULL DEFAULT '',
    max_results_per_university INTEGER NOT NULL DEFAULT 20,
    min_match_score INTEGER NOT NULL DEFAULT 5,
    enabled_platforms_json TEXT NOT NULL DEFAULT '["linkedin","ambassador","reddit","youtube_instagram","github_portfolio"]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS research_jobs (
    id TEXT PRIMARY KEY,
    project_name TEXT NOT NULL,
    config_id TEXT,
    config_snapshot_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    current_stage TEXT NOT NULL DEFAULT 'planning',
    current_message TEXT NOT NULL DEFAULT '',
    total_queries INTEGER NOT NULL DEFAULT 0,
    completed_queries INTEGER NOT NULL DEFAULT 0,
    failed_queries INTEGER NOT NULL DEFAULT 0,
    raw_results_count INTEGER NOT NULL DEFAULT 0,
    verified_count INTEGER NOT NULL DEFAULT 0,
    leads_created_count INTEGER NOT NULL DEFAULT 0,
    error_summary TEXT NOT NULL DEFAULT '',
    started_at TEXT,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS search_tasks (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES research_jobs(id) ON DELETE CASCADE,
    university_id TEXT NOT NULL,
    university_name TEXT NOT NULL,
    program_name TEXT NOT NULL,
    platform TEXT NOT NULL,
    provider_name TEXT NOT NULL,
    query_text TEXT NOT NULL,
    intent_label TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 5,
    status TEXT NOT NULL DEFAULT 'pending',
    result_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT NOT NULL DEFAULT '',
    executed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_search_tasks_job_status ON search_tasks(job_id, status);

CREATE TABLE IF NOT EXISTS raw_results (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES research_jobs(id) ON DELETE CASCADE,
    search_task_id TEXT NOT NULL REFERENCES search_tasks(id) ON DELETE CASCADE,
    university_name TEXT NOT NULL,
    program_name TEXT NOT NULL,
    platform TEXT NOT NULL,
    provider_name TEXT NOT NULL,
    search_query TEXT NOT NULL,
    source_url TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    snippet TEXT NOT NULL DEFAULT '',
    author_hint TEXT NOT NULL DEFAULT '',
    published_date TEXT NOT NULL DEFAULT 'Unknown',
    extra_metadata_json TEXT NOT NULL DEFAULT '{}',
    processed INTEGER NOT NULL DEFAULT 0,
    discovered_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_raw_results_job_processed ON raw_results(job_id, processed);

CREATE TABLE IF NOT EXISTS leads (
    id TEXT PRIMARY KEY,
    lead_code TEXT NOT NULL UNIQUE,
    job_id TEXT NOT NULL REFERENCES research_jobs(id) ON DELETE CASCADE,
    name_or_username TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    university TEXT NOT NULL,
    program_degree TEXT NOT NULL,
    student_status TEXT NOT NULL,
    platform TEXT NOT NULL,
    profile_url TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    public_context_snippet TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    verification_details_json TEXT NOT NULL DEFAULT '{}',
    match_score INTEGER NOT NULL,
    score_breakdown_json TEXT NOT NULL DEFAULT '{}',
    match_reason TEXT NOT NULL,
    drafted_outreach_message TEXT NOT NULL DEFAULT '',
    outreach_needs_review INTEGER NOT NULL DEFAULT 0,
    outreach_status TEXT NOT NULL DEFAULT 'Not Contacted',
    possible_duplicate_of TEXT,
    duplicate_confidence TEXT NOT NULL DEFAULT '',
    discovered_at TEXT NOT NULL,
    publication_date TEXT NOT NULL DEFAULT 'Unknown',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_leads_job ON leads(job_id);
CREATE INDEX IF NOT EXISTS idx_leads_canonical ON leads(canonical_url);
CREATE INDEX IF NOT EXISTS idx_leads_norm_name ON leads(normalized_name, university);

CREATE TABLE IF NOT EXISTS lead_sources (
    id TEXT PRIMARY KEY,
    lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    platform TEXT NOT NULL,
    provider_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    search_query TEXT NOT NULL,
    evidence_snippet TEXT NOT NULL,
    publication_date TEXT NOT NULL DEFAULT 'Unknown',
    discovered_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_lead_sources_lead_id ON lead_sources(lead_id);

CREATE TABLE IF NOT EXISTS job_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES research_jobs(id) ON DELETE CASCADE,
    level TEXT NOT NULL,
    stage TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gdpr_reviews (
    id TEXT PRIMARY KEY,
    purpose TEXT NOT NULL,
    lawful_basis TEXT NOT NULL,
    balancing_test_notes TEXT NOT NULL,
    legal_review_completed INTEGER NOT NULL DEFAULT 0,
    reviewer_name TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


DEFAULT_UNIVERSITIES = [
    {
        "name": "Technical University of Munich (TUM)",
        "country": "Germany",
        "aliases": ["TUM", "Technical University of Munich", "Technische Universität München", "TU München"],
        "official_domain": "tum.de",
        "ambassador_urls": [],
        "subreddits": ["tum", "masters_germany", "studying_in_germany", "germany"],
    },
    {
        "name": "RWTH Aachen University",
        "country": "Germany",
        "aliases": ["RWTH", "RWTH Aachen", "RWTH Aachen University", "Rheinisch-Westfälische Technische Hochschule Aachen"],
        "official_domain": "rwth-aachen.de",
        "ambassador_urls": [],
        "subreddits": ["rwth", "aachen", "masters_germany", "studying_in_germany"],
    },
    {
        "name": "TU Berlin",
        "country": "Germany",
        "aliases": ["TU Berlin", "Technische Universität Berlin", "Technical University of Berlin"],
        "official_domain": "tu.berlin",
        "ambassador_urls": [],
        "subreddits": ["tuberlin", "berlin", "masters_germany", "studying_in_germany"],
    },
    {
        "name": "FAU Erlangen-Nürnberg",
        "country": "Germany",
        "aliases": ["FAU", "FAU Erlangen", "FAU Erlangen-Nürnberg", "Friedrich-Alexander-Universität Erlangen-Nürnberg"],
        "official_domain": "fau.eu",
        "ambassador_urls": [],
        "subreddits": ["fau", "erlangen", "masters_germany", "studying_in_germany"],
    },
    {
        "name": "University of Stuttgart",
        "country": "Germany",
        "aliases": ["Uni Stuttgart", "University of Stuttgart", "Universität Stuttgart"],
        "official_domain": "uni-stuttgart.de",
        "ambassador_urls": [],
        "subreddits": ["stuttgart", "masters_germany", "studying_in_germany"],
    },
]

DEFAULT_PROGRAMS = [
    {
        "name": "M.Sc. Computer Science",
        "degree_level": "Master's",
        "department_keywords": ["Computer Science", "Informatics", "Informatik", "CS", "Software Engineering"],
    },
    {
        "name": "M.Sc. Game Engineering",
        "degree_level": "Master's",
        "department_keywords": ["Game Engineering", "Games Engineering", "Computer Graphics", "Game Development"],
    },
    {
        "name": "M.Sc. Media Informatics",
        "degree_level": "Master's",
        "department_keywords": ["Media Informatics", "Medieninformatik", "Human-Computer Interaction", "HCI"],
    },
    {
        "name": "M.Sc. Digital Media",
        "degree_level": "Master's",
        "department_keywords": ["Digital Media", "Digitale Medien", "Interactive Media", "Media Technology"],
    },
    {
        "name": "M.Sc. Data Engineering and Analytics",
        "degree_level": "Master's",
        "department_keywords": ["Data Science", "Data Engineering", "Machine Learning", "AI"],
    },
]


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_settings().resolved_db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    """Create schema, seed initial German university/program catalogs, and recover stale jobs."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        # Initialize stable monotonic lead_seq counter if absent
        conn.execute(
            "INSERT OR IGNORE INTO app_metadata (key, value) VALUES ('lead_seq', '0')"
        )

        # Seed default universities only if table is empty
        uni_count = conn.execute("SELECT COUNT(*) FROM universities").fetchone()[0]
        now = utc_now_iso()
        if uni_count == 0:
            for u in DEFAULT_UNIVERSITIES:
                conn.execute(
                    """
                    INSERT INTO universities (
                        id, name, country, aliases_json, official_domain,
                        ambassador_urls_json, subreddits_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        u["name"],
                        u["country"],
                        json.dumps(u["aliases"]),
                        u["official_domain"],
                        json.dumps(u["ambassador_urls"]),
                        json.dumps(u["subreddits"]),
                        now,
                        now,
                    ),
                )

        # Seed default programs only if table is empty
        prog_count = conn.execute("SELECT COUNT(*) FROM programs").fetchone()[0]
        if prog_count == 0:
            for p in DEFAULT_PROGRAMS:
                conn.execute(
                    """
                    INSERT INTO programs (id, name, degree_level, department_keywords_json, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        p["name"],
                        p["degree_level"],
                        json.dumps(p["department_keywords"]),
                        now,
                    ),
                )

        # Recover any jobs that were running when server last stopped
        conn.execute(
            """
            UPDATE research_jobs
            SET status = 'interrupted',
                current_message = 'Server restarted while research was running. Click Resume to continue from checkpoint.',
                updated_at = ?
            WHERE status = 'running'
            """,
            (now,),
        )
        conn.execute(
            """
            UPDATE search_tasks
            SET status = 'pending'
            WHERE status = 'running'
            """
        )


def next_lead_code(conn: sqlite3.Connection) -> str:
    """Atomically increment and return the next stable Lead ID (e.g., LD-0001)."""
    row = conn.execute("SELECT value FROM app_metadata WHERE key = 'lead_seq'").fetchone()
    current = int(row["value"]) if row else 0
    nxt = current + 1
    conn.execute(
        "INSERT OR REPLACE INTO app_metadata (key, value) VALUES ('lead_seq', ?)",
        (str(nxt),),
    )
    return f"LD-{nxt:04d}"
