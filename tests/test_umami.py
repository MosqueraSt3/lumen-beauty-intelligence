"""Umami extraction: day bounds, which days are read, the share link and the offline pipeline."""

import json
from datetime import date
from pathlib import Path

import duckdb
import pytest
from typer.testing import CliRunner

from lumen.cli import UMAMI_FIXTURE, app
from lumen.sources import umami


def test_share_id_accepts_only_share_links() -> None:
    assert umami.share_id("https://cloud.umami.is/share/Ab12Cd34/") == "Ab12Cd34"
    with pytest.raises(ValueError):
        umami.share_id("https://cloud.umami.is/websites/Ab12Cd34")
    with pytest.raises(ValueError):
        umami.share_id("https://cloud.umami.is/share/../api")


def test_day_bounds_are_the_bogota_day() -> None:
    bounds = umami.day_bounds(date(2026, 12, 20))
    # 2026-12-20 00:00 in Bogotá is 05:00 UTC
    assert bounds["startAt"] == 1797742800000
    assert bounds["endAt"] - bounds["startAt"] == 86_400_000 - 1


def test_days_to_fetch_are_complete_and_capped() -> None:
    today = date(2026, 12, 21)
    assert umami.days_to_fetch(date(2026, 12, 20), today, 90) == [date(2026, 12, 20)]
    assert umami.days_to_fetch(date(2026, 12, 21), today, 90) == []
    assert umami.days_to_fetch(date(2026, 1, 1), today, 3) == [
        date(2026, 12, 18),
        date(2026, 12, 19),
        date(2026, 12, 20),
    ]


def test_utm_only_drops_click_ids() -> None:
    assert umami.utm_only("fbclid=IwAR123&utm_source=instagram") == "utm_source=instagram"
    assert umami.utm_only("?utm_medium=bio&utm_source=tiktok") == "utm_medium=bio&utm_source=tiktok"
    assert umami.utm_only("fbclid=IwAR123") is None
    assert umami.utm_only(None) is None


def test_fetch_days_keeps_only_aggregates() -> None:
    get = umami.fixture_getter(UMAMI_FIXTURE)
    (day,) = umami.fetch_days(get, [date(2026, 12, 3)])
    assert set(day.stats) == set(umami.STATS)
    assert {m["metric"] for m in day.metrics} <= set(umami.METRICS)
    assert all(set(m) == {"metric", "name", "count"} for m in day.metrics)
    (with_click_id,) = umami.fetch_days(get, [date(2026, 12, 2)])
    assert not any("fbclid" in str(m["name"]) for m in with_click_id.metrics)


def test_offline_extract_loads_twice_without_duplicates(isolated_settings: Path) -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["umami", "extract", "--offline"]).exit_code == 0
    # A second run rereads the same days: staging must still give one row per day.
    assert runner.invoke(app, ["umami", "extract", "--offline"]).exit_code == 0
    assert runner.invoke(app, ["warehouse", "load"]).exit_code == 0
    fixture = json.loads(UMAMI_FIXTURE.read_text(encoding="utf-8"))["days"]
    with duckdb.connect(str(isolated_settings / "warehouse" / "lumen.duckdb")) as con:
        row = con.execute(
            "select count(*), count(distinct day), sum(visits) from raw.umami__daily_stats"
        ).fetchone()
    assert row is not None
    assert row[0] == 2 * len(fixture)
    assert row[1] == len(fixture)
    assert row[2] == 2 * sum(d["stats"]["visits"] for d in fixture.values())
