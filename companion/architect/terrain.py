"""Read-only siting. Filter every projected column, then cost a bounded shortlist in detail."""

from collections import Counter
from dataclasses import dataclass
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
        self.clear: list[int] = []
        self.sums = [[0] * (n + 1)]
        self.squares = [[0] * (n + 1)]
        self.runs: dict[int, list[int]] = {}
        for j in range(n):
            row = total = squared = 0
            sums, squares = [0], [0]
            for i in range(n):
                x, z = self.a + i, self.b + j
                c = site.columns.get((x, z))
                if (
                    c
                    and c.status in {"ground", "cover"}
                    and (abs(x - px) > 1 or abs(z - pz) > 1)
                    and (x, z) not in excluded
                    and c.below not in {"lava", "water"}
                    and not (c.below in VOID and c.ground in {"sand", "red_sand", "gravel"})
                ):
                    row |= 1 << i
                y = c.y if c else 0
                total += y
                squared += y * y
                sums.append(self.sums[-1][i + 1] + total)
                squares.append(self.squares[-1][i + 1] + squared)
            self.clear.append(row)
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

    def shortlist(self, shape: Footprint, preferred: XZ):
        w, d = shape.width, shape.depth
        runs = [(z, x, self.horizontal(n)) for z, x, n in shape.runs()]
        area = w * d
        dx, dz = FRONT[shape.turns]
        ax, az = shape.door

        def region(grid, i, j):
            return grid[j + d][i + w] + grid[j][i] - grid[j + d][i] - grid[j][i + w]

        def options():
            for j in range(self.n - d + 1):
                valid = (1 << (self.n - w + 1)) - 1
                for z, start, mask in runs:
                    valid &= mask[z + j] >> start
                    if not valid:
                        break
                while valid:
                    i = (valid & -valid).bit_length() - 1
                    valid &= valid - 1
                    x, z = i + self.a, j + self.b
                    if not self.free(x + ax + dx, z + az + dz):
                        continue
                    distance = hypot(x + ax + dx * 6 - preferred[0], z + az + dz * 6 - preferred[1])
                    variance = (
                        region(self.squares, i, j) / area - (region(self.sums, i, j) / area) ** 2
                    )
                    yield distance + 3 * variance, x, z

        return nsmallest(96, options())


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
    x: int,
    z: int,
    height: int,
    preferred: XZ,
    max_relief: int,
    allow_cut: bool,
) -> Choice | None:
    site = search.site
    points = {p: site.columns[x + p[0], z + p[1]] for p in shape.columns}
    low = min(c.y for c in points.values())
    high = max(c.y for c in points.values())
    if high - low > max_relief:
        return None
    slope = max(
        (
            abs(c.y - points[q].y)
            for p, c in points.items()
            for q in ((p[0] + 1, p[1]), (p[0], p[1] + 1))
            if q in points
        ),
        default=0,
    )
    if slope > 6:
        return None
    highest = [p for p, c in points.items() if c.y == high]
    # Only isolated, single-layer soil crests, no stone excavation or void below.
    cut = 0
    if (
        allow_cut
        and site.world.terrain == 2
        and low < high
        and len(highest) <= min(256, max(1, len(shape.base) // 20))
        and all(
            p in shape.base
            and points[p].ground_state in SOIL
            and points[p].below.split("[")[0] in GROUND
            for p in highest
        )
    ):
        cut = len(highest)
    floor = high if cut else high + 1
    if floor + height - 1 > site.world.ceiling:
        return None
    origin = x, floor, z
    walkway = _walk(search, shape, origin)
    if not walkway:
        return None
    dx, dz = FRONT[shape.turns]
    a, b = shape.door
    front = x + a, z + b
    unblocked = sum(search.free(front[0] + dx * k, front[1] + dz * k) for k in range(1, 13))
    area = len(shape.base)
    fill = sum(max(0, floor - points[p].y - 1) for p in shape.base)
    terms = dict(
        relief=high - low,
        slope=slope,
        fill=round(2 * fill / area, 3),
        cut=round(10 * cut / area, 3),
        cover=round(sum(len(points[p].cover) for p in shape.base) / area, 3),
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
        raise GameError("占地超出勘测范围，请扩大半径或调整尺度")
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
        accepted = 0
        for _, x, z in search.shortlist(shape, preferred):
            choice = _cost(search, shape, x, z, bp.size[1], preferred, max_relief, allow_cut)
            if choice:
                choices.append(choice)
                accepted += 1
                if accepted >= 3 * limit:
                    break
    result = []
    for choice in sorted(choices, key=lambda c: -c.score):
        try:
            result.append(_adapt(bp, site, choice, material))
        except (GameError, ValueError):
            continue
        if len(result) == limit:
            break
    if not result:
        raise GameError(
            "未找到满足已加载、保护、避水、树木、坡度、高度、入口及预算的场地。"
            "请向开阔地移动后重新勘测，或降低建筑尺度。"
        )
    return result
