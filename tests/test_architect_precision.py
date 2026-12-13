"""Real local geometry and archive with a MockController. No game or paid model."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from companion.architect.agent import Architect, fit
from companion.architect.archive import Archive
from companion.architect.atelier import Elevation, Layout, selection
from companion.architect.blueprint import Blueprint
from companion.architect.design import brief, compile_recipe
from companion.architect.landmarks import identify
from companion.architect.precision import detail, evaluate, ground_access
from companion.mock_controller import MockController

EVIDENCE = Path(__file__).resolve().parents[1] / "docs/architect/high-fidelity"
REF = identify("巴黎圣母院")


@pytest.fixture(scope="module")
def project():
    return fit(REF, 144, None)


def test_real_study_matches_isolated_binary_and_trial_digest(project):
    bp = project.blueprint
    assert bp.size == (72, 144, 190) and len(bp.blocks) == 130722
    assert project.meta["review"]["passed"] and len(project.meta["parts"]) == 14
    assert sum(part["count"] for part in project.meta["parts"].values()) == len(bp.blocks)
    assert project.meta["layout"]["survey"]["rose"] == 9.7
    assert project.meta["evidence"]["sources"]["P"] in REF.sources
    assert project.meta["review"]["reference_audit"]["passed"]
    assert (
        bp.version
        == Blueprint.unpack(json.loads((EVIDENCE / "blueprints/final.json").read_bytes())).version
    )
    receipt = json.loads((EVIDENCE / "verification.json").read_bytes())[-1]
    assert bp.version == receipt["version"] and receipt["trial"] == "B5"
    assert not project.allowed


@pytest.mark.parametrize("height", [120, 166, 178, 185, 191, 192])
def test_resolution_scale_has_no_disconnected_portal_trim(height):
    p = fit(REF, height, None)
    assert p.blueprint.size[1] == height
    assert p.meta["review"]["passed"]
    assert bool(p.meta["adjustments"]) == (height in {166, 178, 185, 191})


def test_old_path_still_available_and_scale_is_explicit():
    assert len(fit(REF, 64, None).blueprint.blocks) == 15998
    with pytest.raises(ValueError, match="192"):
        fit(REF, 193, None)
    measured = Elevation.paris(REF)
    with pytest.raises(ValueError):
        Layout.solve(REF, 144, replace(measured, nave_length=4))
    assert Layout.solve(REF, 144, replace(measured, nave_length=59)).transept[0] == 88


def test_blocked_entrances_are_not_hidden_by_an_open_apron(project):
    bp = project.blueprint
    cells = dict(bp.blocks)
    for y in (1, 2):
        for x in (25, 46):
            cells.pop((x, y, 0), None)
        for x in range(8, 64):
            if abs(x - 35.5) > 5:
                cells.setdefault((x, y, 5), "dark_oak_planks")
    broken = Blueprint(bp.name, bp.method, cells)
    assert ground_access(broken)["west"] == [False, True, False]
    assert not evaluate(broken)["passed"]


def test_ground_and_independent_checks_do_not_imply_each_other():
    old = Blueprint.unpack(json.loads((EVIDENCE / "blueprints/iteration-3.json").read_bytes()))
    check = evaluate(old)
    assert check["reference_audit"]["passed"]
    assert not check["passed"] and not check["checks"]["三门通向交叉厅"]


async def test_local_recolour_is_exact_and_rotated_snapshot_has_no_stale_mask(tmp_path):
    agent = Architect(MockController(), Archive(tmp_path))
    p = await agent.prepare("landmark", "巴黎圣母院", 144, use_site=False)
    loaded = await agent.reopen(p.blueprint.version)
    key = "west/rose"
    pts = selection(loaded.blueprint, loaded.meta, key)
    assert len(detail(p.blueprint, p.meta, key).blocks) == len(pts)
    expected = {q for q in pts if p.blueprint.blocks[q] == "lapis_block"}
    edited = await agent.revise_part(loaded, key, "lapis_block", "blue_concrete")
    assert expected and set(edited.blueprint.diff(p.blueprint)) == expected
    assert not edited.plan and not edited.allowed
    assert "lapis_block" in loaded.meta["parts"][key]["materials"]
    assert "lapis_block" not in edited.meta["parts"][key]["materials"]
    assert (await agent.reopen(edited.blueprint.version)).previous.version == p.blueprint.version
    moved = await agent.revise(edited, 1, True, {})
    assert moved.meta["review"] == edited.meta["review"]
    assert "spans" not in moved.meta and "parts" not in moved.meta
    with pytest.raises(ValueError):
        selection(p.blueprint, {**p.meta, "spans": "xxx"}, key)


async def test_stale_pre_transform_recipe_never_replaces_baked_blueprint(tmp_path):
    agent = Architect(MockController(), Archive(tmp_path))
    recipe = brief("日式别墅")
    bp = compile_recipe("old", recipe).transform(1, False, {"glass": "blue_concrete"})
    agent.archive.save(bp, dict(recipe=recipe, assembly={"components": {"wall": {}}}))
    old = await agent.reopen(bp.version)
    assert old.blueprint.version == bp.version and "recipe" not in old.meta
    with pytest.raises(ValueError):
        await agent.patch(old, [{"id": "roof", "material": "stone"}])


async def test_invalid_reference_design_kept_as_unapproved_draft(tmp_path):
    agent = Architect(MockController(), Archive(tmp_path))
    spec = {
        "parts": [dict(id="block", shape="box", at=[1, 0, 0], size=[2, 2, 2], material="stone")]
    }
    p = await agent.prepare("design", "mock", 144, recipe=spec, reference=REF, use_site=False)
    assert not p.meta["review"]["passed"] and "evidence" in p.meta
    edit = await agent.patch(p, [{"id": "block", "at": [0, 0, 0]}])
    assert edit.previous.version == p.blueprint.version and not edit.allowed
