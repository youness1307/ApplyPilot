"""CLI for the private ApplyPilot job-search assistant."""

from __future__ import annotations

import json

import typer
from rich.console import Console
from rich.table import Table

from applypilot import __version__, config
from applypilot.cv_generator import prepare_cv
from applypilot.database import get_job, get_stats, init_db, list_jobs, set_status, upsert_job
from applypilot.pipeline import generate_digest, run_daily_workflow
from applypilot.sources import extract_job_from_url

app = typer.Typer(
    name="applypilot",
    help="Private job-search assistant. It cannot submit job applications.",
    no_args_is_help=True,
)
console = Console()


def _bootstrap() -> None:
    config.load_env()
    config.ensure_dirs()
    init_db()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"applypilot {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(False, "--version", "-V", help="Show version and exit.", callback=_version_callback, is_eager=True),
) -> None:
    """Private, manual-approval job-search assistant."""


@app.command()
def run(limit: int | None = typer.Option(None, "--limit", "-l", help="Maximum newly scored jobs.")) -> None:
    """Run discovery, scoring, and digest generation."""
    _bootstrap()
    result = run_daily_workflow(limit=limit)
    console.print_json(json.dumps(result))


@app.command("ingest-url")
def ingest_url(url: str) -> None:
    """Manually ingest a vacancy URL for extraction and scoring."""
    _bootstrap()
    job = extract_job_from_url(url, "manual")
    job_id, inserted = upsert_job(job)
    console.print(f"[green]{'Added' if inserted else 'Updated'}[/green] {job_id}")


@app.command("prepare-cv")
def prepare_cv_command(
    job_id: str,
    override_threshold: bool = typer.Option(False, "--override-threshold", help="Generate even below the configured score threshold."),
) -> None:
    """Generate a fact-constrained HTML CV package for an approved job."""
    _bootstrap()
    set_status(job_id, "prepare_cv")
    out_dir = prepare_cv(job_id, override_threshold=override_threshold)
    console.print(f"[green]CV ready:[/green] {out_dir / 'cv.html'}")


@app.command("set-status")
def set_status_command(job_id: str, status: str, notes: str | None = typer.Option(None, "--notes")) -> None:
    """Update application-tracker status."""
    _bootstrap()
    set_status(job_id, status, notes=notes)
    console.print(f"[green]Updated[/green] {job_id} -> {status}")


@app.command()
def status() -> None:
    """Show database status counts."""
    _bootstrap()
    stats = get_stats()
    table = Table(title="Job Agent Status")
    table.add_column("Metric")
    table.add_column("Count", justify="right")
    table.add_row("Total jobs", str(stats["total"]))
    table.add_row("Scored jobs", str(stats["scored"]))
    table.add_row("CV ready", str(stats["cv_ready"]))
    for status_name, count in sorted(stats["by_status"].items()):
        table.add_row(status_name, str(count))
    console.print(table)


@app.command("list")
def list_command(
    status_filter: str | None = typer.Option(None, "--status"),
    min_score: int | None = typer.Option(None, "--min-score"),
    limit: int = typer.Option(20, "--limit"),
) -> None:
    """List jobs for shortlist review."""
    _bootstrap()
    table = Table(title="Jobs")
    for column in ("ID", "Score", "Company", "Role", "Location", "Track", "Status", "URL"):
        table.add_column(column)
    for job in list_jobs(status=status_filter, min_score=min_score, limit=limit):
        table.add_row(
            job["internal_job_id"],
            str(job.get("fit_score") or ""),
            job.get("company") or "",
            job.get("job_title") or "",
            job.get("location") or "",
            job.get("selected_career_track") or "",
            job.get("status") or "",
            job.get("canonical_application_url") or "",
        )
    console.print(table)


@app.command("digest")
def digest_command() -> None:
    """Generate the daily digest from stored scored jobs."""
    _bootstrap()
    path = generate_digest()
    console.print(f"[green]Digest written:[/green] {path}")


@app.command("show")
def show_command(job_id: str) -> None:
    """Show one canonical job record."""
    _bootstrap()
    job = get_job(job_id)
    if not job:
        console.print("[red]Job not found[/red]")
        raise typer.Exit(1)
    console.print_json(json.dumps(job, default=str))


if __name__ == "__main__":
    app()
