"""Umami Cloud stats of the landing page, read through its public share link (ADR 0010).

The free plan has no API key, but a share link gives a read-only token for the same numbers the shared page
shows. Only daily aggregates are kept: visits, where they came from and button clicks. Umami never exposes
who a visitor is, and the per-session endpoints are not called.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

import httpx

BOGOTA = ZoneInfo("America/Bogota")
# Breakdowns kept per day. path: which page; referrer: which site sent the visit; event: tracked clicks
# (WhatsApp, Linktree, tabs); query: the profile links' UTMs (only utm_* labels are kept).
METRICS = ("path", "referrer", "event", "query")
STATS = ("pageviews", "visitors", "visits", "bounces", "totaltime")

# (endpoint relative to the website, query params) -> JSON
Getter = Callable[[str, Mapping[str, str | int]], Any]


@dataclass(frozen=True, slots=True)
class DayStats:
    day: date
    stats: dict[str, int]
    metrics: list[dict[str, Any]]


def share_id(share_url: str) -> str:
    """The share link's ID: the last part of ``https://cloud.umami.is/share/<id>``."""
    match = re.fullmatch(r"https://[\w.-]+(?:/[\w-]+)*/share/([A-Za-z0-9]+)/?", share_url.strip())
    if match is None:
        raise ValueError("Not an Umami share link (https://…/share/<id>)")
    return match.group(1)


def utm_only(query: str | None) -> str | None:
    """Keep only the ``utm_*`` labels of a query string, sorted. Click IDs (fbclid, gclid…) are dropped:
    they identify one click on one ad or post."""
    if not query:
        return None
    pairs = sorted(
        f"{key}={value[0]}"
        for key, value in parse_qs(query.lstrip("?")).items()
        if key.startswith("utm_") and value and value[0]
    )
    return "&".join(pairs) or None


def day_bounds(day: date) -> dict[str, int]:
    """Start and end of a Bogotá day, in epoch milliseconds, as Umami expects."""
    start = datetime.combine(day, time.min, tzinfo=BOGOTA)
    end = start + timedelta(days=1)
    return {"startAt": int(start.timestamp() * 1000), "endAt": int(end.timestamp() * 1000) - 1}


def days_to_fetch(first_tracked: date, today: date, max_days: int) -> list[date]:
    """Complete days only (yesterday back), at most ``max_days``, never before tracking started."""
    last = today - timedelta(days=1)
    first = max(first_tracked, last - timedelta(days=max_days - 1))
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def fetch_days(get: Getter, days: list[date]) -> Iterator[DayStats]:
    for day in days:
        bounds = day_bounds(day)
        raw = get("stats", bounds)
        stats = {name: int(raw.get(name) or 0) for name in STATS}
        metrics: list[dict[str, Any]] = []
        for metric in METRICS:
            counts: dict[str | None, int] = {}
            for row in get("metrics", {**bounds, "type": metric, "limit": 100}):
                name = None if row.get("x") is None else str(row["x"])
                if metric == "query":
                    name = utm_only(name)
                    if name is None:
                        continue
                counts[name] = counts.get(name, 0) + int(row["y"])
            metrics += [{"metric": metric, "name": name, "count": count} for name, count in counts.items()]
        yield DayStats(day=day, stats=stats, metrics=metrics)


def first_tracked_day(get: Getter) -> date | None:
    """First day with data, in Bogotá. None when the site has none yet."""
    start = get("daterange", {}).get("startDate")
    if not start:
        return None
    return datetime.fromisoformat(str(start).replace("Z", "+00:00")).astimezone(BOGOTA).date()


def share_getter(share_url: str, api_url: str, timeout: float) -> Iterator[Getter]:
    """A getter authorised by the share link's token. A generator, so the HTTP client is closed after use."""
    with httpx.Client(base_url=api_url, timeout=timeout, headers={"User-Agent": "lumen"}) as client:
        share = client.get(f"/api/share/{share_id(share_url)}")
        share.raise_for_status()
        body = share.json()
        headers = {"x-umami-share-token": body["token"], "x-umami-share-context": "1"}
        website = body["websiteId"]

        def get(endpoint: str, params: Mapping[str, str | int]) -> Any:
            response = client.get(f"/api/websites/{website}/{endpoint}", params=dict(params), headers=headers)
            response.raise_for_status()
            return response.json()

        yield get


def fixture_getter(path: Path) -> Getter:
    """Serve a fictional site from a JSON fixture: ``{"first_day": ..., "days": {"<date>": {...}}}``."""
    doc = json.loads(path.read_text(encoding="utf-8"))

    def get(endpoint: str, params: Mapping[str, str | int]) -> Any:
        if endpoint == "daterange":
            return {"startDate": f"{doc['first_day']}T12:00:00Z"}
        start = datetime.fromtimestamp(int(params["startAt"]) / 1000, tz=UTC).astimezone(BOGOTA).date()
        today = doc["days"].get(start.isoformat(), {})
        if endpoint == "stats":
            return today.get("stats", {})
        return [{"x": name, "y": count} for name, count in today.get(str(params["type"]), {}).items()]

    return get
