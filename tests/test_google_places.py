from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest

from lumen.geo import BoundingBox, Tile
from lumen.sources.google_places import (
    FIELD_MASK,
    BudgetExceededError,
    PlacesClient,
    RequestBudget,
    run_census,
)

TILE = Tile("r0c0", BoundingBox(4.39, -75.28, 4.48, -75.12))


def _client(handler: Callable[[httpx.Request], httpx.Response], budget: int = 50) -> PlacesClient:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return PlacesClient(http, api_key="test-key", budget=RequestBudget(budget))


def test_request_carries_key_field_mask_and_area() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"places": [{"id": "p1"}]})

    pages = list(_client(handler).search_text("cejas", TILE))

    assert len(pages) == 1
    request = seen[0]
    assert request.headers["X-Goog-Api-Key"] == "test-key"
    assert request.headers["X-Goog-FieldMask"] == FIELD_MASK
    body = json.loads(request.content)
    assert body["textQuery"] == "cejas"
    assert body["locationRestriction"]["rectangle"] == TILE.box.to_places_rectangle()
    assert "pageToken" not in body


def test_follows_page_tokens_up_to_three_pages() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        page = int(json.loads(request.content).get("pageToken", 0))
        return httpx.Response(200, json={"places": [{"id": f"p{page}"}], "nextPageToken": str(page + 1)})

    pages = list(_client(handler).search_text("cejas", TILE))

    assert [p.page for p in pages] == [1, 2, 3]


def test_retries_rate_limits_and_counts_every_attempt() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429)
        return httpx.Response(200, json={})

    client = _client(handler)
    pages = list(client.search_text("cejas", TILE))

    assert len(pages) == 1
    assert client.budget.used == 3


def test_client_errors_are_not_retried() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(403, json={"error": {"message": "key not valid"}})

    with pytest.raises(httpx.HTTPStatusError):
        list(_client(handler).search_text("cejas", TILE))
    assert calls["n"] == 1


def test_budget_blocks_the_call_that_would_exceed_it() -> None:
    budget = RequestBudget(2)
    budget.spend()
    budget.spend()
    with pytest.raises(BudgetExceededError):
        budget.spend()
    assert budget.remaining == 0


def test_census_stops_cleanly_when_budget_runs_out() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"places": [{"id": "p"}]})

    client = _client(handler, budget=4)
    pages = list(run_census(client, ["a", "b", "c"], [TILE, TILE]))

    assert len(pages) == 4
    assert client.budget.used == 4


def _saturating_handler(saturated_span: float) -> Callable[[httpx.Request], httpx.Response]:
    """Rectangles at least ``saturated_span`` degrees tall return the full 60 results; smaller ones 5."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        rect = body["locationRestriction"]["rectangle"]
        span = rect["high"]["latitude"] - rect["low"]["latitude"]
        page = int(body.get("pageToken", 0))
        if span >= saturated_span - 1e-9:
            payload: dict[str, object] = {"places": [{"id": f"p{page}-{i}"} for i in range(20)]}
            if page < 2:
                payload["nextPageToken"] = str(page + 1)
            return httpx.Response(200, json=payload)
        return httpx.Response(200, json={"places": [{"id": f"small-{i}"} for i in range(5)]})

    return handler


def test_saturated_tile_is_split_into_four_children() -> None:
    client = _client(_saturating_handler(saturated_span=TILE.box.north - TILE.box.south), budget=50)

    pages = list(run_census(client, ["cejas"], [TILE], max_depth=1))

    assert [p.tile_id for p in pages[:3]] == ["r0c0"] * 3
    assert sorted(p.tile_id for p in pages[3:]) == [
        "r0c0.r0c0",
        "r0c0.r0c1",
        "r0c0.r1c0",
        "r0c0.r1c1",
    ]
    assert client.budget.used == 7


def test_no_split_without_depth_or_saturation() -> None:
    saturating = _client(_saturating_handler(saturated_span=TILE.box.north - TILE.box.south))
    assert len(list(run_census(saturating, ["cejas"], [TILE], max_depth=0))) == 3

    quiet = _client(_saturating_handler(saturated_span=10.0))
    assert len(list(run_census(quiet, ["cejas"], [TILE], max_depth=2))) == 1


def test_splitting_never_exceeds_the_budget() -> None:
    # Every rectangle saturates, so the split would go on; the budget must stop it.
    client = _client(_saturating_handler(saturated_span=0.0), budget=10)

    pages = list(run_census(client, ["cejas"], [TILE], max_depth=3))

    assert client.budget.used == 10
    assert len(pages) == 10


def test_rate_limiter_waits_only_when_the_window_is_full() -> None:
    from lumen.sources.google_places import RateLimiter

    now = {"t": 0.0}
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now["t"] += seconds

    limiter = RateLimiter(3, clock=lambda: now["t"], sleep=sleep)
    for _ in range(3):
        limiter.acquire()
        now["t"] += 1.0
    assert slept == []

    limiter.acquire()  # 4th call 3 s after the 1st: waits until the 1st leaves the window
    assert slept == [57.0]

    now["t"] += 120.0
    limiter.acquire()  # window empty again
    assert slept == [57.0]


def test_retry_after_header_sets_the_wait() -> None:
    from tenacity import RetryCallState

    from lumen.sources.google_places import _wait

    request = httpx.Request("POST", "https://example.invalid")
    response = httpx.Response(429, headers={"Retry-After": "7"}, request=request)
    state = RetryCallState(retry_object=None, fn=None, args=(), kwargs={})  # type: ignore[arg-type]
    state.set_exception(
        (httpx.HTTPStatusError, httpx.HTTPStatusError("429", request=request, response=response), None)
    )

    assert _wait(state) == 7.0


def test_api_error_stops_the_census_and_keeps_fetched_pages() -> None:
    from lumen.sources.google_places import CensusOutcome

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] <= 2:
            return httpx.Response(200, json={"places": [{"id": "p"}]})
        return httpx.Response(429)

    outcome = CensusOutcome()
    pages = list(run_census(_client(handler), ["a", "b", "c"], [TILE], outcome=outcome))

    assert len(pages) == 2
    assert outcome.failed
    assert outcome.stop_reason is not None
    assert "API error" in outcome.stop_reason


def test_budget_stop_is_not_a_failure() -> None:
    from lumen.sources.google_places import CensusOutcome

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"places": [{"id": "p"}]})

    outcome = CensusOutcome()
    list(run_census(_client(handler, budget=1), ["a", "b"], [TILE], outcome=outcome))

    assert not outcome.failed
    assert outcome.stop_reason is not None
    assert "budget" in outcome.stop_reason
