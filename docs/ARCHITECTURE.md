# Architecture

The fork keeps the Python package shape but changes the product boundary.

- `config.py`: Synology-friendly mounted paths and private YAML loading.
- `database.py`: canonical SQLite schema and status transitions.
- `sources.py`: modular discovery adapters for email alerts, manual URLs, target companies, and optional JobSpy.
- `filters.py`: configurable hard blockers.
- `scoring_engine.py`: deterministic 0-100 multi-track scoring.
- `career_facts.py`: verified evidence schema validation.
- `cv_generator.py`: fact-constrained HTML CV output packages.
- `pipeline.py`: daily discovery, scoring, and digest orchestration.
- `cli.py`: manual-review CLI.

Removed upstream runtime areas include autonomous browser submission, CAPTCHA solving, Claude application prompts, and parallel Chrome workers.
