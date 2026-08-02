"""Private job-agent workflow orchestration."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from applypilot import config
from applypilot.career_facts import load_document_facts
from applypilot.database import get_connection, list_jobs, update_job_score
from applypilot.scoring_engine import score_job
from applypilot.sources import run_discovery


def run_daily_workflow(limit: int | None = None) -> dict:
    """Discover, filter, score, store, and generate digest."""
    config.load_env()
    config.ensure_dirs()
    from applypilot.database import init_db

    init_db()
    settings = config.load_settings()
    discovery_results = run_discovery(settings=settings)
    facts = load_document_facts()
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM jobs WHERE fit_score IS NULL ORDER BY first_seen_date DESC LIMIT ?",
        (limit or settings.get("daily_limit", 40),),
    ).fetchall()
    scored = 0
    for row in rows:
        job = dict(row)
        result = score_job(job, settings, facts)
        update_job_score(job["internal_job_id"], result, conn=conn)
        scored += 1
    digest_path = generate_digest()
    return {"sources": [r.__dict__ for r in discovery_results], "scored": scored, "digest": str(digest_path)}


def generate_digest() -> str:
    settings = config.load_settings()
    threshold = int(settings.get("digest_threshold", 65))
    jobs = list_jobs(min_score=threshold, limit=int(settings.get("daily_digest_limit", 12)))
    date = datetime.now(UTC).date().isoformat()
    lines = [f"# Daily Job Digest - {date}", ""]
    for job in jobs:
        blockers = json.loads(job.get("hard_blockers") or "[]")
        gaps = json.loads(job.get("gaps") or "[]")
        evidence = json.loads(job.get("matching_evidence") or "[]")
        lines.append(f"## {job.get('company') or 'Unknown'} - {job.get('job_title') or 'Untitled'}")
        lines.append(f"- Location: {job.get('location') or 'Unknown'}")
        lines.append(f"- Publication date: {job.get('publication_date') or 'Unknown'}")
        lines.append(f"- Fit score: {job.get('fit_score')} ({job.get('selected_career_track')})")
        lines.append(f"- Recommendation: {job.get('recommendation')}")
        lines.append("- Strongest reasons: " + "; ".join((item.get("fact") or item.get("fact_id") or "") for item in evidence[:3]))
        lines.append(f"- Principal gap: {(gaps or blockers or ['None'])[0]}")
        lines.append(f"- Source: {job.get('source')}")
        lines.append(f"- Official URL: {job.get('canonical_application_url') or ''}")
        lines.append("")
    body = "\n".join(lines)
    path = config.GENERATED_DIR / date / "daily-digest.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO digests (digest_date, generated_at, html_path, text_body) VALUES (?, ?, ?, ?)",
        (date, datetime.now(UTC).isoformat(), str(path), body),
    )
    conn.commit()
    return str(path)
