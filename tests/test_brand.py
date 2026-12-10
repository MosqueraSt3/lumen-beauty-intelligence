"""The brand layer: the public default loads, a private file replaces it, bad files fail loudly."""

from __future__ import annotations

from pathlib import Path

import pytest

from lumen.brand import BrandError, load_brand
from lumen.config import PROJECT_ROOT
from lumen.reports.layout import style
from lumen.sources.google_static_map import build_params

DEFAULT = PROJECT_ROOT / "config" / "brand.toml"


def test_public_default_brand_loads() -> None:
    brand = load_brand(DEFAULT)
    assert brand.document.ramp[0] == brand.document.own
    assert len(brand.dashboard.ramp) >= 5
    assert brand.logo is not None and brand.logo.exists()
    css = style(brand)
    assert brand.document.paper in css and brand.font_heading in css


def test_a_private_brand_file_replaces_the_default(tmp_path: Path) -> None:
    private = tmp_path / "brand.local.toml"
    text = DEFAULT.read_text(encoding="utf-8").replace('own = "#15803d"', 'own = "#123456"')
    private.write_text(text.replace('logo = "dashboard/assets/sm-mark.svg"', 'logo = ""'), encoding="utf-8")
    brand = load_brand(private)
    assert brand.document.own == "#123456"
    assert brand.logo is None


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ('own = "#15803d"', 'own = "green"', "#rrggbb"),
        ('byline = "Lumen · un proyecto de Steven Mosquera"', "", "byline"),
    ],
)
def test_bad_brand_files_are_rejected(tmp_path: Path, old: str, new: str, message: str) -> None:
    bad = tmp_path / "brand.toml"
    bad.write_text(DEFAULT.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    with pytest.raises(BrandError, match=message):
        load_brand(bad)


def test_static_map_markers_use_the_brand_colours() -> None:
    markers = [v for k, v in build_params((4.4, -75.2), [(4.41, -75.21)]) if k == "markers"]
    assert all("color:0x" in m and "#" not in m for m in markers)
