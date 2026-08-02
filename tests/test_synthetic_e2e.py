import yaml

from applypilot import config
from applypilot.career_facts import load_document_facts
from applypilot.cv_generator import prepare_cv
from applypilot.database import get_connection, list_jobs, update_job_score
from applypilot.pipeline import generate_digest
from applypilot.scoring_engine import score_job
from applypilot.sources import run_discovery


class SyntheticAdapter:
    name = "synthetic"

    def discover(self, settings):
        return [
            {
                "source": "synthetic",
                "source_job_id": "synth-1",
                "company": "Synthetic AI",
                "job_title": "Senior Solutions Engineer, AI Platform",
                "location": "Dubai",
                "country": "United Arab Emirates",
                "remote_status": "hybrid",
                "canonical_application_url": "https://example.com/jobs/synth-1",
                "complete_job_description": "Customer-facing API integration discovery and implementation planning for enterprise AI data customers.",
                "source_reliability": "high",
            }
        ]


def test_synthetic_end_to_end_demo(app_data):
    (app_data / "config" / "settings.yaml").write_text(
        yaml.safe_dump({"score_threshold": 65, "digest_threshold": 65, "hard_filters": {"allowed_countries": ["United Arab Emirates"]}}),
        encoding="utf-8",
    )
    (app_data / "private" / "contact.yaml").write_text("full_name: Youness Gharbaoui\nemail: y@example.com\nlocation: Dubai\n", encoding="utf-8")
    (app_data / "private" / "career_facts.yaml").write_text(
        yaml.safe_dump(
            {
                "facts": [
                    {
                        "id": "fact-synth-1",
                        "employer": "ExampleCo",
                        "approved_job_title": "Solutions Engineer",
                        "dates": "2020-2022",
                        "location": "Paris",
                        "fact": "Supported API integration discovery and implementation planning for enterprise customers",
                        "metric": "12 launches",
                        "scope": "Enterprise customers",
                        "technologies": ["API", "SQL", "AI"],
                        "domains": ["data", "MarTech"],
                        "career_tracks": ["Solutions Engineer"],
                        "keywords": ["customer", "implementation", "integration", "enterprise"],
                        "evidence_status": "confirmed",
                        "allowed_rephrasing_level": "light",
                        "source_resume": "synthetic",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    results = run_discovery(adapters=[SyntheticAdapter()], settings=config.load_settings())
    assert results[0].new == 1
    job = list_jobs(limit=1)[0]
    scored = score_job(job, config.load_settings(), load_document_facts())
    update_job_score(job["internal_job_id"], scored)
    digest = generate_digest()
    out_dir = prepare_cv(job["internal_job_id"], override_threshold=True)
    refreshed = get_connection().execute("SELECT status FROM jobs WHERE internal_job_id = ?", (job["internal_job_id"],)).fetchone()
    assert refreshed["status"] == "cv_ready"
    assert "daily-digest.md" in digest
    assert (out_dir / "cv.html").exists()
