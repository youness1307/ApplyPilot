"""Modular job-source adapters.

Adapters return normalized job dictionaries and never submit applications.
Failures are captured per source so one broken source does not stop discovery.
"""

from __future__ import annotations

import email
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from applypilot import config
from applypilot.database import make_internal_job_id, normalize_text, upsert_job

log = logging.getLogger(__name__)

BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
JOB_URL_RE = re.compile(r"https?://[^\s<>\"]+", re.IGNORECASE)


class SourceAdapter(Protocol):
    name: str

    def discover(self, settings: dict) -> list[dict]:
        ...


@dataclass
class SourceResult:
    source: str
    ok: bool
    new: int = 0
    existing: int = 0
    error: str | None = None


def validate_public_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http/https URLs are accepted")
    host = (parsed.hostname or "").lower()
    if not host or host in BLOCKED_HOSTS or host.endswith(".local"):
        raise ValueError("Private/local URLs are not allowed")
    return url


def extract_job_from_url(url: str, source: str = "manual") -> dict:
    """Fetch a public vacancy URL and extract a conservative job record."""
    url = validate_public_url(url)
    title = "Untitled role"
    company = urlparse(url).hostname or source
    location = None
    description = ""
    with httpx.Client(timeout=20, follow_redirects=True) as client:
        resp = client.get(url, headers={"User-Agent": "ApplyPilot private job assistant"})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        if soup.title and soup.title.string:
            title = soup.title.string.strip()[:180]
        h1 = soup.find("h1")
        if h1 and h1.get_text(strip=True):
            title = h1.get_text(" ", strip=True)[:180]
        for selector in ['[data-testid*="company"]', '[class*="company"]', '[itemprop="hiringOrganization"]']:
            el = soup.select_one(selector)
            if el and el.get_text(strip=True):
                company = el.get_text(" ", strip=True)[:140]
                break
        for selector in ['[data-testid*="location"]', '[class*="location"]', '[itemprop="jobLocation"]']:
            el = soup.select_one(selector)
            if el and el.get_text(strip=True):
                location = el.get_text(" ", strip=True)[:180]
                break
        main = soup.find("main") or soup.body
        if main:
            description = main.get_text("\n", strip=True)
    return {
        "source": source,
        "source_job_id": url,
        "canonical_application_url": url,
        "alternative_source_urls": [url],
        "company": company,
        "job_title": title,
        "location": location,
        "country": infer_country(location or ""),
        "remote_status": infer_remote_status(location or description),
        "complete_job_description": description[:20000],
        "source_reliability": "medium" if source == "manual" else "low",
    }


class ManualUrlAdapter:
    name = "manual"

    def __init__(self, urls: list[str]):
        self.urls = urls

    def discover(self, settings: dict) -> list[dict]:
        return [extract_job_from_url(url, "manual") for url in self.urls]


class EmailAlertAdapter:
    """Parse job-alert emails from a mounted folder of .eml/.txt files.

    This supports Gmail alerts exported by filters or backups without giving the
    app browser-login powers. IMAP support is intentionally opt-in via env.
    """

    name = "email_alerts"

    def discover(self, settings: dict) -> list[dict]:
        jobs: list[dict] = []
        folder = Path(settings.get("email_alerts_dir") or os.environ.get("EMAIL_ALERTS_DIR", "/data/private/email-alerts"))
        if folder.exists():
            for path in folder.glob("*"):
                if path.suffix.lower() not in {".eml", ".txt"}:
                    continue
                jobs.extend(self._parse_text(path.read_text(encoding="utf-8", errors="ignore"), path.name))
        return jobs

    def _parse_text(self, raw: str, source_job_id: str) -> list[dict]:
        if raw.lstrip().startswith(("From:", "Delivered-To:", "MIME-Version:")):
            try:
                msg = email.message_from_string(raw)
                parts = []
                for part in msg.walk():
                    if part.get_content_type() in {"text/plain", "text/html"}:
                        payload = part.get_payload(decode=True)
                        if payload:
                            parts.append(payload.decode(part.get_content_charset() or "utf-8", errors="ignore"))
                raw = "\n".join(parts) or raw
            except (LookupError, UnicodeDecodeError, ValueError) as exc:
                log.debug("Could not parse email alert %s: %s", source_job_id, exc)
        jobs = []
        for url in sorted(set(JOB_URL_RE.findall(raw))):
            if _looks_like_job_url(url):
                host = urlparse(url).hostname or "email alert"
                jobs.append(
                    {
                        "source": "email_alert",
                        "source_job_id": f"{source_job_id}:{url}",
                        "canonical_application_url": url,
                        "alternative_source_urls": [url],
                        "company": host.replace("www.", ""),
                        "job_title": "Job alert vacancy",
                        "location": None,
                        "source_reliability": "medium",
                    }
                )
        return jobs


class TargetCompanyAdapter:
    name = "target_companies"

    def discover(self, settings: dict) -> list[dict]:
        jobs: list[dict] = []
        for company in config.load_target_companies():
            for url in company.get("career_urls", []):
                try:
                    job = extract_job_from_url(url, "target_company")
                    job["company"] = company.get("name") or job.get("company")
                    job["official_url_preferred"] = True
                    job["source_reliability"] = "high"
                    jobs.append(job)
                except (httpx.HTTPError, ValueError) as exc:
                    log.warning("Target company source failed for %s: %s", url, exc)
        return jobs


class JobSpyAdapter:
    name = "jobspy"

    def discover(self, settings: dict) -> list[dict]:
        try:
            from jobspy import scrape_jobs
        except ImportError:
            log.info("python-jobspy is not installed; skipping public boards")
            return []

        jobs = []
        source_cfg = settings.get("sources", {}).get("jobspy", {})
        if not source_cfg.get("enabled", True):
            return jobs
        for search in settings.get("search_queries", []):
            df = scrape_jobs(
                site_name=source_cfg.get("sites", ["indeed", "linkedin", "google"]),
                search_term=search.get("query"),
                location=search.get("location"),
                results_wanted=source_cfg.get("results_per_site", 10),
                hours_old=source_cfg.get("hours_old", 168),
                description_format="markdown",
                verbose=0,
            )
            for _, row in df.iterrows():
                url = str(row.get("job_url") or "")
                if not url:
                    continue
                jobs.append(
                    {
                        "source": str(row.get("site") or "jobspy"),
                        "source_job_id": str(row.get("id") or url),
                        "canonical_application_url": str(row.get("job_url_direct") or url),
                        "alternative_source_urls": [url],
                        "company": _clean_nan(row.get("company")),
                        "job_title": _clean_nan(row.get("title")),
                        "location": _clean_nan(row.get("location")),
                        "country": infer_country(_clean_nan(row.get("location")) or ""),
                        "remote_status": "remote" if bool(row.get("is_remote")) else infer_remote_status(_clean_nan(row.get("location")) or ""),
                        "publication_date": _clean_nan(row.get("date_posted")),
                        "salary": _salary_from_row(row),
                        "complete_job_description": _clean_nan(row.get("description")),
                        "source_reliability": "medium",
                    }
                )
        return jobs


def run_discovery(adapters: list[SourceAdapter] | None = None, settings: dict | None = None) -> list[SourceResult]:
    settings = settings or config.load_settings()
    adapters = adapters or [EmailAlertAdapter(), TargetCompanyAdapter(), JobSpyAdapter()]
    results: list[SourceResult] = []
    for adapter in adapters:
        try:
            new = existing = 0
            for job in adapter.discover(settings):
                job.setdefault(
                    "internal_job_id",
                    make_internal_job_id(job.get("company"), job.get("job_title"), job.get("location"), job.get("source_job_id")),
                )
                _, inserted = upsert_job(job)
                if inserted:
                    new += 1
                else:
                    existing += 1
            results.append(SourceResult(adapter.name, True, new=new, existing=existing))
        except Exception as exc:
            log.exception("Source %s failed", adapter.name)
            results.append(SourceResult(adapter.name, False, error=str(exc)))
    return results


def infer_remote_status(text: str) -> str:
    lower = text.lower()
    if "hybrid" in lower:
        return "hybrid"
    if "remote" in lower or "work from home" in lower:
        return "remote"
    return "onsite"


def infer_country(location: str) -> str | None:
    lower = location.lower()
    mapping = {
        "dubai": "United Arab Emirates",
        "abu dhabi": "United Arab Emirates",
        "uae": "United Arab Emirates",
        "france": "France",
        "paris": "France",
        "switzerland": "Switzerland",
        "zurich": "Switzerland",
        "geneva": "Switzerland",
    }
    for needle, country in mapping.items():
        if needle in lower:
            return country
    if "remote" in lower:
        return "Remote"
    return None


def _looks_like_job_url(url: str) -> bool:
    lower = url.lower()
    return any(token in lower for token in ("job", "career", "greenhouse", "lever", "ashby", "workday", "smartrecruiters"))


def _clean_nan(value) -> str | None:
    if value is None:
        return None
    text = str(value)
    return None if text.lower() == "nan" else text


def _salary_from_row(row) -> str | None:
    min_amt = _clean_nan(row.get("min_amount"))
    max_amt = _clean_nan(row.get("max_amount"))
    currency = _clean_nan(row.get("currency")) or ""
    interval = _clean_nan(row.get("interval")) or ""
    if not min_amt and not max_amt:
        return None
    salary = f"{currency}{min_amt or ''}"
    if max_amt:
        salary += f"-{currency}{max_amt}"
    if interval:
        salary += f"/{interval}"
    return salary


def likely_duplicate(a: dict, b: dict) -> bool:
    same_company = normalize_text(a.get("company")) == normalize_text(b.get("company"))
    same_title = normalize_text(a.get("job_title")) == normalize_text(b.get("job_title"))
    same_location = normalize_text(a.get("location")) == normalize_text(b.get("location"))
    same_external = a.get("source_job_id") and a.get("source_job_id") == b.get("source_job_id")
    url_overlap = bool(set(a.get("alternative_source_urls", [])) & set(b.get("alternative_source_urls", [])))
    return bool((same_company and same_title and same_location) or same_external or url_overlap)
