import pytest

from lumen.geo import BoundingBox, Tile, grid, subdivide


def test_grid_covers_the_box_without_gaps() -> None:
    box = BoundingBox(south=4.0, west=-75.3, north=4.6, east=-75.0)
    tiles = list(grid(box, rows=3, cols=2))

    assert [t.tile_id for t in tiles] == ["r0c0", "r0c1", "r1c0", "r1c1", "r2c0", "r2c1"]
    assert min(t.box.south for t in tiles) == box.south
    assert max(t.box.north for t in tiles) == box.north
    assert min(t.box.west for t in tiles) == box.west
    assert max(t.box.east for t in tiles) == box.east
    # neighbours share an edge
    assert tiles[0].box.east == tiles[1].box.west
    assert tiles[0].box.north == tiles[2].box.south


def test_rectangle_matches_places_api_shape() -> None:
    box = BoundingBox(south=1, west=2, north=3, east=4)
    assert box.to_places_rectangle() == {
        "low": {"latitude": 1, "longitude": 2},
        "high": {"latitude": 3, "longitude": 4},
    }


@pytest.mark.parametrize(
    ("south", "west", "north", "east"),
    [(5, 0, 4, 1), (0, 1, 1, 0), (-91, 0, 0, 1), (0, 0, 1, 181)],
)
def test_invalid_boxes_are_rejected(south: float, west: float, north: float, east: float) -> None:
    with pytest.raises(ValueError, match="Invalid"):
        BoundingBox(south=south, west=west, north=north, east=east)


def test_grid_needs_at_least_one_tile() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        list(grid(BoundingBox(0, 0, 1, 1), rows=0, cols=1))


def test_subdivide_gives_four_children_with_nested_ids() -> None:

    parent = Tile("r1c1", BoundingBox(south=4.0, west=-75.2, north=4.2, east=-75.0))
    children = subdivide(parent)

    assert [c.tile_id for c in children] == ["r1c1.r0c0", "r1c1.r0c1", "r1c1.r1c0", "r1c1.r1c1"]
    assert min(c.box.south for c in children) == parent.box.south
    assert max(c.box.north for c in children) == parent.box.north
