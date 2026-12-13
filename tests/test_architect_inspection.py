"""Synthetic coordinates and light readings. No Minecraft or API connections."""

import json
from math import sqrt

import pytest

from companion.architect.inspection import (
    REVIEW,
    aesthetic_review,
    draw_sample,
    estimate_light,
    inspect_build,
    light_positions,
    lighting,
)


def test_static_risks_distinguish_explicit_air_from_preserve():
    report = inspect_build(
        {
            (0, 0, 0): "stone",
            (1, 0, 0): "stone",
            (0, 1, 0): "air",
            (0, 2, 0): "minecraft:gravel",
            (1, 2, 0): "red_concrete_powder",
            (5, 2, 0): "water",
            (10, 1, 0): "water",
            (10, 0, 0): "air",
            (0, 0, 1): "oak_stairs[half=bottom]",
            (0, 2, 1): "stone",
            (0, 0, 2): "sea_lantern",
        }
    )
    assert report["components"] == 2
    assert report["disconnected_cells"] == 3
    assert report["counts"]["fixtures"] == 1
    assert report["risks"] == {
        "weak_support": 1,
        "support_unverified": 1,
        "open_fluid": 1,
        "fluid_unverified": 1,
        "stair_headroom": 1,
    }
    json.dumps(report, allow_nan=False)


def test_risk_examples_are_capped_but_counts_are_not():
    report = inspect_build({(x, 0, 0): "sand" for x in range(300)})
    assert report["risks"]["support_unverified"] == 300
    assert len(report["examples"]["support_unverified"]) == 12


def test_doors_need_matched_clear_halves_and_window_is_a_candidate():
    blocks = {
        (0, 0, 0): "stone",
        (0, 1, 0): "oak_door[facing=west,half=lower]",
        (0, 2, 0): "oak_door[half=upper,facing=west]",
        (1, 2, 0): "stone",
        (3, 1, 0): "blue_stained_glass_pane",
        **{(x, 1, z): "quartz_block" for x, z in ((2, 0), (4, 0), (3, 1), (3, -1))},
    }
    assert inspect_build(blocks)["risks"] == {"door_obstructed": 1, "enclosed_glazing": 1}
    del blocks[1, 2, 0]
    assert "door_obstructed" not in inspect_build(blocks)["risks"]
    blocks[0, 2, 0] = "oak_door[half=upper,facing=east]"
    assert inspect_build(blocks)["risks"]["door_state"] == 1
    del blocks[0, 2, 0]
    assert inspect_build(blocks)["risks"]["door_pair"] == 1


def test_measurement_candidates_and_explicit_circulation_are_different():
    blocks = {
        (0, 0, 1): "stone",
        (0, 1, 1): "air",
        (0, 2, 1): "air",
        (1, 1, 1): "oak_stairs",
        (1, 2, 1): "air",
        (1, 3, 1): "air",
        (2, 1, 1): "smooth_quartz",
        (3, 1, 1): "water",
        (4, 1, 1): "oak_fence",
        (5, 1, 1): "stone",
        (5, 3, 1): "iron_bars",
    }
    assert light_positions(blocks) == [(0, 2, 1), (1, 3, 1), (2, 3, 1)]
    assert inspect_build(blocks)["circulation"] == {
        "start": (0, 2, 1),
        "declared": 2,
        "reachable": 1,
    }
    blocks[0, 3, 1] = "air"
    assert inspect_build(blocks)["circulation"]["reachable"] == 2
    assert inspect_build({(0, 0, 0): "stone"})["circulation"]["reachable"] is None


def test_census_requires_predeclared_mask_and_does_not_hide_dark_floors():
    measured = {(0, 1, 0): (5, 15), (1, 1, 0): (11, 0), (0, 7, 0): (2, 14)}
    data = lighting(measured, expected=measured, targets={1: (7, 10), 7: (4, 7)})
    first, second = data["zones"]
    assert data["census"]
    assert first["block"] == {"mean": 8, "median": 8, "min": 5, "p05": 5}
    assert first["sky"]["mean"] == 7.5
    assert first["mean_pass"] and first["dark_points"] == [(0, 1, 0)]
    assert first["dark_fraction"] == 0.5
    assert not second["mean_pass"]
    assert data["mean"] == {"block": 6, "sky": 29 / 3}
    assert not lighting(measured)["census"]
    assert lighting(measured, targets={1: (7, 10)})["zones"][0]["mean_pass"] is None
    assert lighting({})["zones"] == []
    with pytest.raises(ValueError):
        lighting(measured, expected=[*measured, (4, 4, 4)])
    with pytest.raises(ValueError):
        lighting(measured, expected=[*measured, (0, 1, 0)])
    with pytest.raises(ValueError):
        lighting(measured, targets={1: (8, 1)})


@pytest.mark.parametrize("bad", [(0, 16), (-1, 2), (1, False), (1.4, 2), (0,), None])
def test_bad_reading_is_not_replaced_with_darkness(bad):
    with pytest.raises(ValueError):
        lighting({(1, 1, 1): bad})


def test_stratified_sampling_without_replacement_and_finite_population_correction():
    points = [(i, i // 4, 0) for i in range(5)]
    params = {"per_layer": 2, "seed": 42}
    pick = draw_sample(points, **params)
    assert pick == draw_sample(reversed(points), **params)
    assert len(set(pick)) == 3
    observed = dict(zip(pick, [(7, 15), (9, 12), (13, 7)], strict=True))
    result = estimate_light(points, observed, target=(8, 11), **params)
    assert result["mean"] == 9
    assert result["se"] == pytest.approx(sqrt(0.8**2 * 0.5 * 2 / 2))
    assert result["df"] == pytest.approx(1)
    assert result["interval95"][0] < 8 and result["interval95"][1] > 11
    assert not result["mean_pass"]
    with pytest.raises(ValueError):
        estimate_light(points, {p: (8, 8) for p in points}, **params)
    with pytest.raises(ValueError):
        draw_sample(points, seed=1, per_layer=1)


def test_no_certifying_interval_for_flat_sample_or_exact_census():
    points = [(i, 0, 0) for i in range(4)]
    observed = {p: (8, 15) for p in draw_sample(points, seed=2, per_layer=2)}
    result = estimate_light(points, observed, seed=2, per_layer=2, target=(7, 9))
    assert result["interval95"] is None and result["mean_pass"] is None
    full = estimate_light(points, {p: (8, 15) for p in points}, seed=2, per_layer=4, target=(7, 9))
    assert full["census"] and full["mean_pass"] and full["interval95"] is None


def test_subjective_scoring_never_auto_repeats():
    scores = dict.fromkeys(REVIEW, 3)
    assert len(scores) == 8 and not aesthetic_review(scores)["repair_allowed"]
    scores["建筑轮廓"] = 1
    result = aesthetic_review(scores)
    assert result["repair_allowed"] and list(result["concerns"]) == ["建筑轮廓"]
    assert not aesthetic_review(scores, revision=1)["repair_allowed"]
    with pytest.raises(ValueError):
        aesthetic_review(scores, revision=2)
    with pytest.raises(ValueError):
        aesthetic_review({**scores, "建筑轮廓": True})
    with pytest.raises(ValueError):
        aesthetic_review({})
