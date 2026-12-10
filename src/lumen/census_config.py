"""Typed loader for ``config/places_census.toml``: census decisions live in config, not code."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from lumen.geo import BoundingBox, Tile, grid


@dataclass(frozen=True, slots=True)
class CensusConfig:
    area_name: str
    area: BoundingBox
    rows: int
    cols: int
    max_subdivision_depth: int
    language_code: str
    region_code: str
    queries: tuple[str, ...]

    @property
    def tiles(self) -> list[Tile]:
        return list(grid(self.area, self.rows, self.cols))

    @property
    def max_requests(self) -> int:
        """Billable requests if every query paginates to the end in every top-level tile.

        Subdividing saturated tiles can add more; the run's request budget is the hard cap either way.
        """
        return len(self.queries) * self.rows * self.cols * 3

    @classmethod
    def load(cls, path: Path) -> CensusConfig:
        with path.open("rb") as fh:
            raw = tomllib.load(fh)
        area, grid_cfg, search = raw["area"], raw["grid"], raw["search"]
        queries = tuple(q.strip() for q in search["queries"] if q.strip())
        if not queries:
            raise ValueError(f"{path}: search.queries is empty")
        if len(set(queries)) != len(queries):
            raise ValueError(f"{path}: search.queries has duplicates")
        return cls(
            area_name=str(area["name"]),
            area=BoundingBox(
                south=float(area["south"]),
                west=float(area["west"]),
                north=float(area["north"]),
                east=float(area["east"]),
            ),
            rows=int(grid_cfg["rows"]),
            cols=int(grid_cfg["cols"]),
            max_subdivision_depth=int(grid_cfg.get("max_subdivision_depth", 0)),
            language_code=str(search["language_code"]),
            region_code=str(search["region_code"]),
            queries=queries,
        )
