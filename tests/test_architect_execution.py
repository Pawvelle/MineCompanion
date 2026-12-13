"""Local integrated-server transport is mocked here. This suite never discovers a game."""

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import replace

import httpx
import pytest

from companion.architect import agent
from companion.architect.archive import Archive
from companion.architect.blueprint import Blueprint
from companion.architect.executor import Controls, execute
from companion.architect.game import FabricGame, GameError
from companion.architect.site import Plan, locate, survey
from companion.config import load_settings
from companion.controller import ApplicationController


class MockServer:
    def __init__(self):
        self.calls = []
        self.blocks = {}
        self.editable = True
        self.unknown = False
        self.protected = False
        self.entity = False
        self.fail = False
        self.dimension = "minecraft:overworld"

    def __call__(self, request):
        route = request.url.path
        data = json.loads(request.content)
        self.calls.append(route)
        assert data["world"] == "test"
        if route == "/info":
            return httpx.Response(
                200,
                json=dict(
                    world="test",
                    saveKey="s",
                    dimension=self.dimension,
                    player=[0, 1, 0],
                    min_y=-64,
                    max_y=319,
                    can_write=self.editable,
                    data_version=4786,
                    materials=["stone"],
                ),
            )
        if route == "/survey":
            rows = [
                [x, 0, z, "grass_block", "plains", False]
                for x in range(data["x"], data["x"] + data["width"])
                for z in range(data["z"], data["z"] + data["depth"])
            ]
            return httpx.Response(200, json={"columns": rows})
        if route == "/read":
            cells = []
            for x, y, z in data["positions"]:
                material = self.blocks.get((x, y, z), "air" if y else "grass_block[snowy=false]")
                cells.append([x, y, z, material, self.protected, self.entity, 0, 15])
            return httpx.Response(200, json={"blocks": [] if self.unknown else cells})
        if route == "/authorize":
            return httpx.Response(200, json={"authorized": True})
        assert route == "/apply"
        if self.fail and len(self.blocks) >= 256:
            return httpx.Response(409, json={"error": "block_changed"})
        for x, y, z, before, after in data["changes"]:
            assert self.blocks.get((x, y, z), "air") in (before, after)
            self.blocks[x, y, z] = after
        return httpx.Response(200, json={"changed": len(data["changes"])})


@pytest.fixture
async def setup(tmp_path):
    server = MockServer()
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1", transport=httpx.MockTransport(server)
    ) as http:
        game = FabricGame(http, "test")
        site = await survey(game, 22)
        blocks = {(x, 0, z): "stone" for x in range(17) for z in range(17)}
        bp = Blueprint("Mock 测试", "mock", blocks)
        db = Archive(tmp_path)
        db.save(bp, {})
        yield server, game, locate(bp, site), db, ApplicationController()


@pytest.mark.parametrize(
    "reason",
    [
        "entity",
        "protected",
        "unknown",
        "permission",
        "dimension",
        "version",
        "range",
        "material",
        "identity",
        "changed",
        "empty",
    ],
)
async def test_no_unauthorized_world_changes(setup, reason):
    server, game, plan, db, ctrl = setup
    approved = plan.approval()
    if reason == "permission":
        server.editable = False
    elif reason == "dimension":
        server.dimension = "nether"
    elif reason == "changed":
        server.blocks[plan.origin] = "chest"
    elif reason == "version":
        plan = replace(plan, blueprint=Blueprint("new", "mock", {(0, 0, 0): "stone"}))
    elif reason == "range":
        plan = replace(plan, origin=(500, 60, 30))
    elif reason == "identity":
        plan = replace(plan, world=replace(plan.world, world="other"))
    elif reason == "empty":
        approved = ""
    elif reason == "material":
        plan = replace(plan, blueprint=Blueprint("new", "mock", {(0, 0, 0): "glass"}))
        approved = plan.approval()
    else:
        setattr(server, reason, True)
    with pytest.raises(GameError):
        await execute(ctrl, game, plan, approved, db, Controls())
    assert "/apply" not in server.calls and "/authorize" not in server.calls


@pytest.mark.parametrize("mode", ["pause", "cancel", "failure", "generation"])
async def test_partial_reopen_recheck_and_rollback(setup, mode):
    server, game, p, db, ctrl = setup
    controls = Controls()

    def interrupt(phase, done, total):
        if done == 256:
            if mode == "generation":
                ctrl.scheduler.generation += 1
            elif mode == "failure":
                server.fail = True
            else:
                setattr(controls, mode, True)

    call = execute(ctrl, game, p, p.approval(), db, controls, on_progress=interrupt)
    if mode == "failure":
        with pytest.raises(GameError):
            await call
        server.fail = False
    else:
        assert (await call)["phase"] == ("paused" if mode == "pause" else "cancelled")
    assert len(server.blocks) == 256
    assert ctrl.scheduler is None
    version = db.history()[0][1]
    bp, _ = db.load(version)
    restored = Plan.restore(bp, await game.info(), db.latest(version))
    assert restored.key == p.key
    with pytest.raises(GameError):
        Plan.restore(bp, replace(p.world, world="other"), db.latest(version))
    next_world = replace(p.world, world="reopened", resumed=frozenset([p.key]))
    rebound = Plan.restore(bp, next_world, db.latest(version))
    assert rebound.key == p.key and rebound.approval() != p.approval()
    report = await execute(ctrl, game, restored, p.approval(), db, Controls())
    assert report["checked"] == 289 and report["mismatches"] == 0 and report["light"]
    with pytest.raises(GameError):
        await execute(ctrl, game, p, p.approval(), db, Controls(), rollback=True)
    server.blocks[p.origin] = "air"
    with pytest.raises(GameError, match="外部移除"):
        await execute(ctrl, game, p, p.approval(True), db, Controls(), rollback=True)
    server.blocks[p.origin] = "glass"
    with pytest.raises(GameError):
        await execute(ctrl, game, p, p.approval(True), db, Controls(), rollback=True)
    server.blocks[p.origin] = "stone"
    result = await execute(ctrl, game, p, p.approval(True), db, Controls(), rollback=True)
    assert result["phase"] == "reverted" and set(server.blocks.values()) == {"air"}
    server.blocks[p.origin] = "stone"
    with pytest.raises(GameError, match="计划已关闭"):
        await execute(ctrl, game, p, p.approval(True), db, Controls(), rollback=True)
    assert server.blocks[p.origin] == "stone"
    assert "architect_batch" not in ctrl.registry.skills


async def test_unknown_or_water_excludes_site(setup):
    _, game, p, _, _ = setup
    site = await survey(game, 22)
    for col in site.columns:
        site.columns[col] = replace(site.columns[col], ground="water")
    with pytest.raises(GameError):
        locate(p.blueprint, site)
    site.columns.clear()
    with pytest.raises(GameError):
        locate(p.blueprint, site)


async def test_preapproval_selection_and_archive_actions(setup, monkeypatch):
    server, game, plan, db, controller = setup

    @asynccontextmanager
    async def connect():
        yield game

    monkeypatch.setattr(agent, "connect", connect)
    architect = agent.Architect(controller, db)
    site = await survey(game, 22)
    server.entity = True
    blocked = await architect.place(agent.Project(plan.blueprint, {}), site)
    assert blocked.plan is None and not blocked.allowed
    server.entity = False
    server.blocks[plan.origin] = "glass"
    project = await architect.place(blocked, site)
    assert project.allowed and not project.reversible
    assert plan.origin not in project.plan.targets()
    assert "/authorize" not in server.calls and "/apply" not in server.calls
    await architect.run(project, project.plan.approval(), Controls(), False)
    assert not project.allowed and project.reversible
    archived = await architect.reopen(plan.blueprint.version)
    report = archived.meta["last_result"]
    assert report["verified"]["checked"] == 289 and "zones" in report["lighting"]
    assert archived.reversible and not archived.allowed
    await architect.run(archived, archived.plan.approval(True), Controls(), True)
    assert not archived.allowed and not archived.reversible
    closed = await architect.reopen(plan.blueprint.version)
    assert not closed.allowed and not closed.reversible
    assert closed.meta["last_result"]["reverted"]["checked"] == 289


async def test_older_build_remains_visible_after_hundreds_of_designs(setup):
    _, _, plan, db, _ = setup
    db.save(plan.blueprint, {"source": "before"})
    db.stage(plan)
    db.record(plan.key, "paused", changed=0)
    for i in range(202):
        db.save(Blueprint(str(i), "mock", {(0, 0, 0): "stone"}), {})
    db.save(plan.blueprint, {"source": "after"})
    assert db.entries()[0][3:] == (plan.key, "paused")
    assert len(db.entries(1)) == 3
    assert db.latest(plan.blueprint.version)["meta"]["source"] == "before"


async def test_missing_recovery_database_blocks_preflight(setup, tmp_path):
    server, game, plan, _, controller = setup
    empty = Archive(tmp_path / "missing")
    with pytest.raises(ValueError, match="施工档案"):
        await execute(controller, game, plan, plan.approval(), empty, Controls())
    assert "/authorize" not in server.calls and not server.blocks


async def test_verified_plan_rejects_replay_from_stale_snapshot(setup):
    server, game, plan, db, controller = setup
    approved = plan.approval()
    await execute(controller, game, plan, approved, db, Controls())
    server.calls.clear()
    with pytest.raises(GameError, match="已完成验收"):
        await execute(controller, game, plan, approved, db, Controls())
    assert "/authorize" not in server.calls and "/apply" not in server.calls
    result = await execute(
        controller, game, plan, plan.approval(True), db, Controls(), rollback=True
    )
    assert result["phase"] == "reverted"


@pytest.mark.parametrize("rollback", [False, True])
async def test_project_version_cannot_drift_from_plan(setup, monkeypatch, rollback):
    server, game, plan, db, controller = setup

    @asynccontextmanager
    async def connect():
        yield game

    monkeypatch.setattr(agent, "connect", connect)
    if rollback:
        await execute(controller, game, plan, plan.approval(), db, Controls())
    project = agent.Project(
        Blueprint("修订", "mock", {(0, 0, 0): "stone"}),
        {},
        plan=plan,
        activity=db.phases(plan.key),
    )
    server.calls.clear()
    with pytest.raises(GameError, match="蓝图"):
        await agent.Architect(controller, db).run(
            project, plan.approval(rollback), Controls(), rollback
        )
    assert not project.allowed and not project.reversible
    assert not server.calls


@pytest.mark.parametrize("rollback", [False, True])
async def test_readback_divergence_never_issues_a_receipt(setup, rollback):
    server, game, plan, db, controller = setup
    if rollback:
        await execute(controller, game, plan, plan.approval(), db, Controls())

    def alter_world(phase, done, total):
        if phase == "回读验收":
            server.blocks[plan.origin] = "glass"

    with pytest.raises(GameError, match="1 格与目标不同"):
        await execute(
            controller,
            game,
            plan,
            plan.approval(rollback),
            db,
            Controls(),
            rollback=rollback,
            on_progress=alter_world,
        )
    phases = db.phases(plan.key)
    assert {"mismatches", "failed"} <= phases
    assert ("reverted" if rollback else "verified") not in phases
    assert controller.scheduler is None


async def test_survival_and_architect_exclude_each_other_during_start_and_cleanup(setup):
    server, game, _, _, controller = setup
    config = load_settings("lite", None, {})
    controller.runner = asyncio.create_task(asyncio.sleep(0))
    with pytest.raises(GameError, match="停止生存伙伴"):
        async with controller.architect_session(game):
            pytest.fail("Architect took over during Companion startup")
    await controller.runner
    async with controller.architect_session(game) as scheduler:
        with pytest.raises(ValueError, match="建筑任务"):
            await controller.start(config)
        with pytest.raises(GameError):
            async with controller.architect_session(game):
                pytest.fail("A second build took over")
        assert controller.scheduler is scheduler
    assert controller.scheduler is None and not scheduler.is_current(0)
    assert "/authorize" not in server.calls and "/apply" not in server.calls
