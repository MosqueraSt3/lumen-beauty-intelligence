"""Google Maps Static API: a PNG map of the studio and its direct competitors.

Google's Places policies require Places results shown on a map to be shown on a Google map, with Google's
attribution; the static image carries both. The image is fetched server-side, so the API key never reaches
a browser, and it is only held in memory.
Docs: https://developers.google.com/maps/documentation/maps-static
"""

from __future__ import annotations

from collections.abc import Sequence

import httpx

from lumen.brand import current_brand

STATIC_MAP_URL = "https://maps.googleapis.com/maps/api/staticmap"
MAX_URL_LENGTH = 16384


def build_params(
    studio: tuple[float, float] | None,
    competitors: Sequence[tuple[float, float]],
    *,
    size: str = "640x420",
    scale: int = 2,
) -> list[tuple[str, str]]:
    """Query parameters for the map, without the key. The map fits all markers automatically.

    Marker colours: the brand's document palette (the studio is `own`, competitors are `others`).
    """
    palette = current_brand().document
    params: list[tuple[str, str]] = [
        ("size", size),
        ("scale", str(scale)),
        ("language", "es"),
        ("region", "CO"),
    ]
    if competitors:
        points = "|".join(f"{lat:.5f},{lng:.5f}" for lat, lng in competitors)
        params.append(("markers", f"size:small|color:0x{palette.others[1:]}|{points}"))
    if studio:
        params.append(("markers", f"color:0x{palette.own[1:]}|label:E|{studio[0]:.5f},{studio[1]:.5f}"))
    return params


def fetch_png(params: list[tuple[str, str]], api_key: str, *, timeout: float = 20.0) -> bytes:
    request = httpx.Request("GET", STATIC_MAP_URL, params=[*params, ("key", api_key)])
    if len(str(request.url)) > MAX_URL_LENGTH:
        raise ValueError("Too many markers for a static map URL")
    with httpx.Client(timeout=timeout) as client:
        response = client.send(request)
    response.raise_for_status()
    if not response.headers.get("content-type", "").startswith("image/"):
        raise ValueError(f"The Static Maps API did not return an image: {response.text[:200]}")
    return response.content
