"""Google Business Profile extraction: windows, parsing, privacy of reviews and the offline pipeline."""

import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
from typer.testing import CliRunner

from lumen.cli import GOOGLE_BUSINESS_FIXTURE, app
from lumen.sources import google_business

LOC = "locations/1"


def test_windows_end_yesterday_and_this_month() -> None:
    assert google_business.days_to_fetch(date(2026, 12, 21), 3) == (date(2026, 12, 18), date(2026, 12, 20))
    assert google_business.months_to_fetch(date(2027, 1, 15), 3) == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


def test_daily_counts_a_missing_value_as_zero() -> None:
    doc = {
        "multiDailyMetricTimeSeries": [
            {
                "dailyMetricTimeSeries": [
                    {
                        "dailyMetric": "CALL_CLICKS",
                        "timeSeries": {
                            "datedValues": [
                                {"date": {"year": 2026, "month": 12, "day": 15}, "value": "2"},
                                {"date": {"year": 2026, "month": 12, "day": 16}},
                            ]
                        },
                    }
                ]
            }
        ]
    }
    rows = list(
        google_business.fetch_daily(lambda url, params: doc, LOC, date(2026, 12, 15), date(2026, 12, 16))
    )
    assert [(r["day"], r["value"]) for r in rows] == [("2026-12-15", 2), ("2026-12-16", 0)]


def test_keywords_mark_rare_terms_and_follow_pages() -> None:
    pages = [
        {
            "searchKeywordsCounts": [{"searchKeyword": "a", "insightsValue": {"value": "27"}}],
            "nextPageToken": "p2",
        },
        {"searchKeywordsCounts": [{"searchKeyword": "b", "insightsValue": {"threshold": "15"}}]},
    ]
    seen: list[str] = []

    def call(url: str, params: Mapping[str, Any]) -> Any:
        seen.append(str(params.get("pageToken", "")))
        return pages[len(seen) - 1]

    rows = list(google_business.fetch_keywords(call, LOC, date(2026, 11, 1)))
    assert seen == ["", "p2"]
    assert [(r["keyword"], r["impressions"], r["below_threshold"]) for r in rows] == [
        ("a", 27, False),
        ("b", 15, True),
    ]


def test_reviews_keep_only_stars_and_dates() -> None:
    review = {
        "name": f"{LOC}/reviews/x1",
        "starRating": "FOUR",
        "createTime": "2026-12-01T10:00:00Z",
        "reviewer": {"displayName": "Someone"},
        "comment": "Some text",
    }
    rows = list(google_business.fetch_reviews(lambda url, params: {"reviews": [review]}, LOC))
    assert rows == [
        {
            "location": LOC,
            "review_id": "x1",
            "stars": 4,
            "created_at": "2026-12-01T10:00:00Z",
            "updated_at": "2026-12-01T10:00:00Z",
        }
    ]


def test_offline_extract_loads_without_personal_fields(isolated_settings: Path) -> None:
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(
            app, ["google-business", "extract", "--offline", "--days", "10", "--months", "2"]
        )
        assert result.exit_code == 0, result.output
    assert runner.invoke(app, ["warehouse", "load"]).exit_code == 0
    fixture = json.loads(GOOGLE_BUSINESS_FIXTURE.read_text(encoding="utf-8"))
    with duckdb.connect(str(isolated_settings / "warehouse" / "lumen.duckdb")) as con:
        reviews = con.execute(
            "select count(*), count(distinct run_id) from raw.google_business__reviews"
        ).fetchone()
        columns = {r[0] for r in con.execute("describe raw.google_business__reviews").fetchall()}
        keywords = con.execute("select count(*) from raw.google_business__search_keywords").fetchone()
    assert reviews == (2 * len(fixture["reviews"]), 2)
    assert not columns & {"reviewer", "comment"}
    assert keywords == (2 * sum(len(v) for v in fixture["keywords"].values()),)
    raw = "".join(p.read_text(encoding="utf-8") for p in (isolated_settings / "raw").rglob("*.jsonl"))
    assert "Persona ficticia" not in raw
    assert "Texto ficticio" not in raw


def test_missing_token_fails_clearly(isolated_settings: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("LUMEN_GOOGLE_BUSINESS_TOKEN_FILE", str(isolated_settings / "nope.json"))
    from lumen.config import get_settings

    get_settings.cache_clear()
    result = CliRunner().invoke(app, ["google-business", "extract"])
    assert result.exit_code == 2
