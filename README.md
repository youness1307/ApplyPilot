# ApplyPilot Personal Job Agent

This fork adapts the upstream AGPL-3.0 ApplyPilot project into a private, single-user job-search assistant for manual applications.

It discovers recent jobs from modular sources, deduplicates them into SQLite, scores them against multiple career tracks, produces a daily shortlist, and generates fact-constrained HTML CV packages only after manual approval.

It deliberately does not submit applications, automate browser forms, log into LinkedIn, solve CAPTCHAs, send recruiter messages, email employers, or answer screening questions autonomously.

## Quick Start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
APPLYPILOT_DIR="$(pwd)/.local-data" applypilot status
APPLYPILOT_DIR="$(pwd)/.local-data" applypilot run
```

## Synology Layout

Create:

```text
/volume1/docker/job-agent/
├── config/
├── private/
├── master-cvs/
├── generated/
├── database/
├── logs/
└── backups/
```

Copy `.env.example` to `/volume1/docker/job-agent/config/.env`, copy `src/applypilot/config/settings.example.yaml` to `/volume1/docker/job-agent/config/settings.yaml`, and keep private files such as `career_facts.yaml` and contact details under `/volume1/docker/job-agent/private/`.

Run with:

```bash
docker compose up -d --build
docker compose run --rm job-agent applypilot run
```

## Commands

- `applypilot run`: discover, score, and generate a digest.
- `applypilot ingest-url URL`: manually add a vacancy URL.
- `applypilot list --min-score 65`: review the shortlist.
- `applypilot set-status JOB_ID prepare_cv`: approve CV preparation.
- `applypilot prepare-cv JOB_ID`: generate `cv.html` and validation reports.
- `applypilot set-status JOB_ID applied`: mark a manually submitted application.
- `applypilot digest`: regenerate the daily digest.
- `applypilot status`: show status counts.

There is no `applypilot apply` command in this fork.

## Sources

Enabled source categories are:

- email alert files mounted at `/data/private/email-alerts`;
- target company or ATS URLs configured in `/data/config/target_companies.yaml`;
- optional JobSpy public-board discovery when `python-jobspy` is installed and enabled;
- manual URL ingestion.

LinkedIn is only allowed through public job results or email alerts. Authenticated LinkedIn scraping, Easy Apply, and login automation are excluded.

## CV Generation

Private facts live in `/data/private/career_facts.yaml`. Only `confirmed` and `supported_rephrase` facts may appear in generated documents. Every generated bullet stores supporting fact IDs using `data-fact-ids`.

Each approved vacancy writes:

- `cv.html`
- `job_description.txt`
- `fit_analysis.json`
- `keyword_mapping.json`
- `fact_validation.json`
- `changes.md`
- `application_message.txt`
- `application_answers.md`
- `metadata.json`

## Licence

Upstream ApplyPilot is AGPL-3.0-only. This fork preserves the licence. If you distribute it or expose it as a network service to others, AGPL source-code obligations may apply.
