"""Read-only siting. Filter every projected column, then cost a bounded shortlist in detail."""

from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from heapq import nsmallest
from math import hypot
from uuid import uuid4

from ..client import GameError
from ..world import Cell
from .blueprint import MAX_CELLS, Blueprint, check_size
from .site import GROUND, XZ, Plan, Survey, neighbors
from .terrain_states import SOIL

FRONT = ((0, -1), (1, 0), (0, 1), (-1, 0))
VOID = {"air", "cave_air", "void_air"}
MAX_PROBES = 96


@dataclass(frozen=True)
class Footprint:
    turns: int
    width: int
    depth: int
    # Low three occupancy bits distinguish real overlaps with grass from distant overhangs.
    columns: dict[XZ, int]
    base: set[XZ]
    door: XZ
    open_door: bool

    @cached_property
    def supports(self) -> frozenset[int]:
        return frozenset(i for i, p in enumerate(self.columns) if p in self.base)

    @cached_property
    def edges(self) -> list[tuple[int, int]]:
        # The same projected pairs are tested at every origin of this orientation.
        index = {p: i for i, p in enumerate(self.columns)}
        return [
            (i, index[q])
            for (x, z), i in index.items()
            for q in ((x + 1, z), (x, z + 1))
            if q in index
        ]

    def runs(self):
        for z in range(self.depth):
            start = None
            for x in range(self.width + 1):
                if (x, z) in self.columns:
                    if start is None:
                        start = x
                elif start is not None:
                    yield z, start, x - start
                    start = None


def _footprints(bp: Blueprint, rotations: tuple[int, ...], entrance: XZ | None):
    w, _, d = bp.size
    columns, base = {}, set()
    for (x, y, z), block in bp.blocks.items():
        columns[x, z] = columns.get((x, z), 0) | (1 << y if y < 3 else 0)
        if y == 0 and block != "air":
            base.add((x, z))
    if not base:
        raise GameError("底层没有可接地的建筑构件")

    def open_above(q):
        x, z = q
        return all(bp.blocks.get((x, h, z), "air") == "air" for h in (1, 2))

    edges = [p for p in base if (p[0], p[1] - 1) not in columns]
    if entrance is not None and entrance not in edges:
        raise GameError("指定入口不在建筑前沿")
    if not edges:
        edges = [p for p in base if (p[0], p[1] - 1) not in base]
    door = entrance or min(
        edges, key=lambda p: (not open_above(p), abs(2 * p[0] - w + 1) + p[1] * 2, p)
    )
    clear = open_above(door)
    for turns in range(4):
        if turns * 90 in rotations:
            yield Footprint(turns, w, d, columns, base, door, clear)
        columns = {(d - 1 - z, x): mask for (x, z), mask in columns.items()}
        base = {(d - 1 - z, x) for x, z in base}
        door = d - 1 - door[1], door[0]
        w, d = d, w


class Search:
    def __init__(self, site: Survey, excluded: frozenset[XZ]):
        self.site = site
        self.n = n = site.radius * 2 + 1
        self.a, self.b, _, _ = site.bounds
        px, _, pz = site.world.player
        self.clear = [0] * n
        self.blocked_door = False
        self.rejected: Counter[str] = Counter()
        self.sums: list[list[int]] = []
        self.squares: list[list[int]] = []
        self.grid = []
        self.runs: dict[int, list[int]] = {}
        for (x, z), c in site.columns.items():
            if (
                0 <= x - self.a < n
                and 0 <= z - self.b < n
                and (abs(x - px) > 1 or abs(z - pz) > 1)
                and (x, z) not in excluded
                and c.status in {"ground", "cover"}
            ):
                self.clear[z - self.b] |= 1 << (x - self.a)

    def _integrals(self) -> None:
        # Large footprints often fail the bitmask test in every orientation.
        # Allocate the ranking tables only when an actual anchor survives.
        n = self.n
        self.sums = [[0] * (n + 1)]
        self.squares = [[0] * (n + 1)]
        for j in range(n):
            total = squared = 0
            sums, squares = [0], [0]
            for i in range(n):
                c = self.site.columns.get((self.a + i, self.b + j))
                self.grid.append(c)
                y = c.y if c else 0
                total += y
                squared += y * y
                sums.append(self.sums[-1][i + 1] + total)
                squares.append(self.squares[-1][i + 1] + squared)
            self.sums.append(sums)
            self.squares.append(squares)

    def free(self, x: int, z: int) -> bool:
        return bool(
            0 <= x - self.a < self.n
            and 0 <= z - self.b < self.n
            and self.clear[z - self.b] & (1 << (x - self.a))
        )

    def horizontal(self, length: int) -> list[int]:
        """Bit x is set iff the entire interval [x,x+length) is usable."""
        if length == 1:
            return self.clear
        if length not in self.runs:
            half = length // 2
            self.runs[length] = [
                first & (second >> half)
                for first, second in zip(
                    self.horizontal(half), self.horizontal(length - half), strict=True
                )
            ]
        return self.runs[length]

    def shortlist(self, shape: Footprint, preferred: XZ, limit: int):
        w, d = shape.width, shape.depth
        runs = [(z, x, self.horizontal(n)) for z, x, n in shape.runs()]
        area = w * d
        dx, dz = FRONT[shape.turns]
        ax, az = shape.door
        door = ax + dx
        zones: dict[XZ, tuple[float, int, int]] = {}

        def region(grid, i, j):
            return grid[j + d][i + w] + grid[j][i] - grid[j + d][i] - grid[j][i + w]

        def options():
            for j in range(self.n - d + 1):
                valid = (1 << (self.n - w + 1)) - 1
                for z, start, mask in runs:
                    valid &= mask[z + j] >> start
                    if not valid:
                        break
                if not valid:
                    continue
                line = j + az + dz
                row = self.clear[line] if 0 <= line < self.n else 0
                valid &= row >> door if door >= 0 else row << -door
                if not valid:
                    self.blocked_door = True
                    continue
                if not self.sums:
                    self._integrals()
                while valid:
                    i = (valid & -valid).bit_length() - 1
                    valid &= valid - 1
                    x, z = i + self.a, j + self.b
                    distance = hypot(x + ax + dx * 6 - preferred[0], z + az + dz * 6 - preferred[1])
                    variance = (
                        region(self.squares, i, j) / area - (region(self.sums, i, j) / area) ** 2
                    )
                    proposal = distance + 3 * variance, x, z
                    zone = i // 16, j // 16
                    if zone not in zones or proposal < zones[zone]:
                        zones[zone] = proposal
                    yield proposal

        # Keep local refinements, but reserve part of the same 96 checks for
        # distinct patches. A blocked landing or tall plateau needn't hide a
        # viable field just beyond the nearest cluster of adjacent origins.
        near = nsmallest(MAX_PROBES, options())
        leaders = nsmallest(MAX_PROBES // 4, zones.values())
        local = near[: MAX_PROBES - len(leaders)]
        probes = dict.fromkeys(near[: 3 * limit] + leaders[:limit] + local + leaders + near)
        return list(probes)[:MAX_PROBES]

    def explain(self, bp: Blueprint, relief: int, fixed: bool) -> str:
        w, h, d = bp.size
        if self.rejected or self.blocked_door:
            reason = self.rejected.most_common(1)[0][0] if self.rejected else "entry"
            detail = {
                "entry": "入口前方缺少连续落脚点，请调整朝向或移到开阔地",
                "slope": "相邻地面高差超过 6 格，请寻找更平缓的区域",
                "relief": f"占地高差超过 {relief} 格，请换到缓坡"
                + ("或调整高差上限" if relief < 28 else ""),
                "ceiling": f"建筑高 {h} 格，超出世界上限，请移到低处或手动减小比例",
                "hollow": "承重面下方空洞过多，请移到坚实地面",
            }.get(reason, reason + "，请换到更平缓的区域或手动减小比例")
        else:
            stats = self.site.stats
            detail = (
                f"缺少可容纳 {w} × {d} 格轮廓的连续空地。"
                f"区域内未知 {stats['unknown']:,} 列、保护 {stats['protected']:,} 列、"
                f"水域 {stats['water']:,} 列、树木 {stats['categories'].get('tree', 0):,} 列。"
                + ("请尝试自动朝向或移到开阔地" if fixed else "请移到开阔地，避开建筑和实体")
            )
        return f"未找到合适场地。{detail}后重新勘测"


@dataclass(frozen=True)
class Choice:
    shape: Footprint
    origin: Cell
    walkway: tuple[Cell, ...]
    relief: int
    cut: int
    terms: dict[str, float]

    @property
    def score(self) -> float:
        return round(100 - sum(self.terms.values()), 3)


def _rank(choices: list[Choice]) -> list[Choice]:
    """Prefer a distinct alternative over a tiny move if their costs are close."""
    distinct = []
    ranked = []
    for choice in sorted(choices, key=lambda c: -c.score):
        x, _, z = choice.origin
        shape = choice.shape
        nearby = any(
            c.shape is shape
            and abs(c.origin[0] - x) * 4 < shape.width
            and abs(c.origin[2] - z) * 4 < shape.depth
            for c in distinct
        )
        if not nearby:
            distinct.append(choice)
        ranked.append((choice.score - (4 if nearby else 0), choice))
    return [choice for _, choice in sorted(ranked, key=lambda item: -item[0])]


def _walk(search: Search, shape: Footprint, origin: Cell) -> tuple[Cell, ...]:
    """Descend one block per step to an unedited natural landing. Preserve both sides."""
    dx, dz = FRONT[shape.turns]
    x, y, z = origin
    u, v = shape.door
    route = []
    for _ in range(30):
        u, v = u + dx, v + dz
        a, b = x + u, z + v
        if (u, v) in shape.columns or not search.free(a, b):
            return ()
        c = search.site.columns[a, b]
        if c.y > y + 1 or c.below in VOID:
            return ()
        y = max(y - 1, c.y)
        route.append((a, y, b))
        if y == c.y:
            return tuple(route)
    return ()


def _cost(
    search: Search,
    shape: Footprint,
    offsets: list[int],
    x: int,
    z: int,
    height: int,
    preferred: XZ,
    max_relief: int,
    allow_cut: bool,
) -> Choice | None:
    site = search.site
    start = (z - search.b) * search.n + x - search.a
    points = [search.grid[start + i] for i in offsets]
    heights = [c.y for c in points]
    low, high = min(heights), max(heights)
    if high - low > max_relief:
        search.rejected["relief"] += 1
        return None
    base = shape.supports
    if sum(points[i].below in VOID for i in base) * 10 > len(base):
        search.rejected["hollow"] += 1
        return None
    slope = max((abs(heights[i] - heights[j]) for i, j in shape.edges), default=0)
    if slope > 6:
        search.rejected["slope"] += 1
        return None
    highest = [i for i, h in enumerate(heights) if h == high]
    # Only isolated, single-layer soil crests, no stone excavation or void below.
    cut = 0
    if (
        allow_cut
        and site.world.terrain == 2
        and low < high
        and len(highest) <= min(256, max(1, len(shape.base) // 20))
        and all(
            p in base and points[p].ground_state in SOIL and points[p].below.split("[")[0] in GROUND
            for p in highest
        )
    ):
        cut = len(highest)
    floor = high if cut else high + 1
    if floor + height - 1 > site.world.ceiling:
        search.rejected["ceiling"] += 1
        return None
    origin = x, floor, z
    walkway = _walk(search, shape, origin)
    if not walkway:
        search.rejected["entry"] += 1
        return None
    dx, dz = FRONT[shape.turns]
    a, b = shape.door
    front = x + a, z + b
    unblocked = sum(search.free(front[0] + dx * k, front[1] + dz * k) for k in range(1, 13))
    area = len(shape.base)
    fill = sum(max(0, floor - heights[p] - 1) for p in base)
    terms = dict(
        relief=high - low,
        slope=slope,
        fill=round(2 * fill / area, 3),
        cut=round(10 * cut / area, 3),
        cover=round(sum(len(points[p].cover) for p in base) / area, 3),
        path=2 * (len(walkway) - 1),
        distance=round(
            hypot(front[0] + dx * 6 - preferred[0], front[1] + dz * 6 - preferred[1]) / 5, 3
        ),
        sightline=12 - unblocked,
    )
    return Choice(shape, origin, walkway, high - low, cut, terms)


def _footings(choice: Choice, site: Survey, budget: int) -> tuple[set[XZ], set[XZ]]:
    """Retaining perimeter and piers under a tied floor; no loads on unsupported crusts."""
    x, y, z = choice.origin
    base = choice.shape.base
    hollow = {p for p in base if site.columns[x + p[0], z + p[1]].below in VOID}
    if len(hollow) * 10 > len(base):
        raise GameError("悬空地表过多，无法安全落地")
    solid = base - hollow
    fill = sum(max(0, y - 1 - site.columns[x + i, z + j].y) for i, j in solid)
    if fill <= min(3 * len(base), budget):
        piers = solid
    else:
        piers = {
            p
            for p in solid
            if (p[0] % 4 == p[1] % 4 == 0)
            or not all(q in base for q in neighbors(*p))
            or any(q in hollow for q in neighbors(*p))
            or site.columns[x + p[0], z + p[1]].y >= y - 2
        }
    # No part of the cap may be more than four face-connected base cells from a footing.
    reached = piers.copy()
    frontier = reached.copy()
    for _ in range(4):
        if len(reached) == len(base):
            break
        frontier = {q for p in frontier for q in neighbors(*p) if q in base and q not in reached}
        reached.update(frontier)
    if reached != base:
        raise GameError("横跨无支撑区域过宽")
    return piers, hollow


def _adapt(bp: Blueprint, site: Survey, choice: Choice, material: str) -> Plan:
    shape = choice.shape
    x, y, z = choice.origin
    ground, originals, foundation, approach = {}, {}, {}, {}
    changes = 0
    witnesses = {}
    piers, hollow = _footings(choice, site, MAX_CELLS - len(bp.blocks))

    def column(a, b, floor, mask, group, *, footing=True, cap=True):
        nonlocal changes
        c = site.columns[a, b]
        if floor == c.y and group is foundation:
            originals[a, c.y, b] = c.ground_state
            ground[a, c.y - 1, b] = c.below.split("[")[0]
        else:
            ground[a, c.y, b] = c.ground
        if c.below in VOID:
            witnesses[a, c.y - 1, b] = c.below
        start = c.y + 1 if footing else max(c.y + 1, floor - 1) if cap else floor
        for level in range(start, floor):
            group[a, level, b] = material
        changes += max(0, floor - start)
        # A tall plant must be replaced as a unit, even if one half falls in a gap.
        cells = [(a, c.y + i, b) for i in range(1, len(c.cover) + 1)]
        touched = [
            p in group or (0 <= p[1] - floor < 3 and mask & (1 << (p[1] - floor))) for p in cells
        ]
        if any(touched) or floor == c.y:
            for p, original, hit in zip(cells, c.cover, touched, strict=True):
                originals[p] = original
                if not hit:
                    group[p] = "air"
                    changes += 1

    for (u, v), mask in shape.columns.items():
        a, b = x + u, z + v
        column(a, b, y, mask, foundation, footing=(u, v) in piers, cap=(u, v) in shape.base)
        if len(bp.blocks) + changes > MAX_CELLS:
            raise GameError("地基体积超出施工预算")
    for a, top, b in choice.walkway:
        column(a, b, top + 1, 0, approach)
        c = site.columns[a, b]
        for h in (top + 1, top + 2):
            if (a, h, b) in approach:
                continue
            index = h - c.y - 1
            witnesses[a, h, b] = c.cover[index] if index < len(c.cover) else "air"
    if shape.open_door:
        a, b = x + shape.door[0], z + shape.door[1]
        for h in (y + 1, y + 2):
            if (a, h, b) not in foundation and (a, h, b) not in originals:
                witnesses[a, h, b] = "air"
    if any(p[1] > site.world.ceiling for p in witnesses):
        raise GameError("入口净高超出世界高度")
    if len(bp.blocks) + len(foundation) + len(approach) > MAX_CELLS:
        raise GameError("地形适配超出施工预算")
    stats = dict(
        site.stats,
        rotation=shape.turns * 90,
        score=choice.score,
        penalties=choice.terms,
        footprint=len(shape.columns),
        supported=len(shape.base),
        bearing_columns=len(piers),
        bridged=len(hollow),
        cap_columns=len(shape.base) - len(piers),
        foundation=sum(b != "air" for b in foundation.values()),
        path=sum(b != "air" for b in approach.values()),
        clearance=len(originals) - choice.cut,
        cut=choice.cut,
        relief=choice.relief,
        floor=y,
        entry=(x + shape.door[0], y, z + shape.door[1]),
        open_entry=shape.open_door,
        walkway=choice.walkway,
        materials=dict(Counter(originals.values())),
        foundation_material=material,
    )
    plan = Plan(
        bp,
        site.world,
        choice.origin,
        stats,
        ground,
        uuid4().hex,
        turns=shape.turns,
        foundation=foundation,
        approach=approach,
        originals=originals,
        witnesses=witnesses,
    )
    box = plan.bounds
    check_size(tuple(box[i + 3] - box[i] + 1 for i in range(3)))
    return plan


def candidates(
    bp: Blueprint,
    site: Survey,
    *,
    limit: int = 3,
    rotations: tuple[int, ...] = (0, 90, 180, 270),
    preferred: XZ | None = None,
    entrance: XZ | None = None,
    excluded: frozenset[XZ] = frozenset(),
    max_relief: int = 28,
    allow_cut: bool = True,
    material: str | None = None,
) -> list[Plan]:
    """Return alternative, unapproved plans. Degrees clockwise, local front is -Z."""
    if not site.world.writable:
        raise GameError("当前世界无施工权限，可先预览原建筑")
    if (
        type(limit) is not int
        or not 1 <= limit <= 8
        or type(max_relief) is not int
        or not 0 <= max_relief <= 28
        or not rotations
        or any(type(t) is not int or t not in (0, 90, 180, 270) for t in rotations)
        or type(allow_cut) is not bool
    ):
        raise ValueError("候选数量、地势或朝向越界")
    if max(bp.size[0], bp.size[2]) > 2 * site.radius + 1:
        span = 2 * site.radius + 1
        hint = "扩大半径或调整尺度" if site.radius < 128 else "手动调整建筑尺度"
        raise GameError(f"占地超出 {span} × {span} 格勘测范围，请{hint}后重新勘测")
    available = site.world.materials
    options = ("stone_bricks", "stone", "smooth_sandstone", "sandstone", "bricks")
    material = material or next((b for b in options if b in available), "stone")
    if material not in options:
        raise ValueError("地基须使用稳定石材")
    search = Search(site, excluded)
    px, _, pz = site.world.player
    preferred = preferred or (px, pz)
    choices = []
    for shape in _footprints(bp, rotations, entrance):
        shortlist = search.shortlist(shape, preferred, limit)
        if not shortlist:
            continue
        offsets = [j * search.n + i for i, j in shape.columns]
        accepted = 0
        for _, x, z in shortlist:
            choice = _cost(
                search, shape, offsets, x, z, bp.size[1], preferred, max_relief, allow_cut
            )
            if choice:
                choices.append(choice)
                accepted += 1
                if accepted >= 4 * limit:
                    break
    result = []
    for choice in _rank(choices):
        try:
            plan = _adapt(bp, site, choice, material)
        except (GameError, ValueError) as exc:
            search.rejected[str(exc)] += 1
            continue
        plan.stats["filters"] = dict(
            rotations=rotations, max_relief=max_relief, allow_cut=allow_cut
        )
        result.append(plan)
        if len(result) == limit:
            break
    if not result:
        raise GameError(search.explain(bp, max_relief, len(set(rotations)) == 1))
    return sorted(result, key=lambda plan: -plan.stats["score"])
