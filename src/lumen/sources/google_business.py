"""Google Business Profile: how the studio is seen on Google Maps and Search, and its reviews (ADR 0010).

Three readings per location the authorised account manages:

- daily metrics: views on Maps and Search (phone and computer), calls, direction requests, website clicks,
  chats and bookings started from the profile;
- monthly searches: the search terms that showed the profile, with how often. Google gives a lower bound
  (``threshold``) instead of a number for rare terms;
- reviews: only id, stars and dates. The reviewer and the text are never read into Lumen.

Access is the studio's Google account through OAuth (scope ``business.manage``, the only one Google offers;
Lumen only reads). Its refresh token lives in ``secrets/google-business-token.json``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx

from lumen.sources.search_console import access_token

SCOPE = "https://www.googleapis.com/auth/business.manage"
ACCOUNTS = "https://mybusinessaccountmanagement.googleapis.com/v1/accounts"
INFORMATION = "https://mybusinessbusinessinformation.googleapis.com/v1"
PERFORMANCE = "https://businessprofileperformance.googleapis.com/v1"
REVIEWS = "https://businessprofilereviews.googleapis.com/v1alpha"
DAILY_METRICS = (
    "BUSINESS_IMPRESSIONS_DESKTOP_MAPS",
    "BUSINESS_IMPRESSIONS_DESKTOP_SEARCH",
    "BUSINESS_IMPRESSIONS_MOBILE_MAPS",
    "BUSINESS_IMPRESSIONS_MOBILE_SEARCH",
    "CALL_CLICKS",
    "BUSINESS_DIRECTION_REQUESTS",
    "WEBSITE_CLICKS",
    "BUSINESS_CONVERSATIONS",
    "BUSINESS_BOOKINGS",
)
# The Performance API keeps about 18 months.
MAX_DAYS = 540
STARS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}

# (url, query parameters) -> JSON
Caller = Callable[[str, Mapping[str, Any]], Any]


def days_to_fetch(today: date, max_days: int) -> tuple[date, date]:
    """First and last day to read. Google fills recent days in late, so they are reread on every run and
    the newest reading wins in staging."""
    last = today - timedelta(days=1)
    return last - timedelta(days=max_days - 1), last


def months_to_fetch(today: date, months: int) -> list[date]:
    """First day of each month to read, oldest first, ending with the current month."""
    first = today.replace(day=1)
    out = [first]
    for _ in range(months - 1):
        first = (first - timedelta(days=1)).replace(day=1)
        out.append(first)
    return out[::-1]


def locations(call: Caller) -> list[str]:
    """Names (``locations/<id>``) of every location the account manages."""
    names: list[str] = []
    for account in call(ACCOUNTS, {}).get("accounts", []):
        token = ""
        while True:
            params: dict[str, Any] = {"readMask": "name", "pageSize": 100}
            if token:
                params["pageToken"] = token
            page = call(f"{INFORMATION}/{account['name']}/locations", params)
            names += [str(loc["name"]) for loc in page.get("locations", [])]
            token = page.get("nextPageToken", "")
            if not token:
                break
    return names


def _range(prefix: str, start: date, end: date) -> dict[str, int]:
    return {
        f"{prefix}.startDate.year": start.year,
        f"{prefix}.startDate.month": start.month,
        f"{prefix}.startDate.day": start.day,
        f"{prefix}.endDate.year": end.year,
        f"{prefix}.endDate.month": end.month,
        f"{prefix}.endDate.day": end.day,
    }


def fetch_daily(call: Caller, location: str, start: date, end: date) -> Iterator[dict[str, Any]]:
    """Rows of (location, day, metric, value). A day Google leaves without a value counts as 0."""
    params = {"dailyMetrics": list(DAILY_METRICS), **_range("dailyRange", start, end)}
    doc = call(f"{PERFORMANCE}/{location}:fetchMultiDailyMetricsTimeSeries", params)
    for multi in doc.get("multiDailyMetricTimeSeries", []):
        for series in multi.get("dailyMetricTimeSeries", []):
            for point in series.get("timeSeries", {}).get("datedValues", []):
                d = point["date"]
                yield {
                    "location": location,
                    "day": date(d["year"], d["month"], d["day"]).isoformat(),
                    "metric": series["dailyMetric"],
                    "value": int(point.get("value", 0)),
                }


def fetch_keywords(call: Caller, location: str, month: date) -> Iterator[dict[str, Any]]:
    """Search terms that showed the profile in one month. Rare terms come with only a lower bound."""
    token = ""
    while True:
        params: dict[str, Any] = {
            "monthlyRange.startMonth.year": month.year,
            "monthlyRange.startMonth.month": month.month,
            "monthlyRange.endMonth.year": month.year,
            "monthlyRange.endMonth.month": month.month,
            "pageSize": 100,
        }
        if token:
            params["pageToken"] = token
        page = call(f"{PERFORMANCE}/{location}/searchkeywords/impressions/monthly", params)
        for row in page.get("searchKeywordsCounts", []):
            value = row.get("insightsValue", {})
            exact = "value" in value
            yield {
                "location": location,
                "month": month.isoformat(),
                "keyword": str(row["searchKeyword"]),
                "impressions": int(value["value"] if exact else value.get("threshold", 0)),
                "below_threshold": not exact,
            }
        token = page.get("nextPageToken", "")
        if not token:
            break


def _stars(value: Any) -> int:
    return int(value) if isinstance(value, int) or str(value).isdigit() else STARS[str(value)]


def fetch_reviews(call: Caller, location: str) -> Iterator[dict[str, Any]]:
    """Every review as id, stars and dates. The reviewer and the comment are dropped here, on purpose."""
    token = ""
    while True:
        params: dict[str, Any] = {"pageSize": 50}
        if token:
            params["pageToken"] = token
        page = call(f"{REVIEWS}/{location}/reviews", params)
        for review in page.get("reviews", []):
            yield {
                "location": location,
                "review_id": str(review.get("reviewId") or review["name"].rsplit("/", 1)[-1]),
                "stars": _stars(review["starRating"]),
                "created_at": review["createTime"],
                "updated_at": review.get("updateTime", review["createTime"]),
            }
        token = page.get("nextPageToken", "")
        if not token:
            break


def oauth_caller(client_file: Path, token_file: Path, timeout: float) -> Iterator[Caller]:
    """A caller authorised with the studio's token. A generator, so the HTTP client is closed after use."""
    with httpx.Client(timeout=timeout, headers={"User-Agent": "lumen"}) as http:
        headers = {"Authorization": f"Bearer {access_token(client_file, token_file, http)}"}

        def call(url: str, params: Mapping[str, Any]) -> Any:
            response = http.get(url, params=dict(params), headers=headers)
            response.raise_for_status()
            return response.json()

        yield call


def fixture_caller(path: Path) -> Caller:
    """Serve a fictional location from a JSON fixture shaped like the API answers."""
    doc = json.loads(path.read_text(encoding="utf-8"))

    def call(url: str, params: Mapping[str, Any]) -> Any:
        if url == ACCOUNTS:
            return {"accounts": [{"name": "accounts/1"}]}
        if url.endswith("/locations"):
            return {"locations": [{"name": doc["location"]}]}
        if url.endswith(":fetchMultiDailyMetricsTimeSeries"):
            return doc["daily"]
        if "/searchkeywords/" in url:
            key = f"{params['monthlyRange.startMonth.year']}-{params['monthlyRange.startMonth.month']:02d}"
            return {"searchKeywordsCounts": doc["keywords"].get(key, [])}
        if url.endswith("/reviews"):
            return {"reviews": doc["reviews"], "totalSize": len(doc["reviews"])}
        return {}

    return call
