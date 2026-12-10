"""Small geographic helpers: bounding boxes and the grid used to sweep a city with area-limited searches."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BoundingBox:
    south: float
    west: float
    north: float
    east: float

    def __post_init__(self) -> None:
        if not (-90 <= self.south < self.north <= 90):
            raise ValueError(f"Invalid latitudes: south={self.south}, north={self.north}")
        if not (-180 <= self.west < self.east <= 180):
            raise ValueError(f"Invalid longitudes: west={self.west}, east={self.east}")

    def to_places_rectangle(self) -> dict[str, dict[str, float]]:
        """Shape expected by the Places API (New) ``locationRestriction.rectangle``."""
        return {
            "low": {"latitude": self.south, "longitude": self.west},
            "high": {"latitude": self.north, "longitude": self.east},
        }


@dataclass(frozen=True, slots=True)
class Tile:
    tile_id: str
    box: BoundingBox


def grid(box: BoundingBox, rows: int, cols: int) -> Iterator[Tile]:
    """Split ``box`` into ``rows`` x ``cols`` tiles, numbered from the south-west corner (``r0c0``).

    Text Search returns at most 60 places per query, so a city is swept tile by tile.
    """
    if rows < 1 or cols < 1:
        raise ValueError("rows and cols must be at least 1")
    lat_step = (box.north - box.south) / rows
    lng_step = (box.east - box.west) / cols
    for r in range(rows):
        for c in range(cols):
            yield Tile(
                tile_id=f"r{r}c{c}",
                box=BoundingBox(
                    south=round(box.south + r * lat_step, 6),
                    west=round(box.west + c * lng_step, 6),
                    north=round(box.south + (r + 1) * lat_step, 6),
                    east=round(box.west + (c + 1) * lng_step, 6),
                ),
            )


def subdivide(tile: Tile) -> list[Tile]:
    """Split a tile into 4 children (2 x 2) whose ids extend the parent's: ``r1c1`` -> ``r1c1.r0c0``."""
    return [Tile(tile_id=f"{tile.tile_id}.{child.tile_id}", box=child.box) for child in grid(tile.box, 2, 2)]
