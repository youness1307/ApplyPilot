import yaml

from applypilot.career_facts import validate_career_facts
from applypilot.cv_generator import prepare_cv
from applypilot.database import update_job_score, upsert_job


def test_career_fact_validation_rejects_bad_status():
    result = validate_career_facts([{"id": "x", "evidence_status": "maybe"}])
    assert not result.passed
    assert any("invalid evidence_status" in error for error in result.errors)


def test_prepare_cv_generates_fact_linked_package(app_data):
    private = app_data / "private"
    (private / "career_facts.yaml").write_text(
        yaml.safe_dump(
            {
                "facts": [
                    {
                        "id": "fact-1",
                        "employer": "ExampleCo",
                        "approved_job_title": "Solutions Engineer",
                        "dates": "2020-2022",
                        "location": "Paris",
                        "fact": "Supported API integration discovery for strategic customers",
                        "metric": "10 launches",
                        "scope": "Enterprise customers",
                        "technologies": ["API", "SQL"],
                        "domains": ["MarTech"],
                        "career_tracks": ["Solutions Engineer"],
                        "keywords": ["integration", "customer", "API"],
                        "evidence_status": "confirmed",
                        "allowed_rephrasing_level": "light",
                        "source_resume": "example",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (private / "contact.yaml").write_text("full_name: Youness Gharbaoui\nemail: y@example.com\nlocation: Dubai\n", encoding="utf-8")
    job_id, _ = upsert_job(
        {
            "source": "manual",
            "company": "Acme",
            "job_title": "Solutions Engineer",
            "location": "Dubai",
            "country": "United Arab Emirates",
            "complete_job_description": "API integration customer implementation",
            "canonical_application_url": "https://example.com/job",
        }
    )
    update_job_score(
        job_id,
        {
            "overall_score": 80,
            "selected_career_track": "Solutions Engineer",
            "component_scores": {},
            "score_explanation": "good",
            "strongest_matching_facts": [],
            "major_gaps": [],
            "hard_blockers": [],
            "recommendation": "Strong application",
        },
    )
    out_dir = prepare_cv(job_id)
    html = (out_dir / "cv.html").read_text(encoding="utf-8")
    assert 'data-fact-ids="fact-1"' in html
    assert (out_dir / "fact_validation.json").exists()
