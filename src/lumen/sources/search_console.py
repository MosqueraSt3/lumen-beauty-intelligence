"""Google Search Console: how often the studio shows up in Google, for which searches (ADR 0010).

Reads every property the authorised account can see: the website (``sc-domain:``) and the creator profiles
(Instagram, TikTok) that Search Console now reports on. Only aggregates per day are kept: clicks,
impressions and average position, in total and per search query and page. Google already leaves out rare
queries that could identify someone.

Access is the owner's Google account through OAuth (a desktop client and a refresh token in ``secrets/``),
read-only scope. Tokens are refreshed here with plain HTTP, no Google client library.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
API = "https://www.googleapis.com/webmasters/v3"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - an endpoint, not a secret
# total: one row per day; query and page: one row per day and search or page.
DIMENSIONS = ("total", "query", "page")
ROW_LIMIT = 25_000

# (method, path relative to the API, JSON body or None) -> JSON
Caller = Callable[[str, str, Mapping[str, Any] | None], Any]


def days_to_fetch(today: date, max_days: int) -> tuple[date, date]:
    """First and last day to read. Search Console fills a day in over about three days, so recent days are
    reread on every run and the newest reading wins in staging."""
    last = today - timedelta(days=1)
    return last - timedelta(days=max_days - 1), last


def fetch(call: Caller, start: date, end: date) -> Iterator[dict[str, Any]]:
    """Rows of (site, day, dimension, value, clicks, impressions, position) for every visible property."""
    for site in call("GET", "/sites", None).get("siteEntry", []):
        site_url = str(site["siteUrl"])
        path = f"/sites/{quote(site_url, safe='')}/searchAnalytics/query"
        for dimension in DIMENSIONS:
            dims = ["date"] if dimension == "total" else ["date", dimension]
            offset = 0
            while True:
                body = {
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "dimensions": dims,
                    "rowLimit": ROW_LIMIT,
                    "startRow": offset,
                    "dataState": "all",
                }
                rows = call("POST", path, body).get("rows", [])
                for row in rows:
                    keys = row["keys"]
                    yield {
                        "site": site_url,
                        "day": keys[0],
                        "dimension": dimension,
                        "value": keys[1] if dimension != "total" else None,
                        "clicks": int(row.get("clicks", 0)),
                        "impressions": int(row.get("impressions", 0)),
                        "position": float(row.get("position", 0.0)),
                    }
                if len(rows) < ROW_LIMIT:
                    break
                offset += ROW_LIMIT


def access_token(client_file: Path, token_file: Path, http: httpx.Client) -> str:
    """A fresh access token from the stored refresh token. Never logged."""
    client = json.loads(client_file.read_text(encoding="utf-8"))
    client = client.get("installed") or client.get("web") or client
    token = json.loads(token_file.read_text(encoding="utf-8"))
    response = http.post(
        TOKEN_URL,
        data={
            "client_id": client["client_id"],
            "client_secret": client["client_secret"],
            "refresh_token": token["refresh_token"],
            "grant_type": "refresh_token",
        },
    )
    response.raise_for_status()
    return str(response.json()["access_token"])


def oauth_caller(client_file: Path, token_file: Path, timeout: float) -> Iterator[Caller]:
    """A caller authorised with the owner's token. A generator, so the HTTP client is closed after use."""
    with httpx.Client(timeout=timeout, headers={"User-Agent": "lumen"}) as http:
        headers = {"Authorization": f"Bearer {access_token(client_file, token_file, http)}"}

        def call(method: str, path: str, body: Mapping[str, Any] | None) -> Any:
            response = http.request(method, API + path, json=body, headers=headers)
            response.raise_for_status()
            return response.json()

        yield call


def fixture_caller(path: Path) -> Caller:
    """Serve fictional properties from a JSON fixture: ``{"sites": {"<site>": {"<dimension>": [rows]}}}``."""
    doc = json.loads(path.read_text(encoding="utf-8"))

    def call(method: str, api_path: str, body: Mapping[str, Any] | None) -> Any:
        if api_path == "/sites":
            return {"siteEntry": [{"siteUrl": site} for site in doc["sites"]]}
        for site, by_dimension in doc["sites"].items():
            if api_path.startswith(f"/sites/{quote(site, safe='')}/") and body is not None:
                dims = body["dimensions"]
                rows = by_dimension["total" if len(dims) == 1 else dims[1]]
                return {"rows": rows if body["startRow"] == 0 else []}
        return {}

    return call
