"""Inspect sparse blueprints and measured light without inferring live air or taking actions.

Independent Python implementation of the review methods in Workbench (3fda2cbe),
skills/minecraft-architecture/references/{aesthetic-review,lighting}.md.
"""

import math
import random
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from functools import lru_cache

from ..world import Cell
from .blueprint import MAX_CELLS

type Blocks = Mapping[Cell, str]
type Readings = Mapping[Cell, tuple[int, int]]
_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
_AIR = {"air", "cave_air", "void_air"}
_FLUID = {"water", "lava"}
_GRAVITY = {
    "sand",
    "red_sand",
    "gravel",
    "anvil",
    "chipped_anvil",
    "damaged_anvil",
    "dragon_egg",
    "suspicious_sand",
    "suspicious_gravel",
}
_LIGHTS = {"glowstone", "sea_lantern", "shroomlight", "lantern", "soul_lantern", "end_rod"}
_NON_FLOOR = (
    _AIR
    | _FLUID
    | {
        "iron_bars",
        "lantern",
        "soul_lantern",
        "end_rod",
        "light",
        "structure_void",
        "chain",
        "iron_chain",
        "ladder",
        "fire",
        "powder_snow",
    }
)


@lru_cache(maxsize=4096)
def _name(state: str) -> str:
    return state.partition("[")[0].removeprefix("minecraft:")


def _floor(name: str) -> bool:
    return name not in _NON_FLOOR and not name.endswith(
        ("_door", "_trapdoor", "_wall", "_fence", "_gate", "_pane", "_carpet", "torch", "_sign")
    )


def light_positions(blocks: Blocks) -> list[Cell]:
    """Return candidate eye cells. The caller must recheck support and both cells live."""
    if len(blocks) > MAX_CELLS:
        raise ValueError("照明检查超出蓝图范围")
    return sorted(
        (x, y + 2, z)
        for (x, y, z), state in blocks.items()
        if _floor(_name(state))
        and all(
            (v := blocks.get((x, y + offset, z))) is None or _name(v) in _AIR for offset in (1, 2)
        )
    )


def components(points: set[Cell]) -> tuple[int, int]:
    """Consume the point set and count face-connected groups and cells off the base."""
    floor_y = min((p[1] for p in points), default=0)
    groups = floating = 0
    while points:
        stack = [points.pop()]
        groups += 1
        count, grounded = 0, False
        while stack:
            x, y, z = stack.pop()
            count += 1
            grounded |= y == floor_y
            for other in (
                (x - 1, y, z),
                (x + 1, y, z),
                (x, y - 1, z),
                (x, y + 1, z),
                (x, y, z - 1),
                (x, y, z + 1),
            ):
                if other in points:
                    points.remove(other)
                    stack.append(other)
        if not grounded:
            floating += count
    return groups, floating


def _clear_routes(blocks: Blocks) -> dict:
    """Trace only explicit two-cell clearance, not unobserved gaps, from the lowest floor."""
    eyes = {
        (x, y, z)
        for (x, y, z), material in blocks.items()
        if _name(material) in _AIR
        and _name(blocks.get((x, y - 1, z), "")) in _AIR
        and (base := blocks.get((x, y - 2, z))) is not None
        and _floor(_name(base))
    }
    area = len(eyes)
    if not area:
        return {"declared": 0, "reachable": None}
    # Exterior and roof surfaces may also qualify. Do not grade these as interior rooms.
    start = min(eyes, key=lambda p: (p[1], p[0], p[2]))
    stack = [start]
    eyes.remove(start)
    while stack:
        x, y, z = stack.pop()
        for dx, dz in _SIDES:
            for step in (0, 1, -1):
                q = (x + dx, y + step, z + dz)
                if q not in eyes:
                    continue
                if step:
                    extra = (x, y + 1, z) if step == 1 else (q[0], y, q[2])
                    if _name(blocks.get(extra, "")) not in _AIR:
                        continue
                eyes.remove(q)
                stack.append(q)
    return {"declared": area, "start": start, "reachable": area - len(eyes)}


def _door_checks(pos: Cell, state: str, blocks: Blocks) -> str | None:
    x, y, z = pos
    top = "half=upper" in state
    mate = blocks.get((x, y - 1 if top else y + 1, z), "")
    if _name(mate) != _name(state) or ("half=upper" in mate) == top:
        return "door_pair"
    if top:
        return None

    def properties(value: str) -> dict:
        parts = value.partition("[")[2].removesuffix("]").split(",")
        return dict(part.split("=", 1) for part in parts if "=" in part)

    lower, upper = properties(state), properties(mate)
    if any(lower[k] != upper[k] for k in (lower.keys() & upper.keys()) - {"half"}):
        return "door_state"

    # A closed door still needs enough room to enter and leave when opened.
    along_x = "facing=east" in state or "facing=west" in state
    for direction in (-1, 1):
        for level in (y, y + 1):
            p = (x + direction, level, z) if along_x else (x, level, z + direction)
            if p in blocks and _name(blocks[p]) not in _AIR:
                return "door_obstructed"
    return None


def inspect_build(blocks: Blocks) -> dict:
    """Static topology and collision risks. Preserve gaps are unresolved dependencies."""
    if not 0 < len(blocks) <= MAX_CELLS:
        raise ValueError("建筑为空或超出检查范围")
    solids = {
        p
        for p, b in blocks.items()
        if _name(b) not in _AIR and _name(b) not in _FLUID and _name(b) != "structure_void"
    }
    groups, floating = components(solids)
    counts = Counter()
    risks = Counter()
    examples: dict[str, list[Cell]] = defaultdict(list)

    def record(code: str, point: Cell) -> None:
        risks[code] += 1
        if len(examples[code]) < 12:
            examples[code].append(point)

    def support(pos: Cell) -> None:
        x, y, z = pos
        below = blocks.get((x, y - 1, z))
        if below is None:
            record("support_unverified", pos)
        elif not _floor(_name(below)):
            record("weak_support", pos)

    for p, state in blocks.items():
        x, y, z = p
        name = _name(state)
        if name in _GRAVITY or name.endswith("_concrete_powder"):
            counts["gravity"] += 1
            support(p)
        elif name.endswith("_door"):
            if "half=upper" not in state:
                counts["doors"] += 1
                support(p)
            if issue := _door_checks(p, state, blocks):
                record(issue, p)
        elif name.endswith("_stairs"):
            counts["stairs"] += 1
            if "half=top" not in state:
                for dy in (1, 2):
                    above = blocks.get((x, y + dy, z))
                    if above is not None and _name(above) not in _AIR:
                        record("stair_headroom", p)
                        break
        elif name.endswith(("glass", "glass_pane")):
            counts["glazing"] += 1
            if all(
                (adjacent := blocks.get((x + dx, y, z + dz))) is not None
                and _floor(_name(adjacent))
                and not _name(adjacent).endswith("glass")
                for dx, dz in _SIDES
            ):
                record("enclosed_glazing", p)
        elif name in _FLUID:
            counts["fluid"] += 1
            boundary = [(x + dx, y, z + dz) for dx, dz in _SIDES] + [(x, y - 1, z)]
            if any(q in blocks and _name(blocks[q]) in _AIR for q in boundary):
                record("open_fluid", p)
            elif any(q not in blocks for q in boundary):
                record("fluid_unverified", p)
        elif name in _LIGHTS or name.endswith(("torch", "_froglight")):
            counts["fixtures"] += 1

    return {
        "summary": (
            f"蓝图共 {groups} 个面连通部分，{floating} 格未连接最低实体层。"
            f"门 {counts['doors']} 扇，梯块 {counts['stairs']} 格，玻璃 {counts['glazing']} 格，"
            f"常用灯具 {counts['fixtures']} 格，待复核 {sum(risks.values())} 处。"
        ),
        "components": groups,
        "disconnected_cells": floating,
        "circulation": _clear_routes(blocks),
        "counts": dict(counts),
        "risks": dict(risks),
        "examples": dict(examples),
        "limits": "未标记格保持原状。连通性和净空是静态筛查，实际支撑、碰撞、通路和光照需回读。",
    }


def _mask(points: Iterable[Cell]) -> dict[int, list[Cell]]:
    layers = defaultdict(list)
    seen = set()
    for p in points:
        if (
            not isinstance(p, tuple)
            or len(p) != 3
            or any(type(n) is not int for n in p)
            or p in seen
            or len(seen) >= MAX_CELLS
        ):
            raise ValueError("测点无效、重复或超量")
        seen.add(p)
        layers[p[1]].append(p)
    return layers


def _validate(readings: Readings) -> None:
    if len(readings) > MAX_CELLS:
        raise ValueError("照明读数超量")
    for values in readings.values():
        if (
            not isinstance(values, (tuple, list))
            or len(values) != 2
            or any(type(v) is not int or not 0 <= v <= 15 for v in values)
        ):
            raise ValueError("方块光与天空光均须为 0–15 的整数")


def _stats(values: list[int]) -> dict:
    values.sort()
    return {
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        "min": values[0],
        "p05": values[(len(values) - 1) // 20],
    }


def _band(bounds: tuple[float, float]) -> tuple[float, float]:
    if (
        len(bounds) != 2
        or any(type(v) not in (float, int) for v in bounds)
        or not 0 <= bounds[0] <= bounds[1] <= 15
    ):
        raise ValueError("光照目标范围无效")
    return bounds


def lighting(
    readings: Readings,
    *,
    expected: Iterable[Cell] | None = None,
    targets: Mapping[int, tuple[float, float]] | None = None,
) -> dict:
    """Separate block/sky statistics by eye height. A census requires a predeclared mask."""
    _validate(readings)
    layers = _mask(readings)
    if expected is not None:
        intended = _mask(expected)
        if not intended or {p for layer in intended.values() for p in layer} != readings.keys():
            raise ValueError("实际测点与预先声明的普查范围不符")
    if targets is not None and not targets.keys() <= layers.keys():
        raise ValueError("目标层缺少读数")
    zones = []
    for y, points in sorted(layers.items()):
        block = _stats([readings[p][0] for p in points])
        sky = _stats([readings[p][1] for p in points])
        zone = dict(y=y, n=len(points), block=block, sky=sky)
        if targets and y in targets:
            lo, hi = _band(targets[y])
            dark = sorted(p for p in points if readings[p][0] < lo)
            zone.update(
                target=(lo, hi),
                dark_points=dark,
                dark_fraction=len(dark) / len(points),
                mean_pass=lo <= block["mean"] <= hi if expected is not None else None,
            )
        zones.append(zone)
    census = expected is not None
    summary = "没有有效光照读数。"
    means = {}
    if readings:
        means = {
            channel: statistics.fmean(v[i] for v in readings.values())
            for i, channel in enumerate(("block", "sky"))
        }
        summary = (
            f"{'指定范围普查' if census else '已读测点统计'}共 {len(readings)} 点、"
            f"{len(layers)} 层，方块光均值 {means['block']:.2f}，天空光均值 {means['sky']:.2f}。"
        )
    return {"summary": summary, "census": census, "zones": zones, "mean": means}


def draw_sample(points: Iterable[Cell], *, seed: int, per_layer: int) -> list[Cell]:
    """Select a spatially stratified sample by layer before requesting any measurements."""
    if type(seed) is not int or type(per_layer) is not int or per_layer < 2:
        raise ValueError("需要整数随机种子，每层抽样上限至少为 2")
    rng = random.Random(seed)
    return [
        p
        for _, layer in sorted(_mask(points).items())
        for p in rng.sample(sorted(layer), min(len(layer), per_layer))
    ]


def estimate_light(
    points: Iterable[Cell],
    readings: Readings,
    *,
    seed: int,
    per_layer: int,
    target: tuple[float, float] | None = None,
) -> dict:
    """Estimate the block-light mean by stratified sampling with finite population correction."""
    _validate(readings)
    population = _mask(points)
    mask = (p for layer in population.values() for p in layer)
    sample = draw_sample(mask, seed=seed, per_layer=per_layer)
    if not sample or set(sample) != readings.keys():
        raise ValueError("读数与抽样计划不符")
    size = sum(map(len, population.values()))
    mean = variance = denominator = 0.0
    strata = []
    for y, positions in _mask(sample).items():
        values = [readings[p][0] for p in positions]
        n, total = len(values), len(population[y])
        weight = total / size
        local = statistics.fmean(values)
        mean += local * weight
        contribution = 0.0
        if n < total:
            contribution = weight**2 * (1 - n / total) * statistics.variance(values) / n
            variance += contribution
            denominator += contribution**2 / (n - 1)
        strata.append(dict(y=y, n=n, population=total, mean=local, variance_term=contribution))
    complete = len(sample) == size
    interval = df = None
    if denominator > 0:
        df = variance**2 / denominator
        # Conservative t(.975), rounded upward from NIST e-Handbook 1.3.6.7.2.
        critical = {
            1: 12.707,
            2: 4.304,
            3: 3.183,
            4: 2.777,
            5: 2.572,
            8: 2.307,
            10: 2.229,
            15: 2.132,
            20: 2.087,
            30: 2.043,
            40: 2.022,
        }
        margin = critical[max(k for k in critical if k <= max(1.0, df))] * math.sqrt(variance)
        interval = (mean - margin, mean + margin)
    passed = None
    if target is not None:
        lo, hi = _band(target)
        if complete:
            passed = lo <= mean <= hi
        elif interval:
            passed = lo <= interval[0] and interval[1] <= hi
    return {
        "seed": seed,
        "per_layer": per_layer,
        "strata": strata,
        "census": complete,
        "mean": mean,
        "se": math.sqrt(variance),
        "df": df,
        "interval95": interval,
        "mean_pass": passed,
        "limits": "分层内须等概率无放回抽取，层间独立。样本不能证明全域最小值或 P05。",
    }


REVIEW = {
    "建筑轮廓": "比较远景正面、侧面和顶部轮廓",
    "入口体验": "从玩家视线检查入口识别和接近路径",
    "地形融合": "检查坡面、岸线及地基接触",
    "结构连接": "追踪檐口、梁、柱和墙的连接",
    "空间动线": "检查楼梯净空、落脚点及房间通路",
    "室内功能": "逐层确认用途、家具和活动空间",
    "材料控制": "核对主材、边界、重复图案及点缀",
    "夜景构图": "核对灯具遮挡、导向和实测暗点",
}


def aesthetic_review(scores: Mapping[str, int], *, revision: int = 0) -> dict:
    """Record explicit reviewer scores. This never certifies geometry or starts a repair."""
    if (
        type(revision) is not int
        or revision not in (0, 1)
        or scores.keys() != REVIEW.keys()
        or any(type(v) is not int or not 0 <= v <= 3 for v in scores.values())
    ):
        raise ValueError("八项均需 0–3 分，最多可复审一次")
    concerns = {item: tip for item, tip in REVIEW.items() if scores[item] < 2}
    return dict(
        scores=dict(scores),
        revision=revision,
        concerns=concerns,
        repair_allowed=bool(concerns) and revision == 0,
    )
