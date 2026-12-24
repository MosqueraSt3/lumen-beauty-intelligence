"""Search Console extraction: day window, pagination, token refresh and the offline pipeline."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import httpx
from typer.testing import CliRunner

from lumen.cli import SEARCH_CONSOLE_FIXTURE, app
from lumen.sources import search_console


def test_days_to_fetch_ends_yesterday() -> None:
    assert search_console.days_to_fetch(date(2026, 12, 21), 3) == (date(2026, 12, 18), date(2026, 12, 20))


def test_fetch_pages_until_a_short_page(monkeypatch: Any) -> None:
    monkeypatch.setattr(search_console, "ROW_LIMIT", 2)
    calls: list[int] = []

    def call(method: str, path: str, body: Any) -> Any:
        if path == "/sites":
            return {"siteEntry": [{"siteUrl": "sc-domain:example.test"}]}
        calls.append(body["startRow"])
        row = {"keys": ["2026-12-01", "x"], "clicks": 1, "impressions": 2, "position": 3.0}
        return {"rows": [row, row] if body["startRow"] < 4 else [row]}

    rows = list(search_console.fetch(call, date(2026, 12, 1), date(2026, 12, 1)))
    assert calls == [0, 2, 4] * len(search_console.DIMENSIONS)
    assert len(rows) == 5 * len(search_console.DIMENSIONS)
    assert {r["dimension"] for r in rows} == set(search_console.DIMENSIONS)
    assert all(r["value"] is None for r in rows if r["dimension"] == "total")


def test_access_token_uses_the_refresh_token(tmp_path: Path) -> None:
    (tmp_path / "client.json").write_text(
        json.dumps({"installed": {"client_id": "id", "client_secret": "s"}})
    )
    (tmp_path / "token.json").write_text(json.dumps({"refresh_token": "r"}))
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(dict(x.split("=") for x in request.content.decode().split("&")))
        return httpx.Response(200, json={"access_token": "fresh"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        token = search_console.access_token(tmp_path / "client.json", tmp_path / "token.json", http)
    assert token == "fresh"
    assert seen == {
        "client_id": "id",
        "client_secret": "s",
        "refresh_token": "r",
        "grant_type": "refresh_token",
    }


def test_offline_extract_twice_without_duplicates(isolated_settings: Path) -> None:
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(app, ["search-console", "extract", "--offline", "--days", "10"])
        assert result.exit_code == 0, result.output
    assert runner.invoke(app, ["warehouse", "load"]).exit_code == 0
    sites = json.loads(SEARCH_CONSOLE_FIXTURE.read_text(encoding="utf-8"))["sites"]
    expected = sum(len(rows) for by_dim in sites.values() for rows in by_dim.values())
    with duckdb.connect(str(isolated_settings / "warehouse" / "lumen.duckdb")) as con:
        row = con.execute("select count(*), count(distinct run_id) from raw.search_console__daily").fetchone()
    assert row == (2 * expected, 2)


def test_missing_oauth_files_fail_clearly(isolated_settings: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("LUMEN_GOOGLE_OAUTH_TOKEN_FILE", str(isolated_settings / "nope.json"))
    from lumen.config import get_settings

    get_settings.cache_clear()
    result = CliRunner().invoke(app, ["search-console", "extract"])
    assert result.exit_code == 2
