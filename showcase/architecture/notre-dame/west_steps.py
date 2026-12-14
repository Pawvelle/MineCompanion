"""B5-L1 west approach. Only creates a proposal from a MineCompanion survey and plan."""

from collections import Counter
from dataclasses import replace
from uuid import uuid4

from companion.architect.blueprint import MAX_CELLS, check_size
from companion.architect.site import Plan, Survey
from companion.architect.terrain import VOID
from companion.architect.terrain_states import COVER

B5_L1 = "f646d9eb0e3b66c9a1e22e9e018625e344b26359a215c21d997e666f3c2269a4"
STEP = "stone_brick_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]"
BRICK = "stone_bricks"
# Eastward heights above the undisturbed toe. The flat rows are full blocks.
PROFILE = (1, 2, 3, 3, 3, 4, 5, 6, 6)
WIDTH = 10


def west_steps(plan: Plan, survey: Survey) -> Plan:
    """Replace only the stock single-file approach. No game, execution or approval calls."""
    x, y, z = plan.origin
    world = survey.world
    if (
        plan.blueprint.version != B5_L1
        or plan.world != world
        or plan.turns != 3
        or world.terrain != 2
        or not {STEP, BRICK} <= world.materials
        or plan.stats["cut"]
        or not plan.stats["open_entry"]
        or survey.cached_tiles
        or plan.stats["unknown"]
    ):
        raise ValueError("Requires the selected west-facing L1 and a complete fresh survey")

    mid = z + plan.blueprint.size[0] // 2
    expected = {(x - i, y - j, mid): BRICK for i in range(1, 6) for j in range(i, 6)}
    if dict(plan.approach) != expected or tuple(plan.stats["entry"]) != (x, y, mid):
        raise ValueError("Unexpected prior steps or entrance")
    if any(p[0] < x for p in plan.foundation) or any(p[0] < x for p in plan.originals):
        raise ValueError("Unexpected pre-existing work in front of the building")

    ground = {p: b for p, b in plan.ground.items() if p[0] >= x}
    checks = {p: b for p, b in plan.witnesses.items() if p[0] >= x}
    before = dict(plan.originals)
    approach = {}
    walk = []
    west = x - len(PROFILE)
    grade = y - PROFILE[-1]
    for col in range(mid - WIDTH // 2, mid + WIDTH // 2):
        height = grade
        for row, rise in enumerate((0,) + PROFILE):
            a = west - 1 + row
            c = survey.columns.get((a, col))
            top = grade + rise
            if (
                not c
                or c.status not in {"ground", "cover"}
                or c.below in VOID
                or c.y not in {grade, grade - 1}
                or (not row and (c.y != grade or c.cover not in ((), ("short_grass",))))
            ):
                raise ValueError("Unexpected grade, support, cover or obstruction")
            ground[a, c.y, col] = c.ground
            if row:
                for level in range(c.y + 1, top + 1):
                    stair = level == top and top == height + 1
                    approach[a, level, col] = STEP if stair else BRICK
                for j, plant in enumerate(c.cover, 1):
                    if plant not in COVER or c.y + j > top:
                        raise ValueError("Cannot disturb a partial plant")
                    before[a, c.y + j, col] = plant
            walk.append((a, top, col))
            for k in range(1, 4):
                checks[a, top + k, col] = c.cover[k - 1] if not row and k <= len(c.cover) else "air"
            height = top

    stats = dict(
        plan.stats,
        path=len(approach),
        walkway=walk,
        clearance=len(before),
        materials=dict(Counter(before.values())),
        west_steps={"width": WIDTH, "profile": PROFILE, "state": STEP, "version": 1},
    )
    result = replace(
        plan,
        nonce=uuid4().hex,
        approach=approach,
        ground=ground,
        originals=before,
        witnesses=checks,
        stats=stats,
    )
    targets = result.targets()
    low, high = result.bounds[:3], result.bounds[3:]
    check_size(tuple(b - a + 1 for a, b in zip(low, high)))
    if (
        len(targets) > MAX_CELLS
        or result.count != len(targets)
        or checks.keys() & targets.keys()
        or ground.keys() & targets.keys()
        or not world.floor <= low[1] <= high[1] <= world.ceiling
        or max(p[1] for p in checks) > world.ceiling
        or set(targets.values()) - world.materials - {"air"}
        or not expected.keys() <= approach.keys()
    ):
        raise ValueError("Unsafe or overlapping entrance")
    return result
