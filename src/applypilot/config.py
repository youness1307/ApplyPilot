"""Configuration for the private ApplyPilot job-search assistant."""

import os
from pathlib import Path

import yaml

APP_DIR = Path(os.environ.get("APPLYPILOT_DIR", "/data"))
CONFIG_DIR = APP_DIR / "config"
PRIVATE_DIR = APP_DIR / "private"
MASTER_CV_DIR = APP_DIR / "master-cvs"
GENERATED_DIR = APP_DIR / "generated"
DATABASE_DIR = APP_DIR / "database"
LOG_DIR = APP_DIR / "logs"
BACKUP_DIR = APP_DIR / "backups"

DB_PATH = Path(os.environ.get("APPLYPILOT_DB_PATH", DATABASE_DIR / "job_agent.sqlite3"))
ENV_PATH = Path(os.environ.get("APPLYPILOT_ENV", CONFIG_DIR / ".env"))
SETTINGS_PATH = Path(os.environ.get("APPLYPILOT_SETTINGS", CONFIG_DIR / "settings.yaml"))
TARGET_COMPANIES_PATH = Path(os.environ.get("APPLYPILOT_TARGET_COMPANIES", CONFIG_DIR / "target_companies.yaml"))
CAREER_FACTS_PATH = Path(os.environ.get("APPLYPILOT_CAREER_FACTS", PRIVATE_DIR / "career_facts.yaml"))
CONTACT_PATH = Path(os.environ.get("APPLYPILOT_CONTACT", PRIVATE_DIR / "contact.yaml"))

PACKAGE_DIR = Path(__file__).parent
PACKAGE_CONFIG_DIR = PACKAGE_DIR / "config"


def ensure_dirs():
    """Create all required directories."""
    for d in [APP_DIR, CONFIG_DIR, PRIVATE_DIR, MASTER_CV_DIR, GENERATED_DIR, DATABASE_DIR, LOG_DIR, BACKUP_DIR]:
        d.mkdir(parents=True, exist_ok=True)


def load_env():
    """Load environment variables from the mounted config .env and cwd fallback."""
    from dotenv import load_dotenv

    if ENV_PATH.exists():
        load_dotenv(ENV_PATH)
    load_dotenv()


def _read_yaml(path: Path, default: dict | list | None = None):
    if not path.exists():
        return {} if default is None else default
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_settings() -> dict:
    """Load user settings, falling back to the committed example."""
    settings = _read_yaml(PACKAGE_CONFIG_DIR / "settings.example.yaml")
    settings.update(_read_yaml(SETTINGS_PATH))
    return settings


def load_target_companies() -> list[dict]:
    """Load configurable target company career pages and ATS URLs."""
    data = _read_yaml(TARGET_COMPANIES_PATH, {"companies": []})
    return data.get("companies", []) if isinstance(data, dict) else []


def load_contact() -> dict:
    """Load private contact information for generated CVs."""
    return _read_yaml(CONTACT_PATH)


def load_career_facts() -> dict:
    """Load private verified career facts."""
    return _read_yaml(CAREER_FACTS_PATH, {"facts": []})


DEFAULTS = {
    "score_threshold": 75,
    "daily_limit": 40,
    "timezone": "Asia/Dubai",
    "max_age_days": 21,
}


REMOVED_CAPABILITIES = (
    "automatic job application submission",
    "browser-based form submission",
    "LinkedIn account login",
    "LinkedIn Easy Apply automation",
    "CAPTCHA solving",
    "automatic recruiter outreach",
    "automatic emails to employers",
    "autonomous screening-question submission",
)
