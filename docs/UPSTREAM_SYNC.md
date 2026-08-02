# Upstream Sync

Upstream is `Pickle-Pixel/ApplyPilot` and is AGPL-3.0-only.

This fork reuses the package layout, SQLite-first design, source-adapter concepts, and LLM-provider ideas. It removes autonomous application submission, CAPTCHA support, and browser form workers.

When syncing upstream:

1. Fetch upstream `main`.
2. Inspect changes touching discovery, enrichment, LLM, and database modules.
3. Do not reintroduce `applypilot apply`, CAPTCHA solving, or browser submission files.
4. Preserve upstream copyright and licence notices.
