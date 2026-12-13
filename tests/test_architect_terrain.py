"""Synthetic terrain and in-memory Fabric double. No discovery or live game access."""

import json
from dataclasses import replace

import httpx
import pytest

from companion.architect.archive import Archive
from companion.architect.blueprint import Blueprint, state
from companion.architect.executor import Controls, execute
from companion.architect.game import FabricGame, GameError, World
from companion.architect.site import Plan, Surface, Survey, SurveyCache, locate, survey, translate
from companion.architect.terrain import candidates
from companion.architect.terrain_states import NATURAL, transition
from companion.controller import ApplicationController

STAIR = "stone_brick_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]"
TALL = ("tall_grass[half=lower]", "tall_grass[half=upper]")
WORLD = World(
    "synthetic",
    "save",
    "overworld",
    (0, 80, 0),
    -64,
    319,
    True,
    frozenset({"stone", "stone_bricks", STAIR}),
    terrain=2,
)


def soil(y=64, cover=(), below="dirt"):
    visible = cover[-1].split("[")[0] if cover else "grass_block"
    return Surface(
        y,
        "grass_block",
        "plains",
        False,
        y + len(cover),
        visible,
        cover=cover,
        ground_state="grass_block[snowy=false]",
        below=below,
    )


def fixture_site():
    # A unique 6×6 island, isolated narrow entrance and one removable crest.
    grid = {(x, z): soil(64 + (z - 5) // 2, TALL) for x in range(4, 10) for z in range(5, 11)}
    for z in range(1, 5):
        grid[6, z] = soil(64, ("short_grass",))
    grid[8, 9] = soil(67, ("dandelion",))
    grid[5, 6] = soil(64, ("snow[layers=2]",))
    grid[8, 7] = soil(65, (), "cave_air")
    blocks = {(x, 0, z): "stone" for x in range(6) for z in range(6)}
    blocks[4, 1, 5] = STAIR
    return Survey(WORLD, grid, 12), Blueprint("测试底板", "synthetic", blocks)


@pytest.mark.parametrize(
    "block",
    [
        None,
        replace(soil(), guarded=True),
        replace(soil(), entity=True),
        replace(soil(), water_y=66),
        replace(soil(), canopy_y=75),
        replace(soil(), ground="dirt_path"),
        replace(soil(), ground="chest"),
        replace(soil(), ground="lava"),
        replace(soil(), ground="powder_snow"),
        soil(64, ("unknown",)),
        soil(64, (TALL[0],)),
        soil(64, (), "water"),
        soil(85),
    ],
)
def test_irreplaceable_column_denies_entire_footprint(block):
    site, bp = fixture_site()
    if block:
        site.columns[7, 7] = block
    else:
        site.columns.pop((7, 7))
    with pytest.raises(GameError):
        candidates(bp, site, rotations=(0,))


def test_footprint_can_preserve_hole_but_never_use_protected_cell():
    site, bp = fixture_site()
    site.columns[7, 7] = replace(soil(), ground="chest", entity=True)
    blocks = dict(bp.blocks)
    del blocks[3, 0, 2]
    plan = candidates(Blueprint(bp.name, bp.method, blocks), site, rotations=(0,))[0]
    assert not any(x == z == 7 for x, _, z in plan.targets() | dict(plan.ground))
    assert plan.stats["footprint"] == 35


def test_bridge_crest_path_and_cover_do_not_distort_body_or_escape_approval():
    site, bp = fixture_site()
    plan = locate(bp, site)
    assert plan.turns == 0 and plan.origin == (4, 67, 5)
    assert plan.blueprint is bp
    assert plan.stats["cut"] == plan.stats["bridged"] == 1
    assert plan.stats["walkway"] == ((6, 66, 4), (6, 65, 3), (6, 64, 2))
    assert plan.stats["path"] == 3
    assert plan.witnesses[8, 64, 7] == "cave_air"
    assert plan.original((8, 67, 9)) == "grass_block[snowy=false]"
    assert plan.diff()[8, 68, 9] == ("dandelion", "air")
    assert plan.diff()[5, 65, 6][0] == "snow[layers=2]"
    assert plan.diff()[4, 68, 10] == (TALL[1], "air")
    targets = plan.targets()
    assert len(plan.diff()) == plan.count
    assert all(targets[translate(p, plan.origin)] == b for p, b in bp.blocks.items())
    assert not plan.witnesses.keys() & plan.diff().keys()
    assert {translate(p, plan.bounds[:3]): v for p, v in plan.preview().blocks.items()} == targets
    assert plan.key != replace(plan, approach={}).key
    assert plan.approval() != replace(plan, witnesses={}).approval()
    packed = json.loads(json.dumps(plan.pack()))
    assert Plan.restore(bp, WORLD, packed).targets() == targets
    packed["originals"][0][-1] = "forged"
    with pytest.raises(GameError):
        Plan.restore(bp, WORLD, packed)


def test_constraints_and_rotation_include_orientation_and_cap():
    site, bp = fixture_site()
    for kwargs in (dict(max_relief=2), dict(excluded=frozenset({(6, 4)}))):
        with pytest.raises(GameError):
            candidates(bp, site, rotations=(0,), **kwargs)
    with pytest.raises(GameError):
        candidates(bp, replace(site, world=replace(WORLD, writable=False)))
    with pytest.raises(GameError):
        candidates(bp, replace(site, world=replace(WORLD, ceiling=67)))
    for p in site.columns:
        site.columns[p] = soil(64, (), "air")
    with pytest.raises(GameError):
        candidates(bp, site)
    broad = Survey(
        WORLD,
        {(x, z): soil(64 + (x + 18) // 2) for x in range(-18, 19) for z in range(-18, 19)},
        18,
    )
    plans = candidates(bp, broad, rotations=(90,), preferred=(12, 12))
    assert len(plans) == 3
    assert all(p.turns == 1 and "facing=east" in str(p.preview().materials) for p in plans)
    assert len({p.origin for p in plans}) == 3


def test_finite_natural_states_and_palette_boundaries():
    for v in NATURAL:
        assert state(v) == v
        assert transition(v, "stone", WORLD.materials)
        assert transition("stone", v, WORLD.materials)
        assert not transition("chest", v, WORLD.materials)
    assert not transition("lava", "stone", WORLD.materials)
    assert not transition("dirt", "air", WORLD.materials)


async def test_versioned_heightmaps_cache_invalidation_and_missing_columns():
    requests = []
    rows = [
        [-1, 50, -1, "sand", "river", False, 61, "water", None, 61, False, [], "sand", "stone"],
        [0, 63, -1, "dirt", "taiga", False, 70, "oak_leaves", 70, None, False, [], "dirt", "dirt"],
        [0, 65, 0, "chest", "plains", True, 65, "chest", None, None, True, [], "chest", "dirt"],
    ]

    class Fake:
        terrain_epoch = 0

        async def info(self):
            return WORLD

        async def call(self, name, **kwargs):
            assert name == "survey" and kwargs["detail"] == 2
            requests.append(kwargs)
            return {"columns": rows}

    cache, game = SurveyCache(), Fake()
    site = await survey(game, 1, cache=cache)
    assert site.stats["known"] == 3 and site.stats["unknown"] == 6
    assert site.stats["protected"] == 1
    assert site.status(1, 0) == "unknown" and site.status(0, 0) == "block_entity"
    assert site.heightmap("water_floor", 1)[0] == [50, None, None]
    assert site.heightmap("water", 1)[0] == [61, None, None]
    assert site.heightmap("canopy", 1)[0] == [None, 70, None]
    assert site.heightmap("surface", 1)[0] == [61, 70, None]
    assert site.heightmap("slope", 1)[0] == [13, 13, None]
    assert (await survey(game, 1, cache=cache)).cached_tiles == 1
    cache.invalidate(0, 0)
    await survey(game, 1, cache=cache)
    game.terrain_epoch += 1
    await survey(game, 1, cache=cache)
    assert len(requests) == 3
    rows.append(rows[0])
    with pytest.raises(GameError):
        await survey(game, 1)


async def test_originals_round_trip_through_controller_scheduler_and_archive(tmp_path):
    site, bp = fixture_site()
    plan = locate(bp, site)
    db = Archive(tmp_path)
    db.save(bp, {})
    cells = {**plan.ground, **plan.originals, **plan.witnesses}
    before = {p: cells.get(p, "air") for p in plan.targets()}
    batches = []

    def mock(request):
        payload = json.loads(request.content)
        path = request.url.path
        if path == "/info":
            data = dict(
                world=WORLD.world,
                dimension=WORLD.dimension,
                saveKey=WORLD.save,
                player=WORLD.player,
                materials=list(WORLD.materials),
                terrain=2,
                can_write=True,
                data_version=4786,
                min_y=-64,
                max_y=319,
            )
        elif path == "/read":
            data = dict(
                blocks=[
                    [*p, cells.get(tuple(p), "air"), False, False, 6, 13]
                    for p in payload["positions"]
                ]
            )
        elif path == "/authorize":
            assert payload["count"] == plan.count and payload["plan"] == plan.key
            data = dict(authorized=True)
        else:
            assert path == "/apply"
            batches.append(payload["changes"])
            for x, y, z, old, new in payload["changes"]:
                assert cells.get((x, y, z), "air") == old
                cells[x, y, z] = new
            data = dict(changed=len(payload["changes"]))
        return httpx.Response(200, json=data)

    async with httpx.AsyncClient(
        base_url="http://127.0.0.1", transport=httpx.MockTransport(mock)
    ) as client:
        game = FabricGame(client, WORLD.world)
        controller = ApplicationController()
        occupied = next(p for p in plan.witnesses if plan.witnesses[p] == "air")
        cells[occupied] = "chest"
        with pytest.raises(GameError, match="入口"):
            await execute(controller, game, plan, plan.approval(), db, Controls())
        cells[occupied] = "air"
        cells[5, 65, 6] = "short_grass"
        with pytest.raises(GameError, match="冲突"):
            await execute(controller, game, plan, plan.approval(), db, Controls())
        assert not batches
        cells[5, 65, 6] = "snow[layers=2]"
        built = await execute(controller, game, plan, plan.approval(), db, Controls())
        assert built["mismatches"] == 0
        restored = Plan.restore(bp, WORLD, db.latest(bp.version))
        reverted = await execute(
            controller, game, restored, restored.approval(True), db, Controls(), rollback=True
        )
        assert reverted["restored_non_air"] == len(plan.originals)
        assert {p: cells.get(p, "air") for p in before} == before


@pytest.mark.parametrize("below", ["water[level=0]", "lava[level=8]", "oak_slab[waterlogged=true]"])
def test_full_liquid_states_under_a_surface_are_never_footings(below):
    site, bp = fixture_site()
    site.columns[7, 7] = soil(below=below)
    assert site.status(7, 7) == "hazard"
    with pytest.raises(GameError, match="连续空地"):
        candidates(bp, site, rotations=(0,))


def test_site_explanation_uses_the_failing_constraint_and_keeps_scale():
    site, bp = fixture_site()
    version = bp.version
    with pytest.raises(GameError, match="高差超过 2 格.*调整高差"):
        candidates(bp, site, rotations=(0,), max_relief=2)
    with pytest.raises(GameError, match="世界上限"):
        candidates(bp, replace(site, world=replace(WORLD, ceiling=67)), rotations=(0,))
    with pytest.raises(GameError, match="入口.*朝向"):
        candidates(bp, site, rotations=(0,), excluded=frozenset({(6, 4)}))
    site.columns[7, 7] = replace(soil(), guarded=True)
    with pytest.raises(GameError, match="保护 1 列.*重新勘测"):
        candidates(bp, site, rotations=(0,))
    assert version == bp.version


def test_remote_anchor_is_checked_when_close_cluster_hits_world_height():
    # Hundreds of nearby, level positions fail on height; only the distant patch fits.
    grid = {(x, z): soil(318) for x in range(3, 22) for z in range(3, 25)}
    grid.update({(x, z): soil(65) for x in range(28, 34) for z in range(30, 36)})
    blocks = {(x, 0, z): "stone" for x in range(3) for z in range(4)}
    blocks[2, 3, 3] = "stone"
    bp = Blueprint("地形测试", "synthetic", blocks)
    plans = candidates(bp, Survey(WORLD, grid, 40), rotations=(0,), preferred=(12, 12))
    assert plans and all(p.origin[1] == 66 and p.origin[0] >= 28 for p in plans)
    assert all(p.blueprint is bp and p.bounds[4] <= WORLD.ceiling for p in plans)
    assert [p.stats["score"] for p in plans] == sorted(
        (p.stats["score"] for p in plans), reverse=True
    )


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_rotated_footprint_avoids_all_unknowns_and_entrance_is_checked(rotation):
    site, bp = fixture_site()
    grid = {(x, z): soil(64 + x // 6) for x in range(-16, 17) for z in range(-16, 17)}
    for x in range(-16, 17, 11):
        for z in range(-16, 17):
            grid.pop((x, z))
    site = replace(site, columns=grid, radius=16)
    plans = candidates(bp, site, rotations=(rotation,))
    assert len(plans) == 3
    for plan in plans:
        assert plan.turns * 90 == rotation
        assert all(site.status(x, z) == "ground" for x, _, z in plan.ground)
        assert all(not (-1 <= x <= 1 and -1 <= z <= 1) for x, _, z in plan.ground)
        assert all((x, z) in grid for x, _, z in plan.stats["walkway"])
        assert len(plan.diff()) == plan.count
        assert {
            translate(p, plan.bounds[:3]): v for p, v in plan.preview().blocks.items()
        } == plan.targets()


async def test_inflight_survey_does_not_repopulate_invalidated_tile():
    class Fake:
        terrain_epoch = 0
        calls = 0
        world = WORLD

        async def info(self):
            return self.world

        async def call(self, name, **kwargs):
            self.calls += 1
            if self.calls == 1:
                cache.invalidate(0, 0)
            if self.calls == 2:
                self.terrain_epoch += 1
            row = [
                0,
                64,
                0,
                "dirt",
                "plains",
                False,
                64,
                "dirt",
                None,
                None,
                False,
                [],
                "dirt",
                "stone",
            ]
            return {"columns": [row]}

    game, cache = Fake(), SurveyCache()
    for _ in range(2):
        with pytest.raises(GameError, match="重新勘测"):
            await survey(game, 1, cache=cache)
        assert not cache.tiles
    assert not (await survey(game, 1, cache=cache)).cached_tiles
    assert (await survey(game, 1, cache=cache)).cached_tiles == 1
    game.world = replace(WORLD, writable=False)
    assert not (await survey(game, 1, cache=cache)).cached_tiles
    assert game.calls == 4
