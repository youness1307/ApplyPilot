from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture
def app_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "data"
    monkeypatch.setenv("APPLYPILOT_DIR", str(data))
    monkeypatch.setenv("APPLYPILOT_DB_PATH", str(data / "database" / "job_agent.sqlite3"))
    from applypilot import config
    from applypilot.database import close_connection, init_db

    config.APP_DIR = data
    config.CONFIG_DIR = data / "config"
    config.PRIVATE_DIR = data / "private"
    config.MASTER_CV_DIR = data / "master-cvs"
    config.GENERATED_DIR = data / "generated"
    config.DATABASE_DIR = data / "database"
    config.LOG_DIR = data / "logs"
    config.BACKUP_DIR = data / "backups"
    config.DB_PATH = data / "database" / "job_agent.sqlite3"
    config.SETTINGS_PATH = data / "config" / "settings.yaml"
    config.TARGET_COMPANIES_PATH = data / "config" / "target_companies.yaml"
    config.CAREER_FACTS_PATH = data / "private" / "career_facts.yaml"
    config.CONTACT_PATH = data / "private" / "contact.yaml"
    config.ensure_dirs()
    init_db(config.DB_PATH)
    yield data
    close_connection(config.DB_PATH)
    os.environ.pop("APPLYPILOT_DB_PATH", None)
