from applypilot.filters import apply_hard_filters
from applypilot.scoring_engine import score_job


def test_hard_filter_excluded_title():
    job = {"job_title": "Junior Product Manager", "country": "United Arab Emirates"}
    settings = {"hard_filters": {"excluded_titles": ["junior"], "allowed_countries": ["United Arab Emirates"]}}
    assert apply_hard_filters(job, settings) == ["Excluded title: junior"]


def test_multi_track_scoring_selects_solutions_engineer():
    job = {
        "job_title": "Senior Solutions Engineer, AI Data Platform",
        "location": "Dubai",
        "country": "United Arab Emirates",
        "remote_status": "hybrid",
        "complete_job_description": "Lead customer discovery, demos, API integration and implementation planning for enterprise AI customers.",
    }
    facts = [
        {
            "id": "f1",
            "fact": "Supported API integration discovery for enterprise customers",
            "technologies": ["API", "SQL"],
            "domains": ["AI", "data"],
            "keywords": ["implementation", "customer"],
            "career_tracks": ["Solutions Engineer"],
            "evidence_status": "confirmed",
        }
    ]
    settings = {"hard_filters": {"allowed_countries": ["United Arab Emirates"]}}
    result = score_job(job, settings, facts)
    assert result["selected_career_track"] == "Solutions Engineer"
    assert result["component_scores"]["core_responsibility_match"] > 0
    assert result["overall_score"] >= 65
