from pathlib import Path

import pytest

from lumen.census_config import CensusConfig

ROOT = Path(__file__).parents[1]


def test_project_config_is_valid() -> None:
    cfg = CensusConfig.load(ROOT / "config" / "places_census.toml")

    assert cfg.queries
    assert len(cfg.tiles) == cfg.rows * cfg.cols
    assert cfg.max_requests == len(cfg.queries) * cfg.rows * cfg.cols * 3


def test_worst_case_fits_the_default_budget() -> None:
    """If someone adds queries or tiles, this fails before the bill does."""
    cfg = CensusConfig.load(ROOT / "config" / "places_census.toml")
    assert cfg.max_requests <= 200


def _write(tmp_path: Path, queries: str) -> Path:
    path = tmp_path / "c.toml"
    path.write_text(
        "[area]\nname='x'\nsouth=0\nwest=0\nnorth=1\neast=1\n"
        "[grid]\nrows=1\ncols=1\n"
        f"[search]\nlanguage_code='es'\nregion_code='CO'\nqueries={queries}\n",
        encoding="utf-8",
    )
    return path


def test_empty_queries_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty"):
        CensusConfig.load(_write(tmp_path, "['  ']"))


def test_duplicate_queries_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="duplicates"):
        CensusConfig.load(_write(tmp_path, "['a', 'a']"))
