"""SQLite persistence for canonical jobs, digests, and generated CV packages."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from applypilot import config

_local = threading.local()

JOB_STATUSES = {
    "discovered",
    "saved",
    "prepare_cv",
    "cv_requested",
    "cv_generating",
    "validation_failed",
    "cv_ready",
    "reviewed",
    "applied",
    "recruiter_screen",
    "interview",
    "rejected",
    "withdrawn",
    "offer",
    "skipped",
}


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = str(db_path or config.DB_PATH)
    if not hasattr(_local, "connections"):
        _local.connections = {}
    conn = _local.connections.get(path)
    if conn is not None:
        try:
            conn.execute("SELECT 1")
            return conn
        except sqlite3.ProgrammingError:
            pass
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    _local.connections[path] = conn
    return conn


def close_connection(db_path: Path | str | None = None) -> None:
    path = str(db_path or config.DB_PATH)
    if hasattr(_local, "connections"):
        conn = _local.connections.pop(path, None)
        if conn:
            conn.close()


def init_db(db_path: Path | str | None = None) -> sqlite3.Connection:
    conn = get_connection(db_path)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            internal_job_id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            source_job_id TEXT,
            canonical_application_url TEXT,
            alternative_source_urls TEXT NOT NULL DEFAULT '[]',
            company TEXT,
            normalized_company_name TEXT,
            job_title TEXT,
            normalized_job_title TEXT,
            location TEXT,
            country TEXT,
            remote_status TEXT,
            publication_date TEXT,
            first_seen_date TEXT NOT NULL,
            last_seen_date TEXT NOT NULL,
            employment_type TEXT,
            salary TEXT,
            complete_job_description TEXT,
            description_hash TEXT,
            source_reliability TEXT,
            selected_career_track TEXT,
            fit_score INTEGER,
            component_scores TEXT NOT NULL DEFAULT '{}',
            score_explanation TEXT,
            matching_evidence TEXT NOT NULL DEFAULT '[]',
            gaps TEXT NOT NULL DEFAULT '[]',
            hard_blockers TEXT NOT NULL DEFAULT '[]',
            recommendation TEXT,
            status TEXT NOT NULL DEFAULT 'discovered',
            generated_cv_path TEXT,
            date_applied TEXT,
            notes TEXT,
            official_url_preferred INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
        CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs(fit_score);
        CREATE INDEX IF NOT EXISTS idx_jobs_company_title ON jobs(normalized_company_name, normalized_job_title);

        CREATE TABLE IF NOT EXISTS digests (
            digest_date TEXT PRIMARY KEY,
            generated_at TEXT NOT NULL,
            html_path TEXT,
            text_body TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ai_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            provider TEXT,
            model TEXT,
            purpose TEXT,
            request_tokens INTEGER DEFAULT 0,
            response_tokens INTEGER DEFAULT 0,
            cache_hit INTEGER DEFAULT 0
        );
        """
    )
    conn.commit()
    return conn


def normalize_text(value: str | None) -> str:
    return " ".join((value or "").lower().replace("&", "and").split())


def description_hash(text: str | None) -> str:
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


def make_internal_job_id(company: str | None, title: str | None, location: str | None, source_job_id: str | None = None) -> str:
    stable = "|".join([normalize_text(company), normalize_text(title), normalize_text(location), source_job_id or ""])
    return hashlib.sha1(stable.encode("utf-8")).hexdigest()[:16]


def json_dump(value: Any) -> str:
    return json.dumps(value if value is not None else [], sort_keys=True)


def json_load(value: str | None, default: Any):
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def upsert_job(job: dict, conn: sqlite3.Connection | None = None) -> tuple[str, bool]:
    """Insert or merge a canonical job.

    URL equality is not the only key: the caller may pass a stable internal ID
    based on normalized company/title/location/external ID.
    """
    conn = conn or get_connection()
    now = utc_now()
    urls = job.get("alternative_source_urls") or []
    canonical_url = job.get("canonical_application_url") or job.get("url")
    if canonical_url and canonical_url not in urls:
        urls.append(canonical_url)
    desc = job.get("complete_job_description") or job.get("description")
    internal_id = job.get("internal_job_id") or make_internal_job_id(
        job.get("company") or job.get("source"),
        job.get("job_title") or job.get("title"),
        job.get("location"),
        job.get("source_job_id"),
    )
    existing = conn.execute("SELECT * FROM jobs WHERE internal_job_id = ?", (internal_id,)).fetchone()
    if existing:
        merged_urls = sorted(set(json_load(existing["alternative_source_urls"], []) + urls))
        preferred_url = _prefer_url(existing["canonical_application_url"], canonical_url, job.get("official_url_preferred", False))
        conn.execute(
            """
            UPDATE jobs
               SET canonical_application_url = ?,
                   alternative_source_urls = ?,
                   last_seen_date = ?,
                   complete_job_description = COALESCE(?, complete_job_description),
                   description_hash = COALESCE(?, description_hash),
                   source_reliability = COALESCE(?, source_reliability),
                   updated_at = ?
             WHERE internal_job_id = ?
            """,
            (
                preferred_url,
                json_dump(merged_urls),
                now,
                desc,
                description_hash(desc) if desc else None,
                job.get("source_reliability"),
                now,
                internal_id,
            ),
        )
        conn.commit()
        return internal_id, False

    conn.execute(
        """
        INSERT INTO jobs (
            internal_job_id, source, source_job_id, canonical_application_url,
            alternative_source_urls, company, normalized_company_name, job_title,
            normalized_job_title, location, country, remote_status, publication_date,
            first_seen_date, last_seen_date, employment_type, salary,
            complete_job_description, description_hash, source_reliability,
            status, official_url_preferred, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            internal_id,
            job.get("source", "manual"),
            job.get("source_job_id"),
            canonical_url,
            json_dump(sorted(set(urls))),
            job.get("company"),
            normalize_text(job.get("company")),
            job.get("job_title") or job.get("title"),
            normalize_text(job.get("job_title") or job.get("title")),
            job.get("location"),
            job.get("country"),
            job.get("remote_status"),
            job.get("publication_date"),
            job.get("first_seen_date") or now,
            now,
            job.get("employment_type"),
            job.get("salary"),
            desc,
            description_hash(desc),
            job.get("source_reliability", "medium"),
            job.get("status", "discovered"),
            1 if job.get("official_url_preferred") else 0,
            now,
            now,
        ),
    )
    conn.commit()
    return internal_id, True


def _prefer_url(existing: str | None, incoming: str | None, incoming_official: bool) -> str | None:
    if incoming_official and incoming:
        return incoming
    if existing:
        return existing
    return incoming


def update_job_score(internal_job_id: str, result: dict, conn: sqlite3.Connection | None = None) -> None:
    conn = conn or get_connection()
    conn.execute(
        """
        UPDATE jobs
           SET selected_career_track = ?,
               fit_score = ?,
               component_scores = ?,
               score_explanation = ?,
               matching_evidence = ?,
               gaps = ?,
               hard_blockers = ?,
               recommendation = ?,
               updated_at = ?
         WHERE internal_job_id = ?
        """,
        (
            result.get("selected_career_track"),
            result.get("overall_score"),
            json_dump(result.get("component_scores", {})),
            result.get("score_explanation"),
            json_dump(result.get("strongest_matching_facts", [])),
            json_dump(result.get("major_gaps", [])),
            json_dump(result.get("hard_blockers", [])),
            result.get("recommendation"),
            utc_now(),
            internal_job_id,
        ),
    )
    conn.commit()


def set_status(internal_job_id: str, status: str, notes: str | None = None, conn: sqlite3.Connection | None = None) -> None:
    if status not in JOB_STATUSES:
        raise ValueError(f"Unknown job status: {status}")
    conn = conn or get_connection()
    date_applied = utc_now() if status == "applied" else None
    conn.execute(
        "UPDATE jobs SET status = ?, notes = COALESCE(?, notes), date_applied = COALESCE(?, date_applied), updated_at = ? WHERE internal_job_id = ?",
        (status, notes, date_applied, utc_now(), internal_job_id),
    )
    conn.commit()


def set_cv_ready(internal_job_id: str, cv_path: str, conn: sqlite3.Connection | None = None) -> None:
    conn = conn or get_connection()
    conn.execute(
        "UPDATE jobs SET status = 'cv_ready', generated_cv_path = ?, updated_at = ? WHERE internal_job_id = ?",
        (cv_path, utc_now(), internal_job_id),
    )
    conn.commit()


def get_job(internal_job_id: str, conn: sqlite3.Connection | None = None) -> dict | None:
    conn = conn or get_connection()
    row = conn.execute("SELECT * FROM jobs WHERE internal_job_id = ?", (internal_job_id,)).fetchone()
    return dict(row) if row else None


def list_jobs(status: str | None = None, min_score: int | None = None, limit: int = 100) -> list[dict]:
    conn = get_connection()
    where = []
    params: list[Any] = []
    if status:
        where.append("status = ?")
        params.append(status)
    if min_score is not None:
        where.append("fit_score >= ?")
        params.append(min_score)
    sql = "SELECT * FROM jobs"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY fit_score DESC NULLS LAST, first_seen_date DESC LIMIT ?"
    params.append(limit)
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def get_stats(conn: sqlite3.Connection | None = None) -> dict:
    conn = conn or get_connection()
    rows = conn.execute("SELECT status, COUNT(*) FROM jobs GROUP BY status").fetchall()
    by_status = {row[0]: row[1] for row in rows}
    total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    scored = conn.execute("SELECT COUNT(*) FROM jobs WHERE fit_score IS NOT NULL").fetchone()[0]
    ready = by_status.get("cv_ready", 0)
    return {"total": total, "scored": scored, "by_status": by_status, "cv_ready": ready}
