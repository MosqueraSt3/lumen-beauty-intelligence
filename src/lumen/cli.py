"""Command line entry point: ``lumen --help``."""

from __future__ import annotations

import json
import logging
import tempfile
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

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
from lumen.sources import dane, google_business, google_static_map, instagram, search_console, umami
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
umami_app = typer.Typer(help="Landing page visits (Umami share link, ADR 0010).", no_args_is_help=True)
search_console_app = typer.Typer(
    help="Google Search Console: searches that show the studio (ADR 0010).", no_args_is_help=True
)
google_business_app = typer.Typer(
    help="Google Business Profile: Maps and Search views, actions, searches, review stars (ADR 0010).",
    no_args_is_help=True,
)
instagram_app = typer.Typer(
    help="Instagram: account reach, posts, followers and their demographics (ADR 0010).", no_args_is_help=True
)
content_app = typer.Typer(help="Weekly content ideas (trends + studio data, ADR 0009).", no_args_is_help=True)
app.add_typer(competition_app, name="competition")
app.add_typer(warehouse_app, name="warehouse")
app.add_typer(report_app, name="report")
app.add_typer(bookings_app, name="bookings")
app.add_typer(export_app, name="export")
app.add_typer(dane_app, name="dane")
app.add_typer(content_app, name="content")
app.add_typer(umami_app, name="umami")
app.add_typer(search_console_app, name="search-console")
app.add_typer(google_business_app, name="google-business")
app.add_typer(instagram_app, name="instagram")

DEFAULT_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "google_places_ibague_fictional.json"
BOOKINGS_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "bookings_synthetic.json"
DANE_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "dane_population_ibague_2025_2027.json"
UMAMI_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "umami_fictional.json"
SEARCH_CONSOLE_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "search_console_fictional.json"
GOOGLE_BUSINESS_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "google_business_fictional.json"
INSTAGRAM_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "instagram_fictional.json"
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


@umami_app.command("extract")
def umami_extract(
    days: Annotated[int, typer.Option(min=1, max=180, help="Complete days to read, ending yesterday.")] = 90,
    offline: Annotated[bool, typer.Option(help="Use the fictional fixture instead of Umami.")] = False,
) -> None:
    """Daily visits, referrers, clicks and UTMs of the landing page, into raw files."""
    _guard_offline(offline)
    settings = get_settings()
    share_url = settings.umami_share_url
    if not offline and share_url is None:
        typer.echo("Set LUMEN_UMAMI_SHARE_URL in .env.", err=True)
        raise typer.Exit(code=2)

    run_id = new_run_id()
    now = datetime.now(UTC)
    stamp = {"run_id": run_id, "extracted_at": now.isoformat()}

    def save(get: umami.Getter, today: date) -> None:
        first = umami.first_tracked_day(get)
        if first is None:
            typer.echo("Umami has no data yet.")
            return
        fetched = list(umami.fetch_days(get, umami.days_to_fetch(first, today, days)))
        if not fetched:
            typer.echo("No complete day to read yet.")
            return
        for dataset, rows in (
            ("daily_stats", [{**stamp, "day": d.day.isoformat(), **d.stats} for d in fetched]),
            ("daily_metrics", [{**stamp, "day": d.day.isoformat(), **m} for d in fetched for m in d.metrics]),
        ):
            result = write_jsonl(
                rows,
                raw_dir=settings.raw_dir,
                source="umami",
                dataset=dataset,
                run_id=run_id,
                ingest_date=now.date().isoformat(),
                allow_empty=True,
            )
            typer.echo(f"{dataset}: {result.records} rows")

    if offline or share_url is None:
        fixture_days = json.loads(UMAMI_FIXTURE.read_text(encoding="utf-8"))["days"]
        save(umami.fixture_getter(UMAMI_FIXTURE), date.fromisoformat(max(fixture_days)) + timedelta(days=1))
    else:
        try:
            for get in umami.share_getter(
                share_url.get_secret_value(),
                settings.umami_api_url,
                settings.http_timeout_seconds,
            ):
                save(get, datetime.now(umami.BOGOTA).date())
        except httpx.HTTPError as exc:
            typer.echo(f"Cannot read Umami: {type(exc).__name__}", err=True)
            raise typer.Exit(code=1) from None
    typer.echo(f"Run {run_id} done.")


@search_console_app.command("extract")
def search_console_extract(
    days: Annotated[int, typer.Option(min=1, max=480, help="Days to read, ending yesterday.")] = 90,
    offline: Annotated[bool, typer.Option(help="Use the fictional fixture instead of Google.")] = False,
) -> None:
    """Clicks, impressions and position per day, search and page, for every visible property."""
    _guard_offline(offline)
    settings = get_settings()
    client_file, token_file = settings.google_oauth_client_file, settings.google_oauth_token_file
    if not offline and not (client_file.is_file() and token_file.is_file()):
        typer.echo(f"Missing Google OAuth files in {client_file.parent} (see docs/adr/0010).", err=True)
        raise typer.Exit(code=2)

    run_id = new_run_id()
    now = datetime.now(UTC)

    def save(call: search_console.Caller, today: date) -> None:
        start, end = search_console.days_to_fetch(today, days)
        result = write_jsonl(
            (
                {"run_id": run_id, "extracted_at": now.isoformat(), **row}
                for row in search_console.fetch(call, start, end)
            ),
            raw_dir=settings.raw_dir,
            source="search_console",
            dataset="daily",
            run_id=run_id,
            ingest_date=now.date().isoformat(),
            allow_empty=True,
        )
        typer.echo(f"daily: {result.records} rows ({start} to {end})")

    if offline:
        save(search_console.fixture_caller(SEARCH_CONSOLE_FIXTURE), date(2026, 12, 11))
    else:
        try:
            for call in search_console.oauth_caller(client_file, token_file, settings.http_timeout_seconds):
                save(call, datetime.now(umami.BOGOTA).date())
        except httpx.HTTPStatusError as exc:
            typer.echo(f"Search Console refused the request: HTTP {exc.response.status_code}", err=True)
            raise typer.Exit(code=1) from None
        except httpx.HTTPError as exc:
            typer.echo(f"Cannot reach Google: {type(exc).__name__}", err=True)
            raise typer.Exit(code=1) from None
    typer.echo(f"Run {run_id} done.")


@google_business_app.command("extract")
def google_business_extract(
    days: Annotated[
        int, typer.Option(min=1, max=google_business.MAX_DAYS, help="Days of metrics, ending yesterday.")
    ] = 90,
    months: Annotated[
        int, typer.Option(min=1, max=18, help="Months of search terms, ending this month.")
    ] = 6,
    offline: Annotated[bool, typer.Option(help="Use the fictional fixture instead of Google.")] = False,
) -> None:
    """Daily views and actions, monthly search terms and review stars of every managed location."""
    _guard_offline(offline)
    settings = get_settings()
    client_file, token_file = settings.google_oauth_client_file, settings.google_business_token_file
    if not offline and not (client_file.is_file() and token_file.is_file()):
        typer.echo(f"Missing Google OAuth files in {client_file.parent} (see docs/adr/0010).", err=True)
        raise typer.Exit(code=2)

    run_id = new_run_id()
    now = datetime.now(UTC)

    def write(dataset: str, rows: Iterable[dict[str, Any]]) -> int:
        return write_jsonl(
            ({"run_id": run_id, "extracted_at": now.isoformat(), **row} for row in rows),
            raw_dir=settings.raw_dir,
            source="google_business",
            dataset=dataset,
            run_id=run_id,
            ingest_date=now.date().isoformat(),
            allow_empty=True,
        ).records

    def save(call: google_business.Caller, today: date) -> None:
        start, end = google_business.days_to_fetch(today, days)
        names = google_business.locations(call)
        n = write(
            "daily_metrics", (r for loc in names for r in google_business.fetch_daily(call, loc, start, end))
        )
        typer.echo(f"daily_metrics: {n} rows ({start} to {end})")
        month_list = google_business.months_to_fetch(today, months)
        n = write(
            "search_keywords",
            (r for loc in names for m in month_list for r in google_business.fetch_keywords(call, loc, m)),
        )
        typer.echo(f"search_keywords: {n} rows ({month_list[0]:%Y-%m} to {month_list[-1]:%Y-%m})")
        n = write("reviews", (r for loc in names for r in google_business.fetch_reviews(call, loc)))
        typer.echo(f"reviews: {n} rows (stars and dates only)")

    if offline:
        save(google_business.fixture_caller(GOOGLE_BUSINESS_FIXTURE), date(2026, 12, 11))
    else:
        try:
            for call in google_business.oauth_caller(client_file, token_file, settings.http_timeout_seconds):
                save(call, datetime.now(umami.BOGOTA).date())
        except httpx.HTTPStatusError as exc:
            typer.echo(
                f"Google Business Profile refused the request: HTTP {exc.response.status_code}", err=True
            )
            raise typer.Exit(code=1) from None
        except httpx.HTTPError as exc:
            typer.echo(f"Cannot reach Google: {type(exc).__name__}", err=True)
            raise typer.Exit(code=1) from None


@instagram_app.command("extract")
def instagram_extract(
    days: Annotated[
        int, typer.Option(min=1, max=instagram.MAX_DAYS, help="Days of account metrics, ending yesterday.")
    ] = 30,
    offline: Annotated[bool, typer.Option(help="Use the fictional fixture instead of Meta.")] = False,
) -> None:
    """Daily account metrics, profile, posts with their counts and follower demographics."""
    _guard_offline(offline)
    settings = get_settings()
    token_file = settings.instagram_token_file
    if not offline and not token_file.is_file():
        typer.echo(
            f"Missing Instagram token {token_file.name} in {token_file.parent} (see docs/adr/0010).", err=True
        )
        raise typer.Exit(code=2)

    run_id = new_run_id()
    now = datetime.now(UTC)

    def write(dataset: str, rows: Iterable[dict[str, Any]]) -> int:
        return write_jsonl(
            ({"run_id": run_id, "extracted_at": now.isoformat(), **row} for row in rows),
            raw_dir=settings.raw_dir,
            source="instagram",
            dataset=dataset,
            run_id=run_id,
            ingest_date=now.date().isoformat(),
            allow_empty=True,
        ).records

    def save(call: instagram.Caller, today: date) -> None:
        account = instagram.account_id(call)
        day_list = instagram.days_to_fetch(today, days)
        n = write("account_daily", (r for d in day_list for r in instagram.fetch_day(call, account, d)))
        typer.echo(f"account_daily: {n} rows ({day_list[0]} to {day_list[-1]})")
        write("profile", [instagram.fetch_profile(call, account)])
        n = write("posts", instagram.fetch_posts(call, account))
        typer.echo(f"posts: {n} rows (counts only, no captions)")
        n = write("follower_demographics", instagram.fetch_demographics(call, account))
        typer.echo(f"follower_demographics: {n} rows")

    if offline:
        save(instagram.fixture_caller(INSTAGRAM_FIXTURE), date(2026, 12, 11))
    else:
        try:
            for call in instagram.token_caller(token_file, settings.http_timeout_seconds):
                save(call, datetime.now(instagram.BOGOTA).date())
        except httpx.HTTPStatusError as exc:
            typer.echo(f"Instagram refused the request: HTTP {exc.response.status_code}", err=True)
            raise typer.Exit(code=1) from None
        except httpx.HTTPError as exc:
            typer.echo(f"Cannot reach Meta: {type(exc).__name__}", err=True)
            raise typer.Exit(code=1) from None
        except LookupError as exc:
            typer.echo(str(exc), err=True)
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
