"""Command line entry point: ``lumen --help``."""

from __future__ import annotations

import json
import logging
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import duckdb
import httpx
import psycopg
import typer

from lumen.census_config import CensusConfig
from lumen.competition import CompetitionError, run_competition
from lumen.config import PROJECT_ROOT, get_settings
from lumen.content.brief import build_brief
from lumen.content.ideas import ClaudeError, Runner, claude_cli_runner, generate
from lumen.reports.calendar_ics import write_calendar
from lumen.reports.clients import write_clients_report
from lumen.reports.competition import write_report_file
from lumen.reports.content import write_content_report
from lumen.serving import export_serving
from lumen.sources import dane, google_static_map
from lumen.sources.bookings_db import Fetcher, extract, fixture_fetcher, postgres_fetcher
from lumen.storage import new_run_id, write_jsonl
from lumen.warehouse import load_raw

app = typer.Typer(help="Market intelligence pipeline for the studio.", no_args_is_help=True)
competition_app = typer.Typer(
    help="Live competitor analysis (Google Places, nothing stored).", no_args_is_help=True
)
warehouse_app = typer.Typer(help="DuckDB warehouse.", no_args_is_help=True)
report_app = typer.Typer(help="Reports for the business.", no_args_is_help=True)
bookings_app = typer.Typer(help="Studio booking app (PostgreSQL).", no_args_is_help=True)
export_app = typer.Typer(help="Exports for downstream tools.", no_args_is_help=True)
dane_app = typer.Typer(help="DANE population projections (yearly).", no_args_is_help=True)
content_app = typer.Typer(help="Weekly content ideas (trends + studio data, ADR 0009).", no_args_is_help=True)
app.add_typer(competition_app, name="competition")
app.add_typer(warehouse_app, name="warehouse")
app.add_typer(report_app, name="report")
app.add_typer(bookings_app, name="bookings")
app.add_typer(export_app, name="export")
app.add_typer(dane_app, name="dane")
app.add_typer(content_app, name="content")

DEFAULT_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "google_places_ibague_fictional.json"
BOOKINGS_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "bookings_synthetic.json"
DANE_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "dane_population_ibague_2025_2027.json"
CONTENT_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "content_ideas_fictional.json"
OFFLINE_PSEUDONYM_KEY = b"offline-fixture-key-not-secret"


@app.callback()
def _setup(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # One line per HTTP request is only useful when debugging.
    logging.getLogger("httpx").setLevel(logging.DEBUG if verbose else logging.WARNING)


def _guard_offline(offline: bool) -> None:
    """Fixture data may only go to a demo data dir, so it can never mix with real data."""
    data_dir = get_settings().data_dir
    if offline and data_dir.name != "demo":
        typer.echo(
            f"--offline writes fictional data; point LUMEN_DATA_DIR at a 'demo' folder "
            f"(e.g. LUMEN_DATA_DIR=data/demo, as `make demo` does). Current: {data_dir}",
            err=True,
        )
        raise typer.Exit(code=2)


@competition_app.command("plan")
def competition_plan() -> None:
    """Show the census plan and its worst-case number of billable requests; calls nothing."""
    settings = get_settings()
    cfg = CensusConfig.load(settings.config_dir / "places_census.toml")
    typer.echo(
        f"Census of {cfg.area_name}: {len(cfg.queries)} queries x {len(cfg.tiles)} tiles. "
        f"Worst case {cfg.max_requests} requests; budget per run {settings.places_max_requests_per_run}."
    )


@competition_app.command("report")
def competition_report(
    offline: Annotated[bool, typer.Option(help="Use the fictional fixture; no Google calls.")] = False,
    open_report: Annotated[bool, typer.Option("--open/--no-open", help="Open it in the browser.")] = True,
) -> None:
    """Live competitor analysis: query Google, build the report, keep only place IDs (ADR 0006)."""
    settings = get_settings()
    try:
        run = run_competition(settings, offline=offline)
    except CompetitionError as exc:
        typer.echo(f"Competition analysis failed, nothing was kept: {exc}", err=True)
        raise typer.Exit(code=1) from None
    map_png = None
    studio = run.report.studio
    if not offline and settings.google_maps_api_key is not None:
        try:
            map_png = google_static_map.fetch_png(
                google_static_map.build_params(
                    (studio.latitude, studio.longitude) if studio else None,
                    [(c.latitude, c.longitude) for c in run.report.competitors],
                ),
                settings.google_maps_api_key.get_secret_value(),
            )
        except (httpx.HTTPError, ValueError) as exc:
            typer.echo(f"Map not available ({exc}); the report goes without it.", err=True)
    # A view, not an archive: a single temp file, overwritten on every run.
    path = write_report_file(run.report, Path(tempfile.gettempdir()) / "lumen-competencia.html", map_png)
    typer.echo(f"{run.requests_used} requests; {len(run.competitors)} places. Report -> {path}")
    if run.stop_reason:
        typer.echo(f"Stopped early ({run.stop_reason}).", err=True)
    if open_report:
        typer.launch(str(path))


@bookings_app.command("extract")
def bookings_extract(
    offline: Annotated[
        bool, typer.Option(help="Use the synthetic fixture instead of the booking database.")
    ] = False,
) -> None:
    """Snapshot the booking app's tables, pseudonymised, into raw files."""
    _guard_offline(offline)
    settings = get_settings()
    if offline:
        key = OFFLINE_PSEUDONYM_KEY
    elif settings.pseudonym_key is None or settings.bookings_db_password is None:
        typer.echo("Set LUMEN_PSEUDONYM_KEY and LUMEN_BOOKINGS_DB_PASSWORD in .env.", err=True)
        raise typer.Exit(code=2)
    else:
        key = settings.pseudonym_key.get_secret_value().encode("utf-8")

    run_id = new_run_id()
    now = datetime.now(UTC)

    def save(fetch: Fetcher) -> None:
        for spec, rows in extract(fetch, key):
            result = write_jsonl(
                ({**row, "run_id": run_id, "extracted_at": now.isoformat()} for row in rows),
                raw_dir=settings.raw_dir,
                source="bookings_db",
                dataset=spec.table,
                run_id=run_id,
                ingest_date=now.date().isoformat(),
                allow_empty=True,
            )
            typer.echo(f"{spec.table}: {result.records} rows")

    if offline:
        save(fixture_fetcher(BOOKINGS_FIXTURE))
    else:
        try:
            with postgres_fetcher(settings.bookings_conninfo) as fetch:
                save(fetch)
        except psycopg.OperationalError as exc:
            typer.echo(f"Cannot reach the booking database: {exc}", err=True)
            raise typer.Exit(code=1) from None
    typer.echo(f"Run {run_id} done.")


def _dane_source(settings_dir: Path, raw_dir: Path) -> tuple[dane.DaneConfig, Path]:
    config = dane.DaneConfig.load(settings_dir / "dane.toml")
    return config, raw_dir / "dane" / "source" / config.file_name


@dane_app.command("download")
def dane_download() -> None:
    """Download the official projections workbook (~130 MB) from dane.gov.co, once a year."""
    settings = get_settings()
    config, target = _dane_source(settings.config_dir, settings.raw_dir)
    typer.echo(f"Downloading {config.url}")
    dane.download(config.url, target)
    typer.echo(f"{target} ({target.stat().st_size / 1e6:.0f} MB, sha256 {dane.sha256(target)[:16]}…)")


@dane_app.command("extract")
def dane_extract(
    offline: Annotated[
        bool, typer.Option(help="Use the small fixture (public DANE rows, 2025-2027) instead.")
    ] = False,
) -> None:
    """Extract the configured municipalities from the downloaded workbook into raw files."""
    _guard_offline(offline)
    settings = get_settings()
    if offline:
        rows = json.loads(DANE_FIXTURE.read_text(encoding="utf-8"))["rows"]
        checksum = "fixture"
    else:
        config, source = _dane_source(settings.config_dir, settings.raw_dir)
        if not source.exists():
            typer.echo("The DANE workbook is missing. Run `lumen dane download` first.", err=True)
            raise typer.Exit(code=1)
        checksum = dane.sha256(source)
        rows = dane.extract_population(source, config)
    run_id = new_run_id()
    now = datetime.now(UTC)
    result = write_jsonl(
        (
            {**row, "run_id": run_id, "extracted_at": now.isoformat(), "source_sha256": checksum}
            for row in rows
        ),
        raw_dir=settings.raw_dir,
        source="dane",
        dataset="population",
        run_id=run_id,
        ingest_date=now.date().isoformat(),
    )
    typer.echo(f"{result.records} rows -> {result.path}")


@warehouse_app.command("load")
def warehouse_load() -> None:
    """Rebuild the ``raw`` schema in DuckDB from the raw files."""
    settings = get_settings()
    loaded = load_raw(settings.warehouse_path, settings.raw_dir)
    if not loaded:
        typer.echo("No raw files found. Run `lumen places census` first.", err=True)
        raise typer.Exit(code=1)
    for table, rows in loaded.items():
        typer.echo(f"raw.{table}: {rows} rows")


@report_app.command("clients")
def report_clients() -> None:
    """Write the clients and sales report (HTML, Spanish) from the booking marts."""
    settings = get_settings()
    try:
        path = write_clients_report(settings.warehouse_path, settings.reports_dir)
    except (duckdb.Error, ValueError) as exc:
        typer.echo(f"Cannot build the report: {exc}. Run the pipeline first.", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"Report -> {path}")


@export_app.command("calendar")
def export_calendar() -> None:
    """Write the campaign calendar as an .ics file to import into Google Calendar."""
    settings = get_settings()
    try:
        path, count = write_calendar(settings.warehouse_path, settings.reports_dir)
    except (duckdb.Error, ValueError) as exc:
        typer.echo(f"Cannot build the calendar: {exc}. Run the pipeline first.", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"{count} campaigns -> {path}")


@export_app.command("serving")
def export_serving_cmd() -> None:
    """Export the dashboard's allowlist of marts to Parquet (no client or staff keys)."""
    settings = get_settings()
    counts = export_serving(settings.warehouse_path, settings.serving_dir)
    if not counts:
        typer.echo("No marts found. Run the pipeline first.", err=True)
        raise typer.Exit(code=1)
    for name, rows in counts.items():
        typer.echo(f"{name}: {rows} rows")
    typer.echo(f"Serving layer -> {settings.serving_dir}")


def _fixture_runner() -> Runner:
    fixture = json.loads(CONTENT_FIXTURE.read_text(encoding="utf-8"))

    def run(_prompt: str, schema: dict[str, object], _tools: tuple[str, ...]) -> dict[str, object]:
        key = next(iter(schema["properties"]))  # type: ignore[call-overload]
        answer: dict[str, object] = fixture[key]
        return answer

    return run


@content_app.command("ideas")
def content_ideas(
    offline: Annotated[bool, typer.Option(help="Fictional trends and ideas; Claude is not called.")] = False,
    model: Annotated[str, typer.Option(help="Claude model alias for `claude -p`.")] = "sonnet",
    week_of: Annotated[str | None, typer.Option(help="Week start, YYYY-MM-DD (default: today).")] = None,
    open_report: Annotated[bool, typer.Option("--open/--no-open", help="Open it in the browser.")] = False,
) -> None:
    """Brief from the serving layer -> trends (web) -> 5 video ideas -> Spanish HTML report."""
    _guard_offline(offline)
    settings = get_settings()
    today = date.fromisoformat(week_of) if week_of else datetime.now(UTC).astimezone().date()
    try:
        brief = build_brief(settings.serving_dir, today)
    except (FileNotFoundError, duckdb.Error) as exc:
        typer.echo(f"Cannot build the brief: {exc}. Run `lumen export serving` first.", err=True)
        raise typer.Exit(code=1) from None
    try:
        run = _fixture_runner() if offline else claude_cli_runner(model)
        typer.echo("Searching this week's trends and writing the ideas (a few minutes)...")
        trends, ideas = generate(brief, run)
    except ClaudeError as exc:
        typer.echo(f"Content ideas failed: {exc}", err=True)
        raise typer.Exit(code=1) from None
    # Kept for the monthly review: what was proposed, from which data and trends.
    run_dir = settings.data_dir / "content" / brief["week_of"]
    run_dir.mkdir(parents=True, exist_ok=True)
    for name, value in (("brief", brief), ("trends", trends), ("ideas", ideas)):
        (run_dir / f"{name}.json").write_text(
            json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    path = write_content_report(brief, trends, ideas, settings.reports_dir)
    typer.echo(f"{len(ideas['ideas'])} ideas, {len(trends['trends'])} trends. Report -> {path}")
    if open_report:
        typer.launch(str(path))


if __name__ == "__main__":
    app()
