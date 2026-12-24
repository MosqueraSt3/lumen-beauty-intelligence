"""Instagram: reach of the studio's professional account and of each post (ADR 0010).

Four readings of the one account the token can see:

- daily account metrics: reach, views, profile visits, website clicks, accounts engaged, interactions,
  likes, comments, saves, shares, follows and unfollows. Meta keeps two years;
- profile: followers, accounts followed and number of posts, as seen at the run;
- posts: type, date and link of every post and reel, with its lifetime reach, views and interactions,
  plus the stories still live at the run (they last 24 hours);
- follower demographics: how many followers per age range, gender, city and country.

Only counts are read. Who follows, comments, likes or writes is never asked for, and captions are not
kept. Access is a system-user token of the studio's Meta app (Instagram API with Unified Login,
permissions ``instagram_basic`` and ``instagram_manage_insights``). It does not expire and lives in
``secrets/instagram-token.txt``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

GRAPH = "https://graph.facebook.com/v23.0"
BOGOTA = ZoneInfo("America/Bogota")
DAILY_METRICS = (
    "reach",
    "views",
    "profile_views",
    "website_clicks",
    "accounts_engaged",
    "total_interactions",
    "likes",
    "comments",
    "saves",
    "shares",
)
# follows_and_unfollows needs a breakdown; its two values are stored as these metrics.
FOLLOW_TYPES = {"FOLLOWER": "follows", "NON_FOLLOWER": "unfollows"}
POST_METRICS = ("reach", "views", "likes", "comments", "saved", "shares", "total_interactions")
STORY_METRICS = ("reach", "views", "shares", "total_interactions", "replies")
METRIC_COLUMNS = tuple(dict.fromkeys(POST_METRICS + STORY_METRICS))
DEMOGRAPHICS = ("age", "gender", "city", "country")
# Meta answers "Metrics data is available for the last 2 years".
MAX_DAYS = 729

ATTEMPTS = 3

# (path under the Graph API, query parameters) -> JSON
Caller = Callable[[str, Mapping[str, Any]], Any]


def days_to_fetch(today: date, days: int) -> list[date]:
    """Days to read, oldest first, ending yesterday. Meta fills recent days in late, so they are reread
    on every run and the newest reading wins in staging."""
    return [today - timedelta(days=n) for n in range(days, 0, -1)]


def _bounds(day: date) -> dict[str, int]:
    start = datetime(day.year, day.month, day.day, tzinfo=BOGOTA)
    return {"since": int(start.timestamp()), "until": int((start + timedelta(days=1)).timestamp())}


def account_id(call: Caller) -> str:
    """Id of the Instagram account the token was given (the first one, if ever more)."""
    accounts = call("me/assigned_instagram_accounts", {}).get("data", [])
    if accounts:
        return str(accounts[0]["id"])
    raise LookupError("The token has no Instagram account assigned (see docs/adr/0010).")


def fetch_profile(call: Caller, account: str) -> dict[str, Any]:
    doc = call(account, {"fields": "username,followers_count,follows_count,media_count"})
    return {
        "account_id": account,
        "username": str(doc.get("username", "")),
        "followers": int(doc.get("followers_count", 0)),
        "follows": int(doc.get("follows_count", 0)),
        "posts": int(doc.get("media_count", 0)),
    }


def fetch_day(call: Caller, account: str, day: date) -> Iterator[dict[str, Any]]:
    """Rows of (account, day, metric, value) for one Bogotá day."""
    base = {"period": "day", "metric_type": "total_value", **_bounds(day)}
    doc = call(f"{account}/insights", {**base, "metric": ",".join(DAILY_METRICS)})
    for item in doc.get("data", []):
        yield _daily(account, day, str(item["name"]), item.get("total_value", {}).get("value", 0))
    doc = call(f"{account}/insights", {**base, "metric": "follows_and_unfollows", "breakdown": "follow_type"})
    found = dict.fromkeys(FOLLOW_TYPES.values(), 0)
    for item in doc.get("data", []):
        for breakdown in item.get("total_value", {}).get("breakdowns", []):
            for result in breakdown.get("results", []):
                name = FOLLOW_TYPES.get(str(result["dimension_values"][0]))
                if name:
                    found[name] = int(result.get("value", 0))
    for name, value in found.items():
        yield _daily(account, day, name, value)


def _daily(account: str, day: date, metric: str, value: Any) -> dict[str, Any]:
    return {"account_id": account, "day": day.isoformat(), "metric": metric, "value": int(value or 0)}


def _pages(call: Caller, path: str, params: Mapping[str, Any]) -> Iterator[dict[str, Any]]:
    after = ""
    while True:
        page = call(path, {**params, **({"after": after} if after else {})})
        yield from page.get("data", [])
        after = (
            page.get("paging", {}).get("cursors", {}).get("after", "")
            if "next" in page.get("paging", {})
            else ""
        )
        if not after:
            break


def _insights(call: Caller, media_id: str, metrics: tuple[str, ...]) -> dict[str, int | None]:
    """Lifetime metrics of one post. A post Meta has no insights for (older than the professional
    account, for example) keeps them empty instead of stopping the run."""
    out: dict[str, int | None] = dict.fromkeys(METRIC_COLUMNS)
    try:
        doc = call(f"{media_id}/insights", {"metric": ",".join(metrics)})
    except httpx.HTTPStatusError:
        return out
    for item in doc.get("data", []):
        values = item.get("values") or [{}]
        out[str(item["name"])] = int(values[0].get("value", 0))
    return out


def fetch_posts(call: Caller, account: str) -> Iterator[dict[str, Any]]:
    """Every post and reel, plus the live stories, with their counts. Captions are not read."""
    fields = "id,media_type,media_product_type,timestamp,permalink"
    for path, metrics in ((f"{account}/media", POST_METRICS), (f"{account}/stories", STORY_METRICS)):
        for media in _pages(call, path, {"fields": fields, "limit": 100}):
            yield {
                "account_id": account,
                "media_id": str(media["id"]),
                "media_type": str(media.get("media_type", "")),
                "product_type": str(media.get("media_product_type", "STORY" if "stories" in path else "")),
                "posted_at": str(media["timestamp"]),
                "permalink": str(media.get("permalink", "")),
                **_insights(call, str(media["id"]), metrics),
            }


def fetch_demographics(call: Caller, account: str) -> Iterator[dict[str, Any]]:
    """Followers per age range, gender, city and country. Meta needs 100 followers to give these."""
    for breakdown in DEMOGRAPHICS:
        params = {
            "metric": "follower_demographics",
            "period": "lifetime",
            "metric_type": "total_value",
            "breakdown": breakdown,
            "timeframe": "this_month",
        }
        doc = call(f"{account}/insights", params)
        for item in doc.get("data", []):
            for block in item.get("total_value", {}).get("breakdowns", []):
                for result in block.get("results", []):
                    yield {
                        "account_id": account,
                        "breakdown": breakdown,
                        "segment": str(result["dimension_values"][0]),
                        "followers": int(result.get("value", 0)),
                    }


def token_caller(token_file: Path, timeout: float) -> Iterator[Caller]:
    """A caller with the system-user token. A generator, so the HTTP client is closed after use."""
    token = token_file.read_text(encoding="utf-8").strip()
    with httpx.Client(timeout=timeout, headers={"User-Agent": "lumen"}) as http:

        def call(path: str, params: Mapping[str, Any]) -> Any:
            # Meta sometimes stalls on one of the many per-day calls of a long reread: try twice more.
            for attempt in range(ATTEMPTS):
                try:
                    response = http.get(f"{GRAPH}/{path}", params={**params, "access_token": token})
                    break
                except httpx.TimeoutException:
                    if attempt == ATTEMPTS - 1:
                        raise
            response.raise_for_status()
            return response.json()

        yield call


def fixture_caller(path: Path) -> Caller:
    """Serve a fictional account from a JSON fixture shaped like the API answers."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    account = doc["account"]

    def call(url: str, params: Mapping[str, Any]) -> Any:
        if url == "me/assigned_instagram_accounts":
            return {"data": [{"id": account}]}
        if url == account:
            return doc["profile"]
        if url == f"{account}/insights":
            if params.get("metric") == "follower_demographics":
                return doc["demographics"].get(str(params["breakdown"]), {"data": []})
            day = datetime.fromtimestamp(int(params["since"]), BOGOTA).date().isoformat()
            if params.get("metric") == "follows_and_unfollows":
                return doc["follows"].get(day, {"data": []})
            return doc["daily"].get(day, {"data": []})
        if url == f"{account}/media":
            return {"data": doc["posts"]}
        if url == f"{account}/stories":
            return {"data": doc["stories"]}
        if url.endswith("/insights"):
            media_id = url.split("/")[0]
            if media_id not in doc["insights"]:
                request = httpx.Request("GET", f"{GRAPH}/{url}")
                raise httpx.HTTPStatusError("no insights", request=request, response=httpx.Response(400))
            return doc["insights"][media_id]
        return {}

    return call
