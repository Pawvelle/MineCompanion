"""Domain orchestration, offline designs and an explicit mock of the Codex transport."""

import asyncio
import json
from dataclasses import replace

import pytest

from companion.architect import backends
from companion.architect.agent import Architect
from companion.architect.archive import Archive
from companion.architect.backends import CodexBackend, DeterministicBackend, Request
from companion.architect.codex import CodexError
from companion.architect.harness import Harness
from companion.architect.sdk import SDK_NOTES
from companion.architect.tasks import Task
from companion.client import GameError
from companion.mock_controller import MockController


def test_checkpoint_invalidation_and_limits(tmp_path):
    task = Task("廊架", "offline", "design", 24)
    task.begin()
    with pytest.raises(ValueError):
        task.advance("authorization")
    for name in ("planning", "modeling", "preview", "review", "archive"):
        task.done()
        task.advance(name)
    task.done()
    task.advance("modeling")
    assert task.completed == ["requirement", "planning"]
    task.begin("第二轮")
    with pytest.raises(asyncio.CancelledError):
        task.guard(1)
    for _ in range(1000):
        task.log("tool", "x" * 2000)
    task.save(tmp_path)
    restored = Task.read(tmp_path, task.id)
    assert len(restored.events) == 128 and restored.status == "interrupted"
    assert restored.feedback == ["第二轮"]
    with pytest.raises(ValueError):
        Task.read(tmp_path, "../secret")
    with pytest.raises(ValueError):
        replace(task, id="../tmp").save(tmp_path)


@pytest.fixture
def runner(tmp_path):
    return Harness(Architect(MockController(), Archive(tmp_path)))


async def test_free_design_and_offline_generation(runner):
    req = Request("design", "现代博物馆", 64, survey=False)
    result = await runner.design(DeterministicBackend(), req)
    assert not result.allowed and result.meta["recipe"]
    assert result.meta["backend"] == "offline"
    task = Task.recent(runner.root)[0]
    assert "survey" not in task.completed
    assert task.status == "preview" and not task.thread and "approval" not in task.context
    other = Harness(Architect(MockController(), Archive(runner.root)))
    assert (await other.recover(task.id)).blueprint.version == result.blueprint.version
    with pytest.raises(ValueError):
        await runner.design(DeterministicBackend(), replace(req, resume=task.id))
    with pytest.raises(ValueError):
        await runner.design(CodexBackend({}), Request("import", "/local.nbt", 24))


async def test_cancel_and_old_callback_cannot_publish(runner):
    entered = asyncio.Event()
    callbacks = []

    class Hanging:
        name = "test"

        async def design(self, design):
            callbacks.append(design.emit)
            entered.set()
            await asyncio.Event().wait()

    req = Request("design", "廊架", 16, False)
    job = asyncio.create_task(runner.design(Hanging(), req))
    await entered.wait()
    with pytest.raises(GameError):
        await runner.design(DeterministicBackend(), req)
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    callbacks[0](dict(type="thread/ready", thread_id="stale"))
    task = Task.recent(runner.root)[0]
    assert not task.thread and not task.version and task.status == "cancelled"


async def test_mock_native_round_recovery_and_submission(runner, monkeypatch):
    class MockClient:
        def __init__(self, executable, workspace, *, on_event):
            self.event = on_event

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def run(self, prompt, **params):
            self.event(dict(type="thread/ready", thread_id="example"))
            self.event(dict(type="item/reasoning/summaryTextDelta", text="ignored_private"))
            call = params["call_tool"]
            state = (await call("get_task_status", {}))["result"]
            if not params["thread_id"]:
                assert (
                    await call("compile_program", dict(name="拱廊", program=SDK_NOTES["example"]))
                )["ok"]
                raise CodexError("budget", "Mock budget")
            assert params["thread_id"] == "example" and "改用玻璃" in prompt
            patch = await call(
                "patch_program", dict(old="gold_block", new="glass", revision=state["revision"])
            )
            assert patch["ok"]
            revision = patch["result"]["revision"]
            assert (await call("render_blueprint", dict(revision=revision)))["ok"]
            assert (await call("submit_blueprint", dict(revision=revision, summary="已修正")))["ok"]
            return {"thread_id": "example", "usage": {"totalTokens": 7}}

    monkeypatch.setattr(backends, "CodexClient", MockClient)
    monkeypatch.setattr(backends, "verify_trust", lambda *_: None)
    monkeypatch.setattr(backends, "find_codex", lambda _: "mock")
    backend = CodexBackend(dict(model="Mock", effort="low", timeout=5, max_tools=10))
    req = Request("design", "设计拱廊", 15, survey=False)
    with pytest.raises(CodexError):
        await runner.design(backend, req)
    task = Task.recent(runner.root)[0]
    assert task.status == "failed" and task.error == "budget" and not task.version
    draft = await runner.recover(task.id)
    assert draft.meta["draft"] and not draft.allowed
    result = await runner.design(
        backend, replace(req, prior=draft, resume=task.id, text="改用玻璃")
    )
    assert result.blueprint.materials["glass"] == 1
    assert result.meta["generation"] == 2 and result.previous.version == draft.blueprint.version
    assert not result.allowed and "draft" not in result.meta
    saved = (task.directory(runner.root) / "state.json").read_text()
    assert (
        "ignored_private" not in saved and json.loads(saved)["version"] == result.blueprint.version
    )
    with pytest.raises(ValueError):
        await runner.design(backend, replace(req, prior=draft, resume=task.id, text="过期"))


async def test_identical_versions_recover_their_own_receipts(runner):
    req = Request("design", "现代博物馆", 64, False)
    first = await runner.design(DeterministicBackend(), req)
    second = await runner.design(DeterministicBackend(), req)
    assert first.blueprint.version == second.blueprint.version
    assert first.meta["task_id"] != second.meta["task_id"]
    for project in (first, second):
        key = project.meta["task_id"]
        assert (await runner.recover(key)).meta["task_id"] == key
    task = Task.read(runner.root, first.meta["task_id"])
    task.version = "0" * 64
    task.save(runner.root)
    branched = await runner.select(first)
    assert branched.meta["origin_task"] == task.id
    assert branched.meta["task_id"] != task.id
    assert (
        await runner.recover(branched.meta["task_id"])
    ).blueprint.version == first.blueprint.version


async def test_interrupted_edit_recovers_exact_draft_after_log_rollover(runner):
    from companion.architect.tools import ArchitectTools

    task = Task("新建筑", "codex", "design", 24)
    task.begin()
    task.thread = "mock"
    runner.active = task
    service = ArchitectTools(
        task.id,
        task.directory(runner.root) / "workspace",
        request=task.request,
        on_event=lambda event: runner._event(task, 1, event),
    )
    assert (
        await service.call("compile_program", dict(name="新建筑", program=SDK_NOTES["example"]))
    )["ok"]
    saved = Task.read(runner.root, task.id)
    assert saved.draft["revision"] == service.revision
    assert saved.status == "interrupted"
    for _ in range(150):
        saved.log("test", "other")
    saved.save(runner.root)
    workspace = task.directory(runner.root) / "workspace"
    (workspace / ("a" * 24 + ".blueprint.json")).write_text("{}")
    draft = await runner.recover(task.id)
    assert draft.blueprint.version == saved.draft["version"]
    assert not runner.agent.archive.history()
    with pytest.raises(GameError):
        await runner.select(draft)
    restored = ArchitectTools(task.id, workspace, request=task.request, prior=draft)
    assert (await restored.call("get_task_status", {}))["ok"]
    assert (await restored.call("render_blueprint", dict(revision=restored.revision)))["ok"]
    result = await restored.call(
        "submit_blueprint", dict(revision=restored.revision, summary="确认草稿")
    )
    assert result["ok"] and not result["result"]["world_authorized"]


async def test_economy_site_selection_is_revision_scoped():
    from companion.architect.blueprint import PALETTE
    from companion.architect.game import World
    from companion.architect.model import ModelConfig, _Meter, _tool
    from companion.architect.site import Surface, Survey
    from companion.models import ModelError

    world = World(
        "hidden",
        "save",
        "overworld",
        (1000, 65, 1000),
        -64,
        319,
        True,
        frozenset(PALETTE),
        terrain=2,
    )
    site = Survey(
        world,
        {
            (x, z): Surface(63, "stone", "plains", False)
            for x in range(980, 1021)
            for z in range(980, 1021)
        },
        20,
    )
    meter = _Meter(ModelConfig())
    meter.survey = site
    args = {"parts": [dict(id="base", shape="box", at=[0, 0, 0], size=[6, 2, 4], material="stone")]}
    result = json.loads(await _tool("measure", json.dumps(args), meter))
    assert len(result["sites"]) == 3 and "hidden" not in str(result)
    chosen = json.dumps(dict(revision=result["revision"], site=1))
    assert not json.loads(await _tool("select_site", chosen, meter))["authorized"]
    assert meter.stats()["site_index"] == 1
    args["parts"][0]["size"] = [5, 2, 4]
    await _tool("measure", json.dumps(args), meter)
    assert "site_index" not in meter.stats()
    with pytest.raises(ModelError):
        await _tool("select_site", chosen, meter)


def test_archived_observatory_replay_without_network():
    import hashlib
    from pathlib import Path

    from companion.architect.formats import decode
    from companion.architect.sdk import compile_program

    root = Path(__file__).resolve().parents[1] / "docs/architect/showcase"
    record = json.loads((root / "evidence.json").read_bytes())
    source = (root / "observatory.drawing.txt").read_bytes()
    assert hashlib.sha256(source).hexdigest() == record["design"]["published_sha256"]
    source += b"\n" * record["design"]["trailing_blank_lines"]
    assert hashlib.sha256(source).hexdigest() == record["design"]["source_sha256"]
    drawing = compile_program("星潮观测馆", source.decode())
    nbt = decode((root / "observatory.nbt").read_bytes(), "observatory")
    assert drawing.blueprint.version == record["codex"]["version"]
    assert drawing.blueprint.blocks == nbt.blocks
    assert len(drawing.assembly.components) == 48 and len(nbt.blocks) == 4368


def _flat(radius=20):
    from companion.architect.blueprint import PALETTE
    from companion.architect.game import World
    from companion.architect.site import Surface, Survey

    world = World(
        "mock", "private", "overworld", (0, 65, 0), -64, 319, True, frozenset(PALETTE), terrain=2
    )
    return Survey(
        world,
        {
            (x, z): Surface(64, "stone", "plains", False)
            for x in range(-radius, radius + 1)
            for z in range(-radius, radius + 1)
        },
        radius,
    )


def test_no_implicit_landmark_downscaling():
    from companion.architect.agent import fit
    from companion.architect.landmarks import identify

    ref = identify("胡夫金字塔")
    p = fit(ref, 48, _flat())
    assert p.blueprint.size[1] == 48
    assert not p.plan and "保留原高度" in p.message


async def test_mock_cancellation_even_if_backend_returns_late(runner):
    entered = asyncio.Event()

    class Late:
        name = "mock"

        async def design(self, design):
            project = await design.draft()
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                design.emit(dict(type="thread/ready", thread_id="late"))
                return project

    job = asyncio.create_task(runner.design(Late(), Request("design", "现代大厅", 32, False)))
    await asyncio.wait_for(entered.wait(), 3)
    with pytest.raises(GameError):
        await runner.recover(runner.active.id)
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    state = Task.recent(runner.root)[0]
    assert not state.version and not state.thread and state.status == "cancelled"
    assert not runner.agent.archive.history()


async def test_mock_free_design_not_bound_to_a_mentioned_landmark(runner):
    class Mock:
        name = "mock"

        async def design(self, design):
            assert design.reference is None
            design.emit(dict(type="item/agentMessage/delta", text="已经施工"))
            design.emit(dict(type="turn/completed"))
            raise CodexError("delivery", "未提交")

    with pytest.raises(CodexError, match="未提交"):
        await runner.design(Mock(), Request("design", "受巴黎圣母院启发的现代大厅", 32, False))
    state = Task.recent(runner.root)[0]
    assert state.context["milestones"] == {"inference": True}
    assert not state.version and state.status == "failed"
    assert "已经施工" not in str(runner.updates) and "turn/" not in str(runner.updates)
    with pytest.raises(ValueError, match="多个"):
        await runner.design(Mock(), Request("landmark", "巴黎圣母院和胡夫金字塔", 32, False))


async def test_mock_frozen_config_and_real_budget_preflight(runner, monkeypatch):
    config = {"model": "Mock", "effort": "low", "max_tools": 3, "timeout": 60}

    async def scan():
        config["max_tools"] = 14
        return _flat()

    monkeypatch.setattr(runner.agent, "scan", scan)
    with pytest.raises(CodexError, match="至少需要 4"):
        await runner.design(CodexBackend(config), Request("design", "小型展台", 12))
    assert not Task.recent(runner.root)[0].thread


async def test_corrupt_checkpoint_and_draft_tampering_are_recoverable(runner):
    from companion.architect.tools import ArchitectTools

    old = await runner.design(DeterministicBackend(), Request("design", "现代大厅", 20, False))
    task = Task.read(runner.root, old.meta["task_id"])
    task.begin("调整")
    task.backend = "codex"
    task.thread = "mock"
    runner.active = task
    workspace = task.directory(runner.root) / "workspace"
    service = ArchitectTools(
        task.id,
        workspace,
        request=task.request,
        on_event=lambda e: runner._event(task, task.generation, e),
    )
    result = await service.call("compile_program", {"name": "A", "program": SDK_NOTES["example"]})
    assert result["ok"]
    source = next(workspace.glob("*.drawing.txt"))
    source.write_text(source.read_text() + "\n")
    recovered = await runner.recover(task.id)
    assert "上次交付" in recovered.message and recovered.blueprint.version == old.blueprint.version
    assert not recovered.plan and source.exists()
    damaged = replace(task, id="a" * 32, updated=0.0)
    damaged.save(runner.root)
    state = damaged.directory(runner.root) / "state.json"
    state.write_text(json.dumps(json.loads(state.read_bytes()) | {"updated": "invalid"}))
    assert [t.id for t in Task.recent(runner.root)] == [task.id]


async def test_mock_economy_selection_survives_view_change_and_rebinds_approval(
    runner, monkeypatch
):
    from companion.architect import model
    from companion.architect.executor import Controls

    site = _flat()
    searches = 0
    original = model.candidates

    def counted(*args):
        nonlocal searches
        searches += 1
        return original(*args)

    async def sample():
        return site

    async def generate(config, key, text, image, **kwargs):
        meter = model._Meter(config)
        meter.survey = kwargs["survey"]
        recipe = dict(parts=[dict(shape="box", material="stone", at=[0, 0, 0], size=[5, 2, 5])])
        first = json.loads(await model._tool("measure", json.dumps(recipe), meter))
        rev = first["revision"]
        await model._tool("select_site", json.dumps(dict(revision=rev, site=1)), meter)
        result = json.loads(
            await model._tool("measure", json.dumps(dict(revision=rev, view="side")), meter)
        )
        assert result["selected"] == 1 and result["sites"] == first["sites"]
        kwargs["on_selection"](tuple(meter.sites))
        kwargs["emit"](dict(type="model/completed"))
        return recipe, meter.stats()

    monkeypatch.setattr(runner.agent, "scan", sample)
    monkeypatch.setattr(model, "generate", generate)
    monkeypatch.setattr(model, "candidates", counted)
    backend = backends.DeepSeekBackend({}, lambda _: "mock")
    project = await runner.design(backend, Request("design", "测试", 12))
    assert searches == 1
    assert project.plan is project.choices[1]
    assert project.plan.blueprint is project.blueprint
    original_approval = project.plan.approval()
    changed = await runner.select(project, project.choices[0])
    returned = await runner.select(changed, changed.choices[1])
    assert returned.plan.origin == project.plan.origin
    assert returned.plan.approval() != original_approval
    with pytest.raises(GameError, match="场地已变"):
        await runner.execute(project, original_approval, Controls(), False)
    key = project.meta["task_id"]
    state = Task.read(runner.root, key)
    assert state.context["milestones"] == dict(
        inference=True, compiled=True, blueprint=True, reviewed=True
    )
    assert state.phase == "authorization" and "authorization" not in state.completed

    async def mock_run(project, approval, controls, rollback, *, on_progress):
        count = project.plan.count
        on_progress("施工", count, count)
        on_progress("回读验收", count, count)
        return dict(phase="verified", checked=1, mismatches=0)

    monkeypatch.setattr(runner.agent, "run", mock_run)
    with pytest.raises(GameError, match="回读"):
        await runner.execute(returned, returned.plan.approval(), Controls(), False)
    failed = Task.read(runner.root, key)
    facts = failed.context["milestones"]
    assert facts["applied"] and facts["approved"] and "verified" not in facts
    assert failed.status == "interrupted"
    await runner.select(returned, returned.choices[0])
    assert "approved" not in Task.read(runner.root, key).context["milestones"]
