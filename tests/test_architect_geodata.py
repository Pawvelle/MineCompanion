"""Synthetic user-owned geometries and a mock site. No external map or server calls."""

import hashlib
import json

import pytest

from companion.architect.game import World
from companion.architect.geodata import MAX_BYTES, extrude
from companion.architect.inspection import components
from companion.architect.site import Surface, Survey, locate
from companion.client import GameError

RECT = [[0, 0], [0.0002, 0], [0.0002, 0.0001], [0, 0.0001], [0, 0]]


def sample(rings=None, **properties) -> bytes:
    return json.dumps(
        dict(
            type="Feature",
            properties={
                "source": "synthetic footprint",
                "license": "user-owned",
                "height": 12,
                "building:levels": 3,
                **properties,
            },
            geometry={"type": "Polygon", "coordinates": [RECT] if rings is None else rings},
        )
    ).encode()


def test_wgs84_shape_and_scale():
    payload = sample()
    bp, meta = extrude(payload, "sample.geojson", 12)
    assert bp.size == (22, 12, 11)
    assert meta["width_m"] == pytest.approx(22.2639, abs=0.001)
    assert meta["depth_m"] == pytest.approx(11.0574, abs=0.001)
    assert meta["area_m2"] == pytest.approx(246.18, abs=0.02)
    assert meta["footprint_error"] < 0.02
    assert meta["scale"] == 1 and meta["height_m"] == 12
    assert meta["sha256"] == hashlib.sha256(payload).hexdigest()
    assert meta["license"] == "user-owned"
    assert meta["entrance"] == "北"
    assert (10, 1, 0) not in bp.blocks and (10, 2, 0) not in bp.blocks
    assert "glass" in bp.materials and "air" not in bp.materials
    assert components(set(bp.blocks)) == (1, 0)
    north = sample([[[x, 60 + y] for x, y in RECT]])
    bp, meta = extrude(north, "high-latitude.geojson", 12)
    assert bp.size == (11, 12, 11)
    assert meta["width_m"] == pytest.approx(11.16, abs=0.01)


def test_single_feature_collection_interior_void_and_orientation():
    hole = [
        [0.00008, 0.00004],
        [0.00014, 0.00004],
        [0.00014, 0.00007],
        [0.00008, 0.00007],
        [0.00008, 0.00004],
    ]
    feature = json.loads(sample([RECT, hole], **{"roof:shape": "hipped", "roof:height": "2 m"}))
    data = json.dumps({"type": "FeatureCollection", "features": [feature]}).encode()
    bp, meta = extrude(data, "courtyard.geojson", 24)
    assert meta["interior_rings"] == 1 and meta["area_m2"] < 240
    assert all((22, y, 10) not in bp.blocks for y in range(24))
    assert components(set(bp.blocks)) == (1, 0)
    feature["properties"]["rotation"] = 90
    rotated, info = extrude(json.dumps(feature).encode(), "courtyard.geojson", 24)
    assert info["entrance"] == "东"
    assert bp.transform(1).blocks == rotated.blocks


def test_concave_horizontal_projection_and_preserved_bore():
    outline = [*RECT[:2], [0.0002, 0.00005], [0.0001, 0.00005], [0.0001, 0.0001], *RECT[-2:]]
    bp, _ = extrude(sample([outline]), "L.geojson", 24)
    assert (40, 0, 1) not in bp.blocks
    assert (40, 0, 20) in bp.blocks and (3, 0, 1) in bp.blocks
    assert components(set(bp.blocks)) == (1, 0)


@pytest.mark.parametrize("orientation", ["along", "across"])
def test_gable_and_explicit_license(orientation):
    data = sample(
        **{
            "roof:shape": "gabled",
            "roof:height": "2m",
            "roof:orientation": orientation,
            "building:material": "brick",
            "roof:material": "tiles",
            "source": "OpenStreetMap example",
            "license": "ODbL-1.0",
        }
    )
    bp, meta = extrude(data, "example.geojson", 24)
    assert "© OpenStreetMap contributors" in meta["source"]
    assert "bricks" in bp.materials and "terracotta" in bp.materials
    assert ((0, 23, 11) in bp.blocks) == (orientation == "along")
    assert ((22, 23, 0) in bp.blocks) == (orientation == "across")
    assert components(set(bp.blocks)) == (1, 0)


def test_height_inferred_from_levels_requires_estimate():
    obj = json.loads(sample())
    del obj["properties"]["height"]
    bp, meta = extrude(json.dumps(obj).encode(), "levels.geojson", 18)
    assert meta["height_m"] == 9 and meta["scale"] == 2 and meta["estimates"]
    assert bp.size == (45, 18, 22)
    del obj["properties"]["building:levels"]
    with pytest.raises(ValueError, match="height"):
        extrude(json.dumps(obj).encode(), "levels.geojson", 18)


def test_mock_world_supplies_ground_even_with_third_coordinate():
    bp, _ = extrude(sample([[[x, y, 1120] for x, y in RECT]]), "height.geojson", 12)
    world = World("mock", "mocksave", "overworld", (0, 66, 0), -64, 319, False, frozenset())
    grid = {
        (x, z): Surface(65, "grass_block", "plains", False)
        for x in range(-24, 25)
        for z in range(-24, 25)
    }
    plan = locate(bp, Survey(world, grid, 24))
    assert plan.origin[1] == 66 and plan.bounds[4] == 77
    unknown = Survey(world, {(0, 0): grid[0, 0]}, 24)
    with pytest.raises(GameError):
        locate(bp, unknown)
    inclined = {(x, z): Surface(65 + x, "grass_block", "plains", False) for x, z in grid}
    with pytest.raises(GameError):
        locate(bp, Survey(world, inclined, 24))


@pytest.mark.parametrize(
    "props",
    [
        {"source": ""},
        {"source": "own" + " " * 300},
        {"source": "<img src='private'>"},
        {"license": "unknown"},
        {"license": False},
        {"source": "OSM", "license": "CC0"},
        {"height": False},
        {"height": "45 feet"},
        {"height": float("nan")},
        {"building:levels": -1},
        {"building:levels": "3 m"},
        {"building:levels": 0.5},
        {"building:levels": 33},
        {"roof:shape": "gabled", "roof:height": 14},
        {"roof:shape": ["flat"]},
        {"rotation": 45},
        {"rotation": True},
        {"building:material": "command_block"},
    ],
)
def test_untrusted_properties(props):
    with pytest.raises(ValueError):
        extrude(sample(**props), "bad.geojson", 24)


@pytest.mark.parametrize(
    "rings",
    [
        [],
        [RECT[:-1]],
        [RECT[::-1], RECT],
        [[RECT[0], RECT[2], RECT[1], RECT[3], RECT[0]]],
        [[[0, 0], [0, 0.0001], [float("nan"), 0], [0, 0]]],
        [[[0, 0], [0, 0.0001], [179, 0], [0, 0]]],
        [[[x, 86 + y] for x, y in RECT]],
        [RECT, [[x + 0.0003, y] for x, y in RECT]],
        [RECT * 110],
        [RECT] * 17,
        [[[]] * 4],
    ],
)
def test_unsafe_or_invalid_geometry(rings):
    with pytest.raises(ValueError):
        extrude(sample(rings), "bad.geojson", 24)


@pytest.mark.parametrize(
    "data",
    [
        b'{"type":"Feature","type":"Feature"}',
        b'{"type":"FeatureCollection","features":[{},{}]}',
        b"x" * (MAX_BYTES + 1),
        b"[" * 2000 + b"]" * 2000,
        b"null",
        b"\xff",
    ],
)
def test_corrupt_or_oversized_files(data):
    with pytest.raises(ValueError):
        extrude(data, "bad.geojson", 24)
