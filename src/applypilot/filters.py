"""Configurable hard filters for job records."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta


def apply_hard_filters(job: dict, settings: dict) -> list[str]:
    blockers: list[str] = []
    hard = settings.get("hard_filters", {})
    allowed_countries = set(hard.get("allowed_countries", []))
    if allowed_countries and job.get("country") and job["country"] not in allowed_countries and job["country"] != "Remote":
        blockers.append(f"Country not allowed: {job['country']}")

    if not hard.get("allow_onsite_outside_targets", False):
        remote_status = (job.get("remote_status") or "").lower()
        if remote_status == "onsite" and job.get("country") not in allowed_countries:
            blockers.append("Onsite role outside configured target countries")

    title = (job.get("job_title") or "").lower()
    for excluded in hard.get("excluded_titles", []):
        if excluded.lower() in title:
            blockers.append(f"Excluded title: {excluded}")
    target_titles = hard.get("target_titles", [])
    if target_titles and not any(t.lower() in title for t in target_titles):
        blockers.append("Title does not match configured target titles")

    desc = (job.get("complete_job_description") or "").lower()
    for function in hard.get("excluded_functions", []):
        if function.lower() in desc:
            blockers.append(f"Excluded function: {function}")
    for industry in hard.get("excluded_industries", []):
        if industry.lower() in desc:
            blockers.append(f"Excluded industry: {industry}")

    for language in hard.get("mandatory_languages", []):
        if language.lower() in desc and f"{language.lower()} required" in desc:
            blockers.append(f"Mandatory language requirement: {language}")

    max_age_days = int(hard.get("max_age_days", settings.get("max_age_days", 21)))
    publication = job.get("publication_date")
    if publication:
        try:
            published_at = datetime.fromisoformat(str(publication))
            if published_at < datetime.now(UTC) - timedelta(days=max_age_days):
                blockers.append(f"Vacancy older than {max_age_days} days")
        except ValueError:
            pass
    return blockers
