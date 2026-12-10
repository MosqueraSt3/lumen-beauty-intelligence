"""On-demand competitor analysis that keeps no Google Places content (ADR 0006).

Google's Places API policies forbid storing Places content; only place IDs may be kept. So the competition
analysis runs end to end inside a temporary directory: census -> raw files -> DuckDB -> the same dbt models
and tests -> results in memory. The directory is deleted when the run ends, whatever happens, and the only
thing written to disk is the place ID registry.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import httpx

from lumen import registry
from lumen.census_config import CensusConfig
from lumen.config import PROJECT_ROOT, Settings
from lumen.reports.competition import ReportData, load_report_data
from lumen.sources.google_places import CensusOutcome, PlacesClient, RateLimiter, RequestBudget, run_census
from lumen.sources.places_fixture import fixture_transport
from lumen.storage import new_run_id, write_jsonl
from lumen.warehouse import GOOGLE_PLACES_TEXT_SEARCH, load_raw

DBT_DIR = PROJECT_ROOT / "dbt"
PLACES_SELECTOR = "+tag:google_places"  # the models and what they depend on (seeds)
FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "google_places_ibague_fictional.json"


class CompetitionError(RuntimeError):
    """The live analysis could not complete; nothing was kept."""


@dataclass(frozen=True, slots=True)
class CompetitionRun:
    report: ReportData
    competitors: list[dict[str, Any]]
    direct: list[dict[str, Any]]
    requests_used: int
    stop_reason: str | None
    fetched_at: datetime
    is_fixture: bool


@contextmanager
def _scratch() -> Iterator[Path]:
    path = Path(tempfile.mkdtemp(prefix="lumen-places-"))
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def _rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    cursor = con.execute(sql)
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _dbt_build(warehouse: Path, scratch: Path) -> None:
    """Run dbt in its own process: it releases the DuckDB file when it exits and keeps no state in ours."""
    dbt = Path(sys.executable).with_name("dbt")
    result = subprocess.run(  # noqa: S603 - fixed executable and arguments, no user input
        [
            str(dbt),
            "build",
            "--project-dir", str(DBT_DIR),
            "--profiles-dir", str(DBT_DIR),
            "--select", PLACES_SELECTOR,
            "--target-path", str(scratch / "target"),
            "--log-path", str(scratch / "logs"),
        ],
        env={**os.environ, "LUMEN_DUCKDB_PATH": str(warehouse)},
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )  # fmt: skip
    if result.returncode != 0:
        failures = [line for line in result.stdout.splitlines() if "ERROR" in line or "FAIL" in line]
        raise CompetitionError("dbt build of the competition models failed: " + " | ".join(failures[-5:]))


def run_competition(settings: Settings, *, offline: bool = False) -> CompetitionRun:
    """Run the live competitor analysis. Updates the place ID registry; keeps nothing else."""
    cfg = CensusConfig.load(settings.config_dir / "places_census.toml")
    budget = RequestBudget(settings.places_max_requests_per_run)
    if offline:
        transport: httpx.BaseTransport = fixture_transport(FIXTURE)
        api_key = "offline-fixture"
        limiter = None
    else:
        if settings.google_maps_api_key is None:
            raise CompetitionError("LUMEN_GOOGLE_MAPS_API_KEY is not set")
        transport = httpx.HTTPTransport()
        api_key = settings.google_maps_api_key.get_secret_value()
        limiter = RateLimiter(settings.places_max_requests_per_minute)

    run_id = new_run_id()
    fetched_at = datetime.now(UTC)
    outcome = CensusOutcome()
    with _scratch() as scratch:
        raw_dir, warehouse = scratch / "raw", scratch / "warehouse.duckdb"
        with httpx.Client(transport=transport, timeout=settings.http_timeout_seconds) as http:
            client = PlacesClient(http, api_key, budget, limiter)
            pages = run_census(
                client, cfg.queries, cfg.tiles, max_depth=cfg.max_subdivision_depth, outcome=outcome
            )
            try:
                write_jsonl(
                    (
                        {
                            "query": p.query,
                            "tile_id": p.tile_id,
                            "page": p.page,
                            "fetched_at": p.fetched_at.isoformat(),
                            "response": p.response,
                            "run_id": run_id,
                            "is_offline_fixture": offline,
                        }
                        for p in pages
                    ),
                    raw_dir=raw_dir,
                    source="google_places",
                    dataset="text_search",
                    run_id=run_id,
                    ingest_date=fetched_at.date().isoformat(),
                )
            except ValueError as exc:
                raise CompetitionError(f"The census fetched nothing: {outcome.stop_reason}") from exc
        if outcome.failed:
            raise CompetitionError(f"The census stopped early ({outcome.stop_reason}); nothing was kept")

        load_raw(warehouse, raw_dir, (GOOGLE_PLACES_TEXT_SEARCH,))
        _dbt_build(warehouse, scratch)
        report = load_report_data(warehouse)
        with duckdb.connect(str(warehouse), read_only=True) as con:
            competitors = _rows(con, "select * from marts.dim_competitors")
            direct = _rows(con, "select * from marts.mart_direct_competition order by weighted_rank")

    if not offline:
        registry.update(
            settings.data_dir / "registry" / "google_place_ids.csv",
            (str(c["place_id"]) for c in competitors),
            fetched_at.date(),
        )
    return CompetitionRun(
        report=report,
        competitors=competitors,
        direct=direct,
        requests_used=budget.used,
        stop_reason=outcome.stop_reason,
        fetched_at=fetched_at,
        is_fixture=offline,
    )
