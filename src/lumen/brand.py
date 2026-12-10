"""Visual identity of the reports and the dashboard, read from a TOML file.

`config/brand.toml` is the public default (the author's brand). A private deployment points LUMEN_BRAND_FILE
at its own file, kept out of git, so the studio's identity never enters the repository.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, fields
from functools import cache
from pathlib import Path
from typing import Any

from lumen.config import PROJECT_ROOT, get_settings

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class BrandError(ValueError):
    """The brand file is missing a key or has a value of the wrong shape."""


@dataclass(frozen=True)
class Palette:
    own: str
    """The studio itself: the one emphasis in a view."""
    others: str
    """Competitors and other context."""
    ramp: tuple[str, ...]
    """Series colours, most to least prominent. At least five."""


@dataclass(frozen=True)
class DocumentPalette(Palette):
    paper: str
    surface: str
    panel: str
    ink: str
    text: str
    muted: str
    line: str
    accent: str
    tint: str


@dataclass(frozen=True)
class Brand:
    byline: str
    link: str
    logo: Path | None
    page_icon: str
    fonts_url: str
    font_body: str
    font_heading: str
    font_numbers: str
    heading_weight: int
    document: DocumentPalette
    dashboard: Palette


def _palette[P: Palette](cls: type[P], raw: dict[str, Any], section: str) -> P:
    values: dict[str, Any] = {}
    for f in fields(cls):
        if f.name not in raw:
            raise BrandError(f"[{section}] is missing {f.name!r}")
        value = raw[f.name]
        colors = value if f.name == "ramp" else [value]
        if not isinstance(colors, list) or not all(isinstance(c, str) and HEX.match(c) for c in colors):
            raise BrandError(f"[{section}] {f.name!r} must be #rrggbb colour(s), got {value!r}")
        values[f.name] = tuple(value) if f.name == "ramp" else value
    if len(values["ramp"]) < 5:
        raise BrandError(f"[{section}] 'ramp' needs at least five colours")
    return cls(**values)


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else PROJECT_ROOT / path


def load_brand(path: Path) -> Brand:
    path = _resolve(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BrandError(f"Brand file not found: {path}") from None
    try:
        logo = str(raw["logo"])
        icon = str(raw["page_icon"])
        return Brand(
            byline=str(raw["byline"]),
            link=str(raw["link"]),
            logo=_resolve(logo) if logo else None,
            page_icon=str(_resolve(icon)) if icon.endswith((".svg", ".png")) else icon,
            fonts_url=str(raw["fonts_url"]),
            font_body=str(raw["font_body"]),
            font_heading=str(raw["font_heading"]),
            font_numbers=str(raw["font_numbers"]),
            heading_weight=int(raw["heading_weight"]),
            document=_palette(DocumentPalette, raw["document"], "document"),
            dashboard=_palette(Palette, raw["dashboard"], "dashboard"),
        )
    except KeyError as exc:
        raise BrandError(f"{path.name} is missing {exc}") from None


@cache
def current_brand() -> Brand:
    """The brand selected by LUMEN_BRAND_FILE (default: config/brand.toml)."""
    return load_brand(get_settings().brand_file)
