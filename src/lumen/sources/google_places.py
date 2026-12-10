"""Client for the Google Places API (New) Text Search, used to build a census of competitors.

Only the official API is used (no scraping). Every call goes through a ``RequestBudget``, so a run can
never exceed its number of billable requests, and a ``RateLimiter``, so it stays under the project's
per-minute quota instead of hitting it.

Docs: https://developers.google.com/maps/documentation/places/web-service/text-search
"""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from lumen.geo import Tile, subdivide

logger = logging.getLogger(__name__)

SEARCH_TEXT_URL = "https://places.googleapis.com/v1/places:searchText"
MAX_PAGES_PER_QUERY = 3  # the API returns at most 60 results (3 pages of 20)
PAGE_SIZE = 20
MAX_RESULTS_PER_QUERY = MAX_PAGES_PER_QUERY * PAGE_SIZE

# Only the fields we use. The field mask decides the billing tier, so keep it minimal:
# rating and userRatingCount move the call to the "Enterprise" Text Search tier. Phone numbers
# and reviews are left out on purpose (data minimisation; reviews come in a later phase).
FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.location",
        "places.types",
        "places.primaryType",
        "places.businessStatus",
        "places.googleMapsUri",
        "places.websiteUri",
        "places.rating",
        "places.userRatingCount",
        "nextPageToken",
    ]
)


class BudgetExceededError(RuntimeError):
    """Raised before a request that would go over the run's request budget."""


class RequestBudget:
    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self.limit = limit
        self.used = 0

    @property
    def remaining(self) -> int:
        return self.limit - self.used

    def spend(self) -> None:
        if self.used >= self.limit:
            raise BudgetExceededError(f"Request budget of {self.limit} exhausted")
        self.used += 1


class RateLimiter:
    """Sliding one-minute window: blocks before a call that would exceed ``max_per_minute``."""

    WINDOW_SECONDS = 60.0

    def __init__(
        self,
        max_per_minute: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_per_minute < 1:
            raise ValueError("max_per_minute must be at least 1")
        self.max_per_minute = max_per_minute
        self._clock = clock
        self._sleep = sleep
        self._calls: deque[float] = deque()

    def acquire(self) -> None:
        now = self._clock()
        while self._calls and now - self._calls[0] >= self.WINDOW_SECONDS:
            self._calls.popleft()
        if len(self._calls) >= self.max_per_minute:
            wait = self.WINDOW_SECONDS - (now - self._calls[0])
            logger.debug("Rate limit reached; waiting %.1fs", wait)
            self._sleep(wait)
            self._calls.popleft()
        self._calls.append(self._clock())


@dataclass(slots=True)
class CensusOutcome:
    """How a census run ended. ``failed`` means an API error stopped it before covering everything."""

    stop_reason: str | None = None
    failed: bool = False


_MAX_RETRY_AFTER_SECONDS = 120.0
_backoff = wait_exponential_jitter(multiplier=2, max=60)


def _wait(retry_state: RetryCallState) -> float:
    """Honour the server's Retry-After on 429/503; otherwise back off exponentially with jitter."""
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    if isinstance(exc, httpx.HTTPStatusError):
        header = exc.response.headers.get("Retry-After", "")
        if header.isdigit():
            return min(float(header), _MAX_RETRY_AFTER_SECONDS)
    return float(_backoff(retry_state))


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return False


@dataclass(frozen=True, slots=True)
class SearchPage:
    """One raw API response page plus the context needed to trace it."""

    query: str
    tile_id: str
    page: int
    fetched_at: datetime
    response: dict[str, Any]

    @property
    def next_page_token(self) -> str | None:
        token = self.response.get("nextPageToken")
        return str(token) if token else None

    @property
    def place_count(self) -> int:
        return len(self.response.get("places", []))


class PlacesClient:
    def __init__(
        self,
        http: httpx.Client,
        api_key: str,
        budget: RequestBudget,
        limiter: RateLimiter | None = None,
    ) -> None:
        self._http = http
        self._api_key = api_key
        self.budget = budget
        self._limiter = limiter

    @retry(
        retry=retry_if_exception(_is_retryable),
        wait=_wait,
        stop=stop_after_attempt(5),
        reraise=True,
    )
    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        # Retries spend budget too: a retried call can still be billed.
        self.budget.spend()
        if self._limiter is not None:
            self._limiter.acquire()
        response = self._http.post(
            SEARCH_TEXT_URL,
            json=body,
            headers={"X-Goog-Api-Key": self._api_key, "X-Goog-FieldMask": FIELD_MASK},
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        return payload

    def search_text(
        self,
        query: str,
        tile: Tile,
        *,
        language_code: str = "es",
        region_code: str = "CO",
    ) -> Iterator[SearchPage]:
        """Yield every result page for ``query`` restricted to ``tile`` (up to 3 pages)."""
        token: str | None = None
        for page in range(1, MAX_PAGES_PER_QUERY + 1):
            body: dict[str, Any] = {
                "textQuery": query,
                "languageCode": language_code,
                "regionCode": region_code,
                "pageSize": PAGE_SIZE,
                "locationRestriction": {"rectangle": tile.box.to_places_rectangle()},
            }
            if token:
                body["pageToken"] = token
            result = SearchPage(
                query=query,
                tile_id=tile.tile_id,
                page=page,
                fetched_at=datetime.now(UTC),
                response=self._post(body),
            )
            yield result
            token = result.next_page_token
            if not token:
                return


def run_census(
    client: PlacesClient,
    queries: Sequence[str],
    tiles: Sequence[Tile],
    *,
    max_depth: int = 0,
    outcome: CensusOutcome | None = None,
) -> Iterator[SearchPage]:
    """Sweep every query over every tile.

    It stops early, without raising, when the budget runs out or an API error survives the retries, so
    the caller can still save every page fetched so far. ``outcome`` records why it stopped.

    When a query fills the API's 60-result cap in a tile, places are probably missing there, so that
    query is repeated on the tile's 4 children, down to ``max_depth`` levels. Dense areas get more
    detail and the rest of the city costs nothing extra.
    """
    outcome = outcome if outcome is not None else CensusOutcome()
    try:
        for tile in tiles:
            for query in queries:
                yield from _search_adaptive(client, query, tile, depth=0, max_depth=max_depth)
    except BudgetExceededError:
        outcome.stop_reason = f"request budget of {client.budget.limit} exhausted"
        logger.warning("Stopping the census early: %s", outcome.stop_reason)
    except httpx.HTTPError as exc:
        outcome.stop_reason = f"API error after retries: {exc}"
        outcome.failed = True
        logger.exception("Stopping the census early: %s", outcome.stop_reason)


def _search_adaptive(
    client: PlacesClient, query: str, tile: Tile, *, depth: int, max_depth: int
) -> Iterator[SearchPage]:
    results = 0
    for page in client.search_text(query, tile):
        results += page.place_count
        yield page
    if results >= MAX_RESULTS_PER_QUERY:
        if depth >= max_depth:
            logger.warning(
                "Tile %s hit the %s-result cap for %r at max depth; some places may be missing",
                tile.tile_id,
                MAX_RESULTS_PER_QUERY,
                query,
            )
            return
        logger.info("Tile %s is saturated for %r; splitting it in 4", tile.tile_id, query)
        for child in subdivide(tile):
            yield from _search_adaptive(client, query, child, depth=depth + 1, max_depth=max_depth)
