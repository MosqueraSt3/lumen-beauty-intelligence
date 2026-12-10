from datetime import date
from pathlib import Path

import pytest

from lumen import registry
from lumen.sources.google_static_map import build_params, fetch_png


def test_registry_keeps_only_ids_and_our_dates(tmp_path: Path) -> None:
    path = tmp_path / "ids.csv"
    registry.update(path, ["b", "a"], date(2026, 12, 1))
    entries = registry.update(path, ["a", ""], date(2026, 12, 9))

    assert path.read_text(encoding="utf-8").splitlines() == [
        "place_id,first_seen_on,last_seen_on",
        "a,2026-12-01,2026-12-09",
        "b,2026-12-01,2026-12-01",
    ]
    assert set(entries) == {"a", "b"}


def test_registry_rejects_unexpected_columns(tmp_path: Path) -> None:
    path = tmp_path / "ids.csv"
    path.write_text("place_id,name\nx,Some Studio\n", encoding="utf-8")
    with pytest.raises(ValueError, match="expected columns"):
        registry.read(path)


def test_static_map_params_hold_markers_but_no_key() -> None:
    params = build_params((4.4, -75.2), [(4.41, -75.21), (4.42, -75.22)])
    markers = [v for k, v in params if k == "markers"]
    assert markers[0].endswith("4.41000,-75.21000|4.42000,-75.22000")
    assert "label:E" in markers[1]
    assert all(k != "key" for k, _ in params)


def test_static_map_refuses_oversized_urls() -> None:
    many = [(4.4 + i / 1e4, -75.2) for i in range(2000)]
    with pytest.raises(ValueError, match="Too many markers"):
        fetch_png(build_params(None, many), "k")
