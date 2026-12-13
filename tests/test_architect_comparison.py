"""Synthetic analytic solids and tiny exhaustive oracles. No measured reference or game."""

import json
import math
import random

import pytest

from companion.architect.blueprint import Blueprint
from companion.architect.comparison import compare
from companion.architect.geometry import box


def solid(points, name="synthetic", material="stone"):
    return Blueprint(name, "synthetic", dict.fromkeys(points, material))


def test_unchanged_traceability_and_no_authenticity_grant():
    bp = solid([(0, 0, 0), (0, 1, 0), (1, 1, 0)])
    result = compare(bp, bp)
    assert result["candidate_sha256"] == result["reference_sha256"] == bp.version
    assert "仅供自检" in result["summary"] and "passed" not in result
    assert "passed" not in result["metrics"]
    assert result["metrics"]["chamfer_blocks"] == 0
    assert result["metrics"]["voxel_iou"] == 1
    assert json.loads(json.dumps(result, allow_nan=False))["alignment"]["turns"] == 0


@pytest.mark.parametrize("turns", range(4))
def test_padding_air_materials_and_rotation(turns):
    points = [(0, 0, 0), (0, 0, 1), (0, 0, 2), (0, 1, 2), (1, 1, 2)]
    shifted = {(x + 3, y + 6, z + 1): "gold_block" for x, y, z in points}
    shifted[(0, 0, 0)] = "air"
    shifted[(50, 40, 30)] = "structure_void"
    reference = Blueprint("shift", "synthetic", shifted, (61, 51, 41))
    candidate = solid(points).transform(turns)
    result = compare(candidate, reference, turns)
    assert result["alignment"]["reference_rotated_size"] == candidate.size
    assert result["alignment"]["reference_scale"] == 1
    metrics = result["metrics"]
    assert metrics["voxel_iou"] == metrics["reference_coverage"] == 1
    assert metrics["chamfer_blocks"] == 0
    assert "来源独立性" in result["summary"]
    if turns:
        assert compare(candidate, reference)["metrics"]["voxel_iou"] < 1


def test_height_normalization_preserves_volume_and_sampling_bias():
    small = solid([(0, 0, 0)])
    large = solid(box((0, 0, 0), (1, 1, 1)))
    result = compare(small, large)
    assert result["alignment"]["reference_scale"] == 0.5
    metrics = result["metrics"]
    assert metrics["voxel_iou"] == metrics["front_iou"] == metrics["side_iou"] == 1
    assert metrics["top_iou"] == metrics["reference_coverage"] == 1
    assert metrics["width_ratio_error"] == metrics["depth_ratio_error"] == 0
    # Boundary centre clouds differ although the aligned occupied volumes coincide.
    assert metrics["chamfer_blocks"] == pytest.approx(math.sqrt(3) / 4)
    reverse = compare(large, small)
    assert reverse["metrics"]["chamfer_blocks"] == pytest.approx(math.sqrt(3) / 2)


def test_centered_half_grid_and_asymmetric_coverage():
    narrow = solid([(0, 0, 0)])
    wide = solid([(0, 0, 0), (1, 0, 0)])
    m = compare(narrow, wide)["metrics"]
    assert m["voxel_iou"] == m["front_iou"] == m["top_iou"] == 0.5
    assert m["side_iou"] == m["candidate_coverage"] == 1
    assert m["reference_coverage"] == 0.5
    assert m["width_ratio_error"] == m["chamfer_blocks"] == 0.5
    assert m["depth_ratio_error"] == 0
    reverse = compare(wide, narrow)["metrics"]
    assert reverse["candidate_coverage"] == 0.5
    assert reverse["reference_coverage"] == 1
    assert reverse["width_ratio_error"] == 1


def test_empty_interior_changes_volume_not_silhouettes():
    full = set(box((0, 0, 0), (4, 4, 4)))
    hollow = full - set(box((1, 1, 1), (3, 3, 3)))
    result = compare(solid(hollow), solid(full))
    m = result["metrics"]
    assert m["front_iou"] == m["side_iou"] == m["top_iou"] == 1
    assert m["voxel_iou"] == m["reference_coverage"] == 98 / 125
    assert m["candidate_coverage"] == 1
    # Inner volume is not directly represented by the outer-centre point cloud.
    assert m["chamfer_blocks"] == 0


def test_disjoint_checkerboard_in_same_bounds():
    a = solid([(0, 0, 0), (1, 1, 0)])
    b = solid([(0, 1, 0), (1, 0, 0)])
    m = compare(a, b)["metrics"]
    assert m["voxel_iou"] == m["front_iou"] == 0
    assert m["candidate_coverage"] == m["reference_coverage"] == 0
    assert m["top_iou"] == m["side_iou"] == 1
    assert m["chamfer_blocks"] == 1


def _expand(bp, pitch):
    w, _, d = bp.size
    return {
        (pitch * x + i - pitch * w // 2, pitch * y + j, pitch * z + k - pitch * d // 2)
        for x, y, z in bp.blocks
        for i, j, k in box((0, 0, 0), (pitch - 1,) * 3)
    }


def _centres(bp, pitch):
    w, _, d = bp.size
    return [
        ((x + 0.5 - w / 2) * pitch, (y + 0.5) * pitch, (z + 0.5 - d / 2) * pitch)
        for x, y, z in bp.blocks
    ]


def _directed(a, b):
    return sum(min(math.dist(p, q) for q in b) for p in a) / len(a)


def test_exact_overlap_and_distance_against_small_exhaustive_oracles():
    rng = random.Random(129)

    def make():
        # No cell is surrounded in all six directions in these narrow shapes.
        last = (rng.randrange(1, 4), rng.randrange(1, 4), 1)
        points = {p for p in box((0, 0, 0), last) if rng.random() < 0.4}
        return solid({*points, (0, 0, 0), last})

    for _ in range(20):
        a, b = make(), make()
        ma, mb = 2 * b.size[1], 2 * a.size[1]
        left, right = _expand(a, ma), _expand(b, mb)
        m = compare(a, b)["metrics"]
        assert m["voxel_iou"] == len(left & right) / len(left | right)
        assert m["candidate_coverage"] == len(left & right) / len(left)
        for key, axes in (("front", (0, 1)), ("side", (2, 1)), ("top", (0, 2))):
            u = {(p[axes[0]], p[axes[1]]) for p in left}
            v = {(p[axes[0]], p[axes[1]]) for p in right}
            assert m[key + "_iou"] == len(u & v) / len(u | v)
        ca, cb = _centres(a, ma), _centres(b, mb)
        expected = (_directed(ca, cb) + _directed(cb, ca)) / (2 * ma)
        assert m["chamfer_blocks"] == pytest.approx(expected)


def test_deterministic_bounded_sampling_and_extreme_aspect_ratios():
    wide = list(box((0, 0, 0), (511, 0, 15)))
    tall = solid([(0, 0, 0), (1, 511, 1)])
    # A dense representation of the aligned extent would require billions of cells.
    result = compare(tall, solid(wide))
    assert result["sampling"]["candidate_points"] == 2
    assert result["sampling"]["reference_population"] == len(wide)
    assert result["sampling"]["reference_points"] == 1024
    assert result == compare(tall, solid(reversed(wide)))


@pytest.mark.parametrize("turns", [-1, 4, 90, False, None, 1.0, "0"])
def test_invalid_rotations(turns):
    bp = solid([(0, 0, 0)])
    with pytest.raises(ValueError, match="参考模型"):
        compare(bp, bp, turns)


def test_padding_only_or_non_blueprint_rejected():
    bp = solid([(0, 0, 0)])
    with pytest.raises(ValueError, match="非空气"):
        compare(bp, solid([(0, 0, 0)], material="structure_void"))
    with pytest.raises(ValueError, match="蓝图"):
        compare({}, bp)
