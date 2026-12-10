"""Offline stand-in for the Places API, backed by a JSON fixture of fictional places.

It answers Text Search requests the way the real API does: it matches the query against each place's
``matches`` list, keeps only places inside the requested rectangle and paginates by 20. This lets the
whole pipeline (census -> raw files -> warehouse -> dbt) run in tests and CI with no key and no cost.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

PAGE_SIZE = 20


def _inside(place: dict[str, Any], rect: dict[str, dict[str, float]]) -> bool:
    lat = place["location"]["latitude"]
    lng = place["location"]["longitude"]
    low, high = rect["low"], rect["high"]
    return bool(low["latitude"] <= lat < high["latitude"] and low["longitude"] <= lng < high["longitude"])


def fixture_transport(path: Path) -> httpx.MockTransport:
    places: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))["places"]

    def handler(request: httpx.Request) -> httpx.Response:
        if not request.headers.get("X-Goog-Api-Key"):
            return httpx.Response(403, json={"error": {"message": "API key missing"}})
        body = json.loads(request.content)
        rect = body["locationRestriction"]["rectangle"]
        hits = [
            {k: v for k, v in p.items() if k != "matches"}
            for p in places
            if body["textQuery"] in p["matches"] and _inside(p, rect)
        ]
        start = int(body.get("pageToken") or 0)
        page = hits[start : start + PAGE_SIZE]
        payload: dict[str, Any] = {"places": page} if page else {}
        if start + PAGE_SIZE < len(hits):
            payload["nextPageToken"] = str(start + PAGE_SIZE)
        return httpx.Response(200, json=payload)

    return httpx.MockTransport(handler)
