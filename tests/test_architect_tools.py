"""In-process protocol tests using real local geometry and QImage, synthetic surveys only."""

import asyncio
import base64
import hashlib
import json
import threading
from dataclasses import replace

import pytest

from companion.architect import tools
from companion.architect.agent import Project
from companion.architect.blueprint import PALETTE, Blueprint
from companion.architect.game import World
from companion.architect.landmarks import identify
from companion.architect.sdk import SDK_NOTES
from companion.architect.site import Surface, Survey
from companion.architect.tool_artifacts import Artifacts
from companion.architect.tools import ArchitectTools

SOURCE = SDK_NOTES["example"]


def _survey():
    world = World(
        "private-world-id",
        "private-save",
        "minecraft:overworld",
        (12345, 72, -12345),
        -64,
        319,
        True,
        frozenset(PALETTE),
    )
    cells = {
        (12345 + x, -12345 + z): Surface(68 + (x + 28) // 7, "stone", "plains", False)
        for x in range(-28, 29)
        for z in range(-28, 29)
    }
    cells.pop((12345, -12345))
    cells[12346, -12345] = Surface(72, "stone", "plains", False, entity=True)
    return Survey(world, cells, 28, source="/private/location")


async def _ok(service, name, /, **args):
    reply = await service.call(name, args)
    assert reply["ok"], reply
    return reply["result"]


async def _rejected(service, name, /, **args):
    reply = await service.call(name, args)
    assert not reply["ok"] and reply["code"] != "internal", reply
    return reply["code"]


async def _render(service, view="iso", **kwargs):
    response = await service.call(
        "render_blueprint", dict(revision=service.revision, view=view, **kwargs)
    )
    assert response["ok"], response
    prefix, data = response["_images"][0].split(",")
    assert prefix == "data:image/png;base64"
    png = base64.b64decode(data, validate=True)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert response["result"]["png_sha256"] == hashlib.sha256(png).hexdigest()
    return png


async def test_strict_definitions_credentials_and_budget(tmp_path, monkeypatch):
    events = []
    service = ArchitectTools("A", tmp_path, request="廊架", on_event=events.append)
    definitions = service.definitions()
    names = {row["name"] for row in definitions}
    assert len(definitions) == len(names)
    assert not {"exec", "shell", "write_world", "approve", "architect_batch"} & names
    assert all(row["inputSchema"]["additionalProperties"] is False for row in definitions)
    assert await _rejected(service, "get_task_status", task_id="B") == "schema"
    assert await _rejected(service, "submit_blueprint", revision=0, summary="x") == "schema"
    assert await _rejected(service, "compile_program", name="../file", program=SOURCE) == "schema"
    await _rejected(service, "compile_program", name="X", program="open('DO_NOT_LOG')")
    await _rejected(service, "write_world", token="DO_NOT_LOG")
    assert "DO_NOT_LOG" not in json.dumps(events)
    assert not list(tmp_path.iterdir())
    assert (await _ok(service, "get_terrain_summary")) == {"available": False}
    assert "palette" in await _ok(service, "get_design_sdk")
    assert (await _ok(service, "get_task_status"))["can_authorize"] is False
    monkeypatch.setattr(tools, "MAX_CALLS", 1)
    assert await _rejected(service, "get_task_status") == "budget"
    assert service.events == events
    assert {row["status"] for row in events} == {"started", "completed", "failed"}


async def test_program_inspect_render_revise_submit_and_resume(tmp_path):
    service = ArchitectTools("A", tmp_path, request="廊架")
    first = await _ok(service, "compile_program", name="廊架", program=SOURCE)
    rev = first["revision"]
    assert first["blocks"] == 142
    assert (await _ok(service, "read_program", revision=rev))["text"] == SOURCE
    portal = await _ok(service, "inspect_blueprint", revision=rev, focus="beam", view="side")
    assert portal["component"]["shape"] == "box"
    assert portal["declaration"]["material"] == "oak_planks"
    await _rejected(service, "submit_blueprint", revision=rev, summary="提交")
    await _render(service, "front", focus="beam")
    await _rejected(service, "submit_blueprint", revision=rev, summary="提交")
    views = [await _render(service, v) for v in ("iso", "front", "side", "top", "section")]
    assert len(set(views)) == len(views)
    await _rejected(service, "patch_program", revision=rev, old="pier", new="x")
    await _rejected(service, "patch_program", revision=rev, old="gold_block", new="bad")
    await _rejected(service, "compile_program", name="过期", program=SOURCE)
    assert service.revision == rev
    second = await _ok(service, "patch_program", revision=rev, old="gold_block", new="glass")
    assert second["changed"] == 1
    await _rejected(service, "inspect_blueprint", revision=rev)
    await _rejected(service, "submit_blueprint", revision=service.revision, summary="修改")
    await _render(service, "changes")
    png = await _render(service)
    final = await _ok(service, "submit_blueprint", revision=service.revision, summary="更换顶饰")
    assert not final["world_authorized"]
    await _rejected(service, "submit_blueprint", revision=service.revision, summary="重复")
    submission = service.submission
    assert submission.plan is None and submission.recipe == {}
    assert submission.assembly["connected_parts"] == 1
    assert len(submission.assembly["projections"]) == 3
    files = submission.artifacts
    assert (tmp_path / files["renders"][-1]["file"]).read_bytes() == png
    manifest = json.loads((tmp_path / files["manifest"]).read_text())
    assert manifest["world_authorized"] is False
    assert manifest["materials"]["glass"] == 1
    assert manifest["components"]["cap"]["shape"] == "put"
    assert manifest["version"] == submission.blueprint.version
    assert (tmp_path / files["source"]).read_text() == submission.program
    assert len(list(tmp_path.glob("*.drawing.txt"))) == 2
    packed = json.loads((tmp_path / files["blueprint"]).read_text())
    assert Blueprint.unpack(packed).version == manifest["version"]

    prior = Project(submission.blueprint, dict(program=submission.program))
    other = ArchitectTools("B", tmp_path / "next", request="续改", prior=prior)
    status = await _ok(other, "get_task_status")
    assert status["revision"] != submission.revision and not status["rendered"]
    await _rejected(other, "read_program", revision=submission.revision)
    changed = await _ok(
        other, "patch_program", revision=other.revision, old="glass", new="gold_block"
    )
    assert changed["changed"] == 1
    malicious = replace(prior, meta={"program": SOURCE})
    bad = ArchitectTools("C", tmp_path / "broken", request="续改", prior=malicious)
    await _rejected(bad, "get_task_status")
    assert not bad.revision


async def test_recipe_contract_patch_and_disconnected_geometry(tmp_path):
    service = ArchitectTools("A", tmp_path, request="设计试验")
    recipe = {
        "parts": [
            dict(id="pad", shape="box", at=[0, 0, 0], size=[3, 1, 3], material="stone"),
            dict(id="cap", shape="box", at=[1, 3, 1], size=[1, 1, 1], material="glass"),
        ]
    }
    await _rejected(service, "compile_recipe", name="层", recipe='{"parts":[],"parts":[]}')
    await _rejected(
        service, "compile_recipe", name="层", recipe=json.dumps(recipe | {"world": True})
    )
    first = await _ok(service, "compile_recipe", name="层", recipe=json.dumps(recipe))
    assert first["metrics"]["disconnected_cells"] == 1
    assert first["metrics"]["detached_examples"] == [(1, 3, 1)]
    await _render(service)
    await _rejected(service, "submit_blueprint", revision=service.revision, summary="检查")
    changed = await _ok(
        service,
        "modify_components",
        revision=service.revision,
        changes='[{"id":"cap","at":[1,1,1]}]',
    )
    assert changed["changed"] == 2 and changed["metrics"]["disconnected_cells"] == 0
    await _render(service)
    await _ok(service, "submit_blueprint", revision=service.revision, summary="支撑就位")
    assert service.submission.recipe["parts"][1]["at"] == [1, 1, 1]
    assert not service.submission.program


async def test_scoped_survey_real_algorithm_candidate_render_and_revision_invalidation(tmp_path):
    survey = _survey()
    service = ArchitectTools("T", tmp_path, request="坡地廊架", survey=survey)
    summary = await _ok(service, "get_terrain_summary", kind="slope")
    assert summary["stats"]["unknown"] == 1
    assert len(summary["map"]) <= 16
    region = await _ok(service, "inspect_region", x=0, z=0, width=2, depth=1)
    assert region["rows"][0][0] == ["unknown"]
    assert region["rows"][0][1][0] == "block_entity"
    await _rejected(service, "inspect_region", x=28, z=0, width=2, depth=1)
    await _rejected(service, "inspect_region", x=False, z=0, width=1, depth=1)
    await _ok(service, "compile_program", name="廊架", program=SOURCE)
    await _render(service)
    await _rejected(service, "submit_blueprint", revision=service.revision, summary="检查")
    result = await _ok(service, "find_candidate_sites", revision=service.revision)
    assert len(result["sites"]) == 3
    assert result["sites"][0]["foundation"] > 0
    output = json.dumps([summary, region, result])
    for secret in ("12345", "private-world-id", "private-save", "/private/location"):
        assert secret not in output
    await _render(service, "site", site=1)
    await _ok(service, "patch_program", revision=service.revision, old="gold_block", new="stone")
    await _render(service)
    await _rejected(service, "submit_blueprint", revision=service.revision, summary="过期候选")
    current = await _ok(service, "find_candidate_sites", revision=service.revision)
    await _ok(service, "submit_blueprint", revision=service.revision, summary="已选择场地", site=1)
    plan = service.submission.plan
    assert plan.blueprint == service.submission.blueprint
    assert plan.stats["rotation"] == current["sites"][1]["rotation"]
    assert plan.preview().blocks != plan.blueprint.blocks


async def test_reference_and_impossible_survey(tmp_path):
    reference = identify("巴黎圣母院")
    reference = replace(reference, description="INJECTED_DESCRIPTION")
    service = ArchitectTools(
        "T",
        tmp_path,
        request="参考审查",
        reference=reference,
        survey=replace(_survey(), columns={}),
    )
    data = await _ok(service, "get_building_reference")
    assert "INJECTED_DESCRIPTION" not in str(data)
    assert data["evidence"]["size_m"] == [48, 96, 127]
    drawing = await _ok(service, "compile_program", name="巴黎圣母院", program=SOURCE)
    assert not drawing["checks"]["独立参考"]
    await _render(service)
    await _rejected(service, "find_candidate_sites", revision=service.revision)
    assert service.submission is None


async def test_thread_cancel_timeout_and_late_result(monkeypatch, tmp_path):
    for mode in ("cancel", "timeout"):
        started = threading.Event()
        resume = threading.Event()
        service = ArchitectTools(mode, tmp_path / mode, request="廊架")
        original = service._run

        def blocked(*args):
            result = original(*args)
            started.set()
            assert resume.wait(3)
            return result

        monkeypatch.setattr(service, "_run", blocked)
        monkeypatch.setattr(tools, "TIMEOUT", 0.08 if mode == "timeout" else 3)
        pending = asyncio.create_task(
            service.call("compile_program", dict(name="廊架", program=SOURCE))
        )
        assert await asyncio.to_thread(started.wait, 2)
        if mode == "cancel":
            service.cancel()
            resume.set()
        result = await pending
        resume.set()
        assert result["code"] == ("timeout" if mode == "timeout" else "cancelled")
        assert await _rejected(service, "get_task_status") == "cancelled"
        assert not service.revision and service.submission is None
        assert not list((tmp_path / mode).iterdir())


def test_workspace_scope_exclusive_writes_and_symlinks(tmp_path):
    directory = tmp_path / "session"
    workspace = Artifacts(directory)
    outside = tmp_path / "outside"
    outside.write_text("original")
    with pytest.raises(ValueError):
        workspace.save("../outside", b"overwrite")
    with pytest.raises(ValueError):
        workspace.save("too-large.txt", b"0" * (6 << 20))
    try:
        (directory / "existing.txt").symlink_to(outside)
    except OSError:
        pytest.skip("local filesystem cannot make symbolic links")
    with pytest.raises((OSError, ValueError)):
        workspace.save("existing.txt", b"overwrite")
    directory.rename(tmp_path / "previous")
    directory.symlink_to(tmp_path / "previous", target_is_directory=True)
    with pytest.raises(ValueError):
        Artifacts(directory)
    with pytest.raises((OSError, ValueError)):
        workspace.save("out.txt", b"new data")
    assert outside.read_text() == "original"


@pytest.mark.parametrize("suffix", [".png", ".drawing.txt", ".blueprint.json", ".review.json"])
async def test_tampering_breaks_delivery(tmp_path, suffix):
    service = ArchitectTools("T", tmp_path, request="原件校验")
    await _ok(service, "compile_program", name="廊架", program=SOURCE)
    await _render(service)
    target = next(tmp_path.glob("*" + suffix))
    content = target.read_bytes()
    target.write_bytes(b"!" + content[1:])
    await _rejected(service, "submit_blueprint", revision=service.revision, summary="校验")
    assert service.submission is None
    assert not list(tmp_path.glob("*.manifest.json"))


async def test_single_render_replayed_only_for_exact_revision_and_verified_bytes(tmp_path):
    service = ArchitectTools("task", tmp_path, request="廊架", max_calls=8)
    assert (await _ok(service, "get_task_status"))["calls_left"] == 7
    rev = (await _ok(service, "compile_program", name="拱廊", program=SOURCE))["revision"]
    image = await _render(service)
    assert image == await _render(service)
    assert service.events[-1]["result"]["reused"]
    assert len(list(tmp_path.glob("*.png"))) == 1
    await _rejected(service, "compile_program", revision=rev, name="拱廊", program=SOURCE)
    assert service.revision == rev
    frame = next(tmp_path.glob("*.png"))
    frame.write_bytes(b"!" + image[1:])
    await _rejected(service, "render_blueprint", revision=rev)
    await _ok(service, "patch_program", revision=rev, old="gold_block", new="glass")
    response = await service.call("render_blueprint", {"revision": service.revision})
    assert response["ok"] and not response["result"].get("reused") and response["calls_left"] == 0
    assert await _rejected(service, "get_task_status") == "budget"


async def test_pinned_contracts_and_prefetch_without_consuming_tools(tmp_path, monkeypatch):
    from companion.architect.sdk import compile_program

    bp = compile_program("拱廊", SOURCE).blueprint
    prior = Project(bp, {"program": SOURCE})
    service = ArchitectTools("task", tmp_path, request="廊架", prior=prior, max_calls=8)
    await service.prepare_prior()
    assert not service.events
    monkeypatch.delitem(tools.CONTRACTS, "get_task_status")
    assert "get_task_status" in {item["name"] for item in service.session_definitions()}
    assert (await _ok(service, "get_task_status"))["calls_left"] == 7
    assert len(list(tmp_path.glob("*.drawing.txt"))) == 1
