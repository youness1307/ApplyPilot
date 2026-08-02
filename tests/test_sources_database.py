import pytest

from applypilot.database import get_connection, upsert_job
from applypilot.sources import run_discovery, validate_public_url


def test_dedup_merges_urls(app_data):
    job = {
        "source": "manual",
        "source_job_id": "abc",
        "company": "Acme",
        "job_title": "Senior Product Manager",
        "location": "Dubai",
        "canonical_application_url": "https://jobs.example/a",
    }
    job_id, inserted = upsert_job(job)
    assert inserted
    job["canonical_application_url"] = "https://boards.greenhouse.io/acme/jobs/abc"
    job["official_url_preferred"] = True
    same_id, inserted = upsert_job(job)
    assert same_id == job_id
    assert not inserted
    row = get_connection().execute("SELECT * FROM jobs WHERE internal_job_id = ?", (job_id,)).fetchone()
    assert "greenhouse" in row["canonical_application_url"]


class GoodAdapter:
    name = "good"

    def discover(self, settings):
        return [{"source": "good", "company": "Acme", "job_title": "Solutions Engineer", "location": "Remote"}]


class BadAdapter:
    name = "bad"

    def discover(self, settings):
        raise RuntimeError("broken source")


def test_source_failure_is_isolated(app_data):
    results = run_discovery(adapters=[BadAdapter(), GoodAdapter()], settings={})
    assert [r.ok for r in results] == [False, True]
    assert results[1].new == 1


@pytest.mark.parametrize("url", ["http://localhost/job", "file:///etc/passwd", "https://127.0.0.1/job"])
def test_manual_url_rejects_private_targets(url):
    with pytest.raises(ValueError):
        validate_public_url(url)
