"""Verified career-evidence loading and validation."""

from __future__ import annotations

from dataclasses import dataclass

from applypilot import config

ALLOWED_EVIDENCE_STATUSES = {"confirmed", "supported_rephrase", "unverified", "prohibited"}
DOCUMENT_ALLOWED_STATUSES = {"confirmed", "supported_rephrase"}
REQUIRED_FACT_FIELDS = {
    "id",
    "employer",
    "approved_job_title",
    "dates",
    "location",
    "fact",
    "evidence_status",
    "allowed_rephrasing_level",
}


@dataclass
class FactValidationResult:
    passed: bool
    errors: list[str]
    warnings: list[str]


def load_document_facts() -> list[dict]:
    facts = config.load_career_facts().get("facts", [])
    return [fact for fact in facts if fact.get("evidence_status") in DOCUMENT_ALLOWED_STATUSES]


def validate_career_facts(facts: list[dict]) -> FactValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids = set()
    for index, fact in enumerate(facts):
        missing = REQUIRED_FACT_FIELDS - set(fact)
        if missing:
            errors.append(f"fact[{index}] missing fields: {', '.join(sorted(missing))}")
        fact_id = fact.get("id")
        if fact_id in seen_ids:
            errors.append(f"Duplicate fact id: {fact_id}")
        seen_ids.add(fact_id)
        status = fact.get("evidence_status")
        if status not in ALLOWED_EVIDENCE_STATUSES:
            errors.append(f"{fact_id}: invalid evidence_status {status}")
        if status in {"unverified", "prohibited"}:
            warnings.append(f"{fact_id}: will never be used in generated documents")
    return FactValidationResult(not errors, errors, warnings)


def fact_by_id(facts: list[dict]) -> dict[str, dict]:
    return {fact["id"]: fact for fact in facts}


def select_relevant_facts(job: dict, facts: list[dict], track: str, limit: int = 10) -> list[dict]:
    text = f"{job.get('job_title', '')}\n{job.get('complete_job_description', '')}".lower()
    scored: list[tuple[int, dict]] = []
    for fact in facts:
        if fact.get("evidence_status") not in DOCUMENT_ALLOWED_STATUSES:
            continue
        keywords = [str(k).lower() for k in fact.get("keywords", []) + fact.get("technologies", []) + fact.get("domains", [])]
        score = sum(2 for keyword in keywords if keyword and keyword in text)
        if track in fact.get("career_tracks", []):
            score += 5
        if score:
            scored.append((score, fact))
    return [fact for _, fact in sorted(scored, key=lambda item: item[0], reverse=True)[:limit]]


def validate_generated_bullets(bullets: list[dict], facts: list[dict]) -> dict:
    facts_by_id = fact_by_id(facts)
    errors: list[str] = []
    for bullet in bullets:
        ids = bullet.get("fact_ids") or []
        if not ids:
            errors.append(f"Bullet has no supporting fact IDs: {bullet.get('text')}")
            continue
        for fact_id in ids:
            fact = facts_by_id.get(fact_id)
            if not fact:
                errors.append(f"Unknown supporting fact ID: {fact_id}")
            elif fact.get("evidence_status") not in DOCUMENT_ALLOWED_STATUSES:
                errors.append(f"Unsupported fact used in bullet: {fact_id}")
    return {"passed": not errors, "errors": errors}
