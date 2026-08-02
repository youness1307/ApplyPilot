"""Transparent 0-100 multi-track job scoring."""

from __future__ import annotations

from dataclasses import dataclass

from applypilot.filters import apply_hard_filters

COMPONENT_WEIGHTS = {
    "core_responsibility_match": 25,
    "relevant_achievement_evidence_match": 20,
    "technical_platform_match": 15,
    "domain_industry_relevance": 10,
    "seniority_scope": 10,
    "customer_stakeholder_fit": 10,
    "location_eligibility": 5,
    "strategic_career_value": 5,
}


@dataclass(frozen=True)
class CareerTrack:
    name: str
    title_keywords: tuple[str, ...]
    responsibility_keywords: tuple[str, ...]
    technical_keywords: tuple[str, ...]
    domain_keywords: tuple[str, ...]


DEFAULT_TRACKS = (
    CareerTrack(
        "Product Manager",
        ("product manager", "technical product", "ai product", "product owner"),
        ("roadmap", "discovery", "requirements", "strategy", "stakeholder", "go-to-market"),
        ("api", "data", "ai", "analytics", "platform", "martech"),
        ("advertising", "ai", "data", "saas", "marketplace"),
    ),
    CareerTrack(
        "Product Operations",
        ("product operations", "product ops", "operations manager", "ops lead"),
        ("process", "launch", "metrics", "enablement", "workflow", "operating model"),
        ("automation", "dashboard", "sql", "crm", "analytics", "notion"),
        ("saas", "operations", "customer", "growth"),
    ),
    CareerTrack(
        "Solutions Engineer",
        ("solutions engineer", "solutions consultant", "implementation", "deployment strategist", "customer engineer"),
        ("implementation", "pre-sales", "discovery", "demo", "integration", "technical consultant"),
        ("api", "sql", "cloud", "data", "ai", "martech", "ads"),
        ("advertising", "martech", "data", "ai", "enterprise"),
    ),
)


def score_job(job: dict, settings: dict, facts: list[dict] | None = None) -> dict:
    facts = facts or []
    blockers = apply_hard_filters(job, settings)
    track_scores = [(track, _score_track(job, track, facts, settings)) for track in DEFAULT_TRACKS]
    track, component_scores = max(track_scores, key=lambda item: sum(item[1].values()))
    raw_score = sum(component_scores.values())
    if blockers:
        raw_score = min(raw_score, 49)
    matching = _matching_facts(job, facts, track)[:5]
    gaps = _gaps(job, track, matching)
    return {
        "overall_score": int(max(0, min(100, raw_score))),
        "selected_career_track": track.name,
        "component_scores": component_scores,
        "strongest_matching_facts": matching,
        "major_gaps": gaps,
        "hard_blockers": blockers,
        "confidence_level": "high" if facts else "medium",
        "recommendation": recommendation(raw_score, blockers),
        "score_explanation": _explain(track.name, component_scores, blockers, gaps),
    }


def _score_track(job: dict, track: CareerTrack, facts: list[dict], settings: dict) -> dict:
    title = (job.get("job_title") or "").lower()
    desc = (job.get("complete_job_description") or "").lower()
    location = (job.get("location") or "").lower()
    text = f"{title}\n{desc}"
    fact_text = "\n".join(" ".join(map(str, fact.get("keywords", []) + fact.get("technologies", []) + fact.get("domains", []))).lower() for fact in facts)
    return {
        "core_responsibility_match": _weighted_match(text, track.title_keywords + track.responsibility_keywords, 25),
        "relevant_achievement_evidence_match": _evidence_score(text, fact_text, track, 20),
        "technical_platform_match": _weighted_match(text + "\n" + fact_text, track.technical_keywords, 15),
        "domain_industry_relevance": _weighted_match(text + "\n" + fact_text, track.domain_keywords, 10),
        "seniority_scope": _seniority_score(title, desc),
        "customer_stakeholder_fit": _weighted_match(text, ("customer", "stakeholder", "executive", "sales", "partner", "client"), 10),
        "location_eligibility": _location_score(job, settings, location),
        "strategic_career_value": _weighted_match(text, ("ai", "platform", "senior", "lead", "strategy", "enterprise"), 5),
    }


def _weighted_match(text: str, keywords: tuple[str, ...], weight: int) -> int:
    if not keywords:
        return 0
    hits = sum(1 for keyword in keywords if keyword.lower() in text)
    return round(min(1.0, hits / max(2, len(keywords) * 0.45)) * weight)


def _evidence_score(text: str, fact_text: str, track: CareerTrack, weight: int) -> int:
    if not fact_text:
        return round(_weighted_match(text, track.responsibility_keywords, weight) * 0.55)
    hits = sum(1 for word in set(text.split()) if len(word) > 4 and word in fact_text)
    return round(min(1.0, hits / 16) * weight)


def _seniority_score(title: str, desc: str) -> int:
    senior_hits = sum(token in f"{title} {desc}" for token in ("senior", "lead", "principal", "manager", "strategy", "enterprise"))
    if "intern" in title or "junior" in title:
        return 0
    return min(10, 4 + senior_hits * 2)


def _location_score(job: dict, settings: dict, location: str) -> int:
    allowed = settings.get("hard_filters", {}).get("allowed_countries", [])
    country = job.get("country")
    if job.get("remote_status") == "remote":
        return 5
    if country and country in allowed:
        return 5
    if any(place.lower() in location for place in ("dubai", "abu dhabi", "paris", "zurich", "geneva")):
        return 5
    return 2


def _matching_facts(job: dict, facts: list[dict], track: CareerTrack) -> list[dict]:
    text = f"{job.get('job_title', '')}\n{job.get('complete_job_description', '')}".lower()
    matches = []
    for fact in facts:
        if fact.get("evidence_status") not in {"confirmed", "supported_rephrase"}:
            continue
        keywords = [str(k).lower() for k in fact.get("keywords", []) + fact.get("technologies", []) + fact.get("domains", [])]
        overlap = [k for k in keywords if k and k in text]
        if overlap or track.name in fact.get("career_tracks", []):
            matches.append({"fact_id": fact.get("id"), "fact": fact.get("fact") or fact.get("achievement"), "matched_terms": overlap[:5]})
    return matches


def _gaps(job: dict, track: CareerTrack, matching: list[dict]) -> list[str]:
    desc = (job.get("complete_job_description") or "").lower()
    gaps = []
    for keyword in track.technical_keywords + track.domain_keywords:
        if keyword in desc and not any(keyword in item.get("matched_terms", []) for item in matching):
            gaps.append(f"Limited verified evidence for {keyword}")
    return gaps[:5]


def recommendation(score: int, blockers: list[str] | None = None) -> str:
    if blockers:
        return "Skip by default"
    if score >= 85:
        return "Apply immediately"
    if score >= 75:
        return "Strong application"
    if score >= 65:
        return "Selective application"
    return "Skip by default"


def _explain(track: str, component_scores: dict, blockers: list[str], gaps: list[str]) -> str:
    strongest = sorted(component_scores.items(), key=lambda item: item[1], reverse=True)[:3]
    parts = [f"Best track: {track}. Strongest components: " + ", ".join(f"{k}={v}" for k, v in strongest)]
    if gaps:
        parts.append("Main gaps: " + "; ".join(gaps[:2]))
    if blockers:
        parts.append("Hard blockers: " + "; ".join(blockers))
    return " ".join(parts)
