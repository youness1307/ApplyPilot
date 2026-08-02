"""Fact-constrained HTML CV generation."""

from __future__ import annotations

import html
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from applypilot import config
from applypilot.career_facts import load_document_facts, select_relevant_facts, validate_generated_bullets
from applypilot.database import get_job, set_cv_ready, set_status

TRACK_TO_MASTER = {
    "Product Manager": "product-manager.html",
    "Product Operations": "product-operations.html",
    "Solutions Engineer": "solutions-engineer.html",
}

BANNED_WORDING = ("passionate", "synergy", "cutting-edge", "proven track record", "easy apply")


def prepare_cv(internal_job_id: str, override_threshold: bool = False) -> Path:
    job = get_job(internal_job_id)
    if not job:
        raise ValueError(f"Unknown job id: {internal_job_id}")
    threshold = int(config.load_settings().get("score_threshold", 75))
    if not override_threshold and (job.get("fit_score") or 0) < threshold:
        raise ValueError(f"Job score below CV threshold ({threshold}); pass override to force generation")
    set_status(internal_job_id, "cv_generating")
    facts = load_document_facts()
    relevant = select_relevant_facts(job, facts, job.get("selected_career_track") or "Product Manager")
    bullets = _bullets_from_facts(relevant)
    validation = validate_cv(job, bullets, relevant)
    out_dir = _output_dir(job)
    out_dir.mkdir(parents=True, exist_ok=True)

    fit_analysis = {
        "job_id": internal_job_id,
        "fit_score": job.get("fit_score"),
        "selected_career_track": job.get("selected_career_track"),
        "score_explanation": job.get("score_explanation"),
        "hard_blockers": json.loads(job.get("hard_blockers") or "[]"),
        "gaps": json.loads(job.get("gaps") or "[]"),
    }
    (out_dir / "job_description.txt").write_text(job.get("complete_job_description") or "", encoding="utf-8")
    (out_dir / "fit_analysis.json").write_text(json.dumps(fit_analysis, indent=2), encoding="utf-8")
    (out_dir / "keyword_mapping.json").write_text(json.dumps(_keyword_mapping(job, relevant), indent=2), encoding="utf-8")
    (out_dir / "fact_validation.json").write_text(json.dumps(validation, indent=2), encoding="utf-8")
    (out_dir / "changes.md").write_text(_changes(job, relevant, validation), encoding="utf-8")
    (out_dir / "application_message.txt").write_text(_application_message(job), encoding="utf-8")
    (out_dir / "application_answers.md").write_text(_application_answers(job), encoding="utf-8")
    (out_dir / "metadata.json").write_text(
        json.dumps({"generated_at": datetime.now(UTC).isoformat(), "master_cv": _master_cv_name(job), "job_id": internal_job_id}, indent=2),
        encoding="utf-8",
    )

    if not validation["passed"]:
        set_status(internal_job_id, "validation_failed", "; ".join(validation["errors"][:3]))
        raise ValueError("CV validation failed: " + "; ".join(validation["errors"]))
    html_doc = _render_html(job, bullets, relevant)
    (out_dir / "cv.html").write_text(html_doc, encoding="utf-8")
    set_cv_ready(internal_job_id, str(out_dir / "cv.html"))
    return out_dir


def validate_cv(job: dict, bullets: list[dict], facts: list[dict]) -> dict:
    result = validate_generated_bullets(bullets, facts)
    errors = list(result["errors"])
    body = "\n".join(bullet["text"] for bullet in bullets)
    lower = body.lower()
    for wording in BANNED_WORDING:
        if wording in lower:
            errors.append(f"Banned wording present: {wording}")
    for fact in facts:
        for field in ("employer", "approved_job_title", "dates", "location"):
            value = str(fact.get(field) or "")
            if value and field in {"employer", "approved_job_title", "dates"} and value not in body:
                continue
    if "<script" in body.lower():
        errors.append("HTML/script-like content is not allowed in generated bullets")
    return {"passed": not errors, "errors": errors, "bullet_count": len(bullets)}


def _bullets_from_facts(facts: list[dict]) -> list[dict]:
    bullets = []
    for fact in facts[:8]:
        metric = f" ({fact['metric']})" if fact.get("metric") else ""
        bullets.append({"text": f"{fact['fact']}{metric}", "fact_ids": [fact["id"]]})
    return bullets


def _render_html(job: dict, bullets: list[dict], facts: list[dict]) -> str:
    contact = config.load_contact()
    name = html.escape(contact.get("full_name", "Youness Gharbaoui"))
    title = html.escape(job.get("selected_career_track") or "Product Leader")
    contact_line = " | ".join(html.escape(str(contact.get(k, ""))) for k in ("email", "phone", "location", "linkedin_url") if contact.get(k))
    bullet_html = "\n".join(
        f"<li data-fact-ids=\"{html.escape(','.join(b['fact_ids']))}\">{html.escape(b['text'])}</li>" for b in bullets
    )
    evidence_html = "\n".join(
        f"<li>{html.escape(f['id'])}: {html.escape(f['employer'])}, {html.escape(f['approved_job_title'])}, {html.escape(f['dates'])}</li>"
        for f in facts
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{name} - {html.escape(job.get('job_title') or 'Tailored CV')}</title>
  <style>
    @page {{ size: A4; margin: 14mm; }}
    body {{ font-family: Arial, sans-serif; color: #111827; line-height: 1.35; max-width: 760px; margin: 0 auto; }}
    h1 {{ font-size: 26px; margin: 0; }}
    h2 {{ font-size: 14px; margin-top: 18px; border-bottom: 1px solid #9ca3af; text-transform: uppercase; }}
    .role {{ font-weight: 700; color: #1f2937; }}
    .contact {{ font-size: 12px; color: #4b5563; }}
    li {{ margin: 6px 0; }}
    .evidence {{ font-size: 10px; color: #6b7280; }}
  </style>
</head>
<body>
  <h1>{name}</h1>
  <div class="role">{title}</div>
  <div class="contact">{contact_line}</div>
  <h2>Target Role</h2>
  <p>{html.escape(job.get('company') or '')} - {html.escape(job.get('job_title') or '')}</p>
  <h2>Relevant Evidence</h2>
  <ul>{bullet_html}</ul>
  <h2>Evidence Trace</h2>
  <ul class="evidence">{evidence_html}</ul>
</body>
</html>
"""


def _output_dir(job: dict) -> Path:
    date = datetime.now(UTC).strftime("%Y-%m-%d")
    slug = re.sub(r"[^a-z0-9]+", "-", f"{job.get('company', 'company')}-{job.get('job_title', 'role')}".lower()).strip("-")[:80]
    return config.GENERATED_DIR / date / slug


def _master_cv_name(job: dict) -> str:
    return TRACK_TO_MASTER.get(job.get("selected_career_track"), "hybrid.html")


def _keyword_mapping(job: dict, facts: list[dict]) -> dict:
    desc = (job.get("complete_job_description") or "").lower()
    mapping = {}
    for fact in facts:
        terms = [k for k in fact.get("keywords", []) + fact.get("technologies", []) if str(k).lower() in desc]
        mapping[fact["id"]] = terms
    return mapping


def _changes(job: dict, facts: list[dict], validation: dict) -> str:
    ids = ", ".join(fact["id"] for fact in facts)
    return f"# CV Change Report\n\nSelected track: {job.get('selected_career_track')}\n\nFacts used: {ids}\n\nValidation passed: {validation['passed']}\n"


def _application_message(job: dict) -> str:
    return (
        f"Hello, I am interested in the {job.get('job_title')} role at {job.get('company')}. "
        "I have prepared a tailored CV for manual review and application submission."
    )


def _application_answers(job: dict) -> str:
    return "# Draft Application Answers\n\nNo autonomous screening-question submission is performed. Review and edit manually.\n"
