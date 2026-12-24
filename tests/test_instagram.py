"""Instagram extraction: day windows, parsing, privacy (counts only) and the offline pipeline."""

import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import httpx
from typer.testing import CliRunner

from lumen.cli import INSTAGRAM_FIXTURE, app
from lumen.sources import instagram

ACC = "1"


def test_days_end_yesterday() -> None:
    assert instagram.days_to_fetch(date(2026, 12, 24), 2) == [date(2026, 12, 22), date(2026, 12, 23)]


def test_day_reads_bogota_bounds_and_follows() -> None:
    seen: list[Mapping[str, Any]] = []

    def call(url: str, params: Mapping[str, Any]) -> Any:
        seen.append(params)
        if params["metric"] == "follows_and_unfollows":
            results = [{"dimension_values": ["FOLLOWER"], "value": 3}]
            return {"data": [{"total_value": {"breakdowns": [{"results": results}]}}]}
        return {
            "data": [{"name": "reach", "total_value": {"value": 7}}, {"name": "views", "total_value": {}}]
        }

    rows = list(instagram.fetch_day(call, ACC, date(2026, 12, 23)))
    # 2026-12-23 00:00 in Bogotá is 05:00 UTC.
    assert seen[0]["since"] == 1798002000 and seen[0]["until"] - seen[0]["since"] == 86400
    assert {(r["metric"], r["value"]) for r in rows} == {
        ("reach", 7),
        ("views", 0),
        ("follows", 3),
        ("unfollows", 0),
    }


def test_posts_follow_pages_and_survive_missing_insights() -> None:
    pages = {
        "": {"data": [{"id": "a", "timestamp": "t"}], "paging": {"cursors": {"after": "c2"}, "next": "x"}},
        "c2": {"data": [{"id": "b", "timestamp": "t"}], "paging": {"cursors": {"after": "c3"}}},
    }

    def call(url: str, params: Mapping[str, Any]) -> Any:
        if url == f"{ACC}/media":
            return pages[str(params.get("after", ""))]
        if url == f"{ACC}/stories":
            return {"data": []}
        if url == "b/insights":
            raise httpx.HTTPStatusError("", request=httpx.Request("GET", "x"), response=httpx.Response(400))
        return {"data": [{"name": "reach", "values": [{"value": 5}]}]}

    rows = list(instagram.fetch_posts(call, ACC))
    assert [(r["media_id"], r["reach"]) for r in rows] == [("a", 5), ("b", None)]
    assert "caption" not in rows[0]


def test_offline_extract_loads_counts_only(isolated_settings: Path) -> None:
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(app, ["instagram", "extract", "--offline", "--days", "5"])
        assert result.exit_code == 0, result.output
    assert runner.invoke(app, ["warehouse", "load"]).exit_code == 0
    fixture = json.loads(INSTAGRAM_FIXTURE.read_text(encoding="utf-8"))
    with duckdb.connect(str(isolated_settings / "warehouse" / "lumen.duckdb")) as con:
        daily = con.execute("select count(*) from raw.instagram__account_daily").fetchone()
        posts = con.execute(
            "select count(*), count(reach) from raw.instagram__posts"
            " where run_id = (select max(run_id) from raw.instagram__posts)"
        ).fetchone()
        columns = {r[0] for r in con.execute("describe raw.instagram__posts").fetchall()}
    assert daily == (2 * 5 * 12,)
    total = len(fixture["posts"]) + len(fixture["stories"])
    assert posts == (total, len(fixture["insights"]))
    assert "caption" not in columns


def test_missing_token_fails_clearly(isolated_settings: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("LUMEN_INSTAGRAM_TOKEN_FILE", str(isolated_settings / "nope.txt"))
    from lumen.config import get_settings

    get_settings.cache_clear()
    result = CliRunner().invoke(app, ["instagram", "extract"])
    assert result.exit_code == 2
