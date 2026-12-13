"""Synthetic component hierarchies with independently checked geometric expectations."""

import json
from copy import deepcopy
from itertools import pairwise

import pytest

from companion.architect.assembly import Draft
from companion.architect.curves import bezier, ogive, tracery
from companion.architect.design import Part, compile_assembly, compile_recipe
from companion.architect.inspection import components


def part(**values):
    return dict(shape="box", material="stone", at=[0, 0, 0], size=[1, 1, 1]) | values


def group(name, **values):
    return dict(shape="group", id=name, at=[0, 0, 0], size=[8, 8, 8]) | values


@pytest.mark.parametrize(
    "points",
    [
        [(0, 0, 0), (7, 12, 3)],
        [(4, 1, 6), (0, 9, 0), (2, 4, 5)],
        [(6, 4, 0), (6, 4, 0), (6, 4, 0)],
        [(-2, 9, 0), (1, 9, 4), (3, 4, 9), (-1, 2, 3)],
    ],
)
def test_curve_endpoints_and_face_neighbors(points):
    cells = list(bezier(*points))
    assert cells[0] == points[0] and cells[-1] == points[-1]
    assert all(sum(abs(a - b) for a, b in zip(p, q, strict=True)) == 1 for p, q in pairwise(cells))


def test_bezier_has_quadratic_midpoint():
    cells = set(bezier((0, 0, 0), (4, 8, 0), (8, 0, 0)))
    assert (4, 4, 0) in cells
    assert max(y for _, y, _ in cells) == 4


@pytest.mark.parametrize("span,rise", [(3, 3), (10, 10), (11, 9), (16, 4), (7, 36)])
def test_ogive_symmetric_extruded_face_connected(span, rise):
    cells = set(ogive(span, rise, depth=3))
    assert {(span - 1 - x, y, z) for x, y, z in cells} == cells
    assert {z for _, _, z in cells} == {0, 1, 2}
    assert {(0, 0, 0), (span - 1, 0, 0), (span // 2, rise, 2)} <= cells
    assert components(cells) == (1, 0)


@pytest.mark.parametrize("d", [11, 15, 23, 31, 52])
def test_tracery_symmetry_and_openwork(d):
    cells = set(tracery(d, 12))
    assert {(d - 1 - y, x, z) for x, y, z in cells} == cells
    assert not any(z for _, _, z in cells)
    assert len(cells) < d * d * 0.85
    assert components(cells) == (1, 0)


def test_vault_corners_foot_and_center():
    bp = compile_recipe("vault", {"parts": [part(shape="vault", size=[11, 8, 15])]})
    assert (0, 0, 0) in bp.blocks and (10, 0, 14) in bp.blocks
    assert (5, 7, 7) in bp.blocks and (5, 0, 7) not in bp.blocks
    assert components(set(bp.blocks)) == (1, 0)


def test_nested_group_flags_and_global_focus_bounds():
    result = compile_assembly(
        "arches",
        {
            "parts": [
                group("hall", size=[5, 4, 3], turns=1, mirror=True, repeat=2, offset=[4, 0, 0]),
                group("arcade", parent="hall", size=[3, 3, 2], at=[1, 0, 1]),
                part(id="pier", parent="arcade", size=[1, 3, 1], repeat=2, offset=[2, 0, 0]),
            ]
        },
    )
    assert result.components["pier"]["copies"] == 4
    assert result.components["pier"]["bounds"] == ((1, 0, 1), (5, 2, 3))
    assert result.components["pier"]["first"] == ((1, 0, 3), (1, 2, 3))
    assert result.blueprint.blocks.keys() == {
        (x, y, z) for x in (1, 5) for y in range(3) for z in (1, 3)
    }


def test_sibling_attachment_tracks_size_and_negative_pitch():
    values = {
        "parts": [
            part(id="pier", at=[8, 0, 4], size=[3, 6, 2]),
            part(id="cap", relative_to="pier", socket="top", size=[3, 1, 2]),
            part(id="fin", relative_to="cap", socket="left", repeat=3, offset=[-2, 0, 0]),
        ]
    }
    plan = compile_assembly("x", values)
    assert plan.components["cap"]["bounds"] == ((8, 6, 4), (10, 6, 5))
    assert plan.components["fin"]["bounds"] == ((3, 6, 4), (7, 6, 4))
    values["parts"][0]["size"][1] = 8
    assert compile_assembly("y", values).components["fin"]["first"][0] == (7, 8, 4)


def test_local_boolean_does_not_cut_neighbor_scope():
    bp = compile_recipe(
        "x",
        {
            "parts": [
                part(size=[5, 2, 1]),
                group("layer", at=[1, 0, 0], size=[3, 2, 1]),
                part(parent="layer", size=[3, 2, 1], material="glass"),
                part(parent="layer", at=[1, 0, 0], op="subtract"),
            ]
        },
    )
    assert bp.materials == {"stone": 5, "glass": 5}
    assert bp.blocks[2, 0, 0] == "stone"


def test_model_dump_roundtrip_for_anonymous_part():
    value = Part.model_validate(part())
    assert Part.model_validate(value.model_dump()) == value


@pytest.mark.parametrize(
    "parts",
    [
        [part(parent="missing")],
        [part(id="loop", relative_to="loop")],
        [group("root"), part(id="same", parent="root"), part(relative_to="same")],
        [group("root"), part(parent="root", at=[0, 0, 8])],
        [group("root")],
        [part(id="dup"), part(id="dup")],
        [part(id="a/../../b")],
        [part(shape="group", id="parent")],
        [part(shape="ogive", size=[5, 8, 1], thickness=10)],
        [part(shape="bezier", points=[[0, 0, 0], [0, 0, 0], [0, 0, 1]])],
        [part(shape="line", points=[[False, 0, 0], [0, 0, 0]])],
        [part(shape="tracery", size=[7, 10, 1])],
        [part(), part(shape="tracery", size=[3, 3, 1], when="odd")],
        [part(shape="vault")],
        [part(shape="vault", size=[9, 4, 11], thickness=5)],
        [part(socket="front")],
        [part(material="air")],
        [part(shape="line", points=[[0, 0, 0]] * 5)],
        [part(spokes=24)],
        [part(exec="echo")],
        [part(shape="bezier", points=[[0, 0, 0]] * 3, hollow=True)],
        [
            group("a", repeat=64),
            group("b", parent="a", repeat=64),
            part(parent="b", repeat=64, size=[4, 4, 4]),
        ],
        [group("a")]
        + [group("a" * (i + 1), parent="a" * i) for i in range(1, 6)]
        + [part(parent="a" * 6)],
    ],
)
def test_invalid_or_over_budget_spec_is_rejected(parts):
    with pytest.raises(ValueError):
        compile_recipe("invalid", {"parts": parts})


def test_draft_measure_constraints_and_atomic_edit():
    board = Draft()
    initial = {
        "parts": [part(id="a"), part(id="b", at=[5, 0, 0], material="glass")],
        "max_size": [3, 2, 2],
        "max_blocks": 2,
        "max_components": 1,
    }
    source = deepcopy(initial)
    snapshot = board.measure(initial)
    assert snapshot["violations"] == ["max_size", "max_components"]
    assert snapshot["projection"]["rows"] == ["#    G"]
    assert initial == source
    old = snapshot["revision"]
    changed = board.measure({"revision": old, "patch": [{"id": "b", "at": [1, 0, 0]}]})
    assert changed["violations"] == []
    assert changed["changed"] == 2 and changed["projection"]["rows"] == ["#G"]
    assert changed["size"] == (2, 1, 1)
    with pytest.raises(ValueError):
        board.resolve({"revision": old})
    current = {"revision": changed["revision"]}
    assert board.measure(current | {"view": "back"})["projection"]["rows"] == ["G#"]
    assert board.measure(current | {"focus": "b"})["projection"]["rows"] == ["G"]
    spec = board.resolve(current)
    spec["parts"].clear()
    assert len(board.resolve(current)["parts"]) == 2
    assert json.dumps(board.receipts)
    latest = board.measure(current | {"drop": ["b"], "parts": [part(id="c", at=[0, 1, 0])]})
    assert set(latest["nodes"]) == {"a", "c"}


@pytest.mark.parametrize(
    "change",
    [
        dict(patch=[dict(id="a", shell="true")]),
        dict(patch=[dict(id="a", size=[True, 1, 1])]),
        dict(patch=[dict(id="missing", material="glass")]),
        dict(drop=["a", "a"]),
        dict(drop=["a"], patch=[dict(id="a", at=[1, 0, 0])]),
        dict(max_blocks=False),
        dict(max_size=[1, 2]),
        dict(focus="missing"),
        dict(view="url"),
        dict(parts=[{}]),
        dict(resume=True),
    ],
)
def test_rejected_edit_keeps_previous_revision(change):
    board = Draft()
    recipe = {"parts": [part(id="a")]}
    current = {"revision": board.measure(recipe)["revision"]}
    with pytest.raises(ValueError):
        board.measure(current | change)
    assert board.resolve(current) == recipe and len(board.receipts) == 1
    with pytest.raises(ValueError):
        Draft().resolve(current)


def test_feedback_is_detached_and_invalid_fields_are_not_echoed():
    board = Draft()
    result = board.measure({"parts": [part(id="a")], "max_blocks": 1})
    result["nodes"]["a"].clear()
    result["limits"]["max_blocks"] = 9
    current = {"revision": result["revision"]}
    again = board.measure(current)
    assert again["limits"]["max_blocks"] == 1 and again["nodes"]["a"]["copies"] == 1
    with pytest.raises(ValueError) as exc:
        board.measure(current | {"parts": [part(unknown_user_input=True)]})
    assert "parts[1]" in str(exc.value) and "unknown_user_input" not in str(exc.value)
    with pytest.raises(ValueError) as exc:
        board.measure(current | {"patch": [{"id": "a", "size": [True, 2, 3]}]})
    assert "parts[0].size" in str(exc.value)


def test_offline_named_edits_preserve_existing_blueprint_digests_and_locality():
    from pathlib import Path

    from companion.architect.design import brief, compile_overview, patch_recipe

    root = Path(__file__).resolve().parents[1]
    evidence = json.loads((root / "docs/architect/evidence/verification.json").read_bytes())
    by_name = {case["name"]: case["version"] for case in evidence["additional"]}
    for name in ("日式别墅", "现代博物馆", "哥特教堂"):
        old = brief(name)
        original, summary = compile_overview(name, old)
        assert original.version == by_name[name]
        assert set(summary["projections"]) == {"front", "side", "top"}
        assert summary["connected_parts"] == 1 and not summary["disconnected_cells"]
        assert json.dumps(summary)
        before = deepcopy(old)
        new = patch_recipe(old, [{"id": "roof", "material": "gold_block"}])
        assert old == before and new != old
        revised, latest = compile_overview(name, new)
        lo, hi = latest["components"]["roof"]["bounds"]
        diff = original.diff(revised)
        assert diff
        for position, (_, material) in diff.items():
            assert material == "gold_block"
            assert all(a <= p <= b for a, p, b in zip(lo, position, hi, strict=True))


def test_assembly_primitive_equivalence():
    for op, width, h, expect in (
        ("ogive", 11, 14, ogive(11, 13)),
        ("tracery", 13, 13, tracery(13)),
        ("bezier", 13, 13, bezier((0, 0, 0), (4, 9, 0), (12, 3, 0))),
        ("line", 13, 13, bezier((0, 0, 0), (12, 3, 0))),
    ):
        item = part(shape=op, size=[width, h, 1])
        if op in ("bezier", "line"):
            item["points"] = [[0, 0, 0], [12, 3, 0]]
            if op == "bezier":
                item["points"].insert(1, [4, 9, 0])
        bp = compile_recipe("profile", {"parts": [item]})
        assert bp.blocks.keys() == set(expect)


def test_projection_is_compact_and_locates_first_rotated_copy():
    from companion.architect.design import projection

    plan = compile_assembly(
        "h",
        {
            "parts": [
                group("a", size=[8, 8, 8], at=[100, 0, 30], turns=1, repeat=3, offset=[35, 0, 0]),
                part(id="glazing", parent="a", size=[5, 7, 1], material="glass"),
                part(id="lamp", parent="a", at=[0, 0, 2], material="glowstone"),
            ]
        },
    )
    for view in ("front", "back", "top", "side"):
        result = projection(plan, view)
        assert len(result["rows"]) <= 20 and len(result["rows"][0]) <= 32
    assert projection(plan, "side", "glazing")["rows"] == ["GGGGG"] * 7
    assert projection(plan, "top", "lamp")["rows"] == ["*"]
    with pytest.raises(ValueError):
        projection(plan, "unknown")


def test_resume_ids_are_safe_stable_and_bounded_even_for_full_recipe():
    from companion.architect.briefing import compact, resume

    d = Draft()
    parts = [part(id=f"p{i:031}", at=[i, 0, 0]) for i in range(256)]
    long_id = parts[-1]["id"]
    summary = resume(d, {"parts": parts}, f"调整 {long_id}")
    assert summary["focus"] == long_id and len(summary["ids"]) == 256
    assert len(compact(summary).encode()) <= 12 * 1024
    assert summary["samples"][long_id]["first"] == ((255, 0, 0), (255, 0, 0))
    legacy = {"parts": [part(), part(id="part_1", at=[1, 0, 0])]}
    result = resume(d, legacy, "微调")
    assert result["ids"] == ["part_2", "part_1"] and result["assigned_ids"] == 1
    assert "id" not in legacy["parts"][0]
    assert compile_recipe(d.plan.blueprint.name, legacy).version == d.plan.blueprint.version
    assert resume(Draft(), legacy, "微调")["revision"] == result["revision"]


def test_catalogue_is_bounded_and_private_inputs_do_not_appear_in_evidence():
    from companion.architect.briefing import compact, evidence
    from companion.architect.landmarks import CATALOGUE, identify

    for ref in CATALOGUE:
        item = evidence(ref)
        assert item["name"] == ref.name and "https://" in compact(item)
        assert len(compact(item).encode()) <= 4096
    custom = evidence(identify("private-name 方塔 8x34x9"))
    assert "private-name" not in compact(custom) and custom["size_m"] == [8, 34, 9]
