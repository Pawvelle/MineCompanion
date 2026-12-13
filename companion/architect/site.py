"""Bounded, read-only terrain snapshots and reversible placement plans in absolute XYZ."""

import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
from types import MappingProxyType
from uuid import uuid4

from ..client import GameError
from ..world import Cell
from .blueprint import Blueprint, digest
from .game import FabricGame, World
from .terrain_states import COVER

GROUND = frozenset(
    "grass_block dirt stone coarse_dirt sand sandstone red_sand gravel "
    "podzol moss_block terracotta snow_block deepslate rooted_dirt "
    "granite andesite diorite calcite tuff red_sandstone mycelium".split()
)

XZ = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Surface:
    y: int
    ground: str
    biome: str
    guarded: bool
    surface_y: int | None = None
    surface: str | None = None
    canopy_y: int | None = None
    water_y: int | None = None
    entity: bool = False
    cover: tuple[str, ...] = ()
    ground_state: str = ""
    below: str = ""

    @property
    def status(self) -> str:
        if self.entity:
            return "block_entity"
        if self.guarded:
            return "protected"
        if self.water_y is not None or self.ground == "water":
            return "water"
        if self.canopy_y is not None or self.ground.endswith(("_log", "_leaves")):
            return "tree"
        if self.ground in {"dirt_path", "gravel_path", "rail", "powered_rail"}:
            return "road"
        if self.ground in {"lava", "powder_snow", "magma_block", "fire", "cactus"}:
            return "hazard"
        if self.ground not in GROUND:
            return "obstacle"
        # Surface material is a name, but the supporting block is a full 26.1 state.
        if self.below.startswith(("water[", "lava[")) or self.below in {"water", "lava"}:
            return "hazard"
        if "waterlogged=true" in self.below:
            return "hazard"
        if self.ground in {"sand", "red_sand", "gravel"} and self.below in {
            "air",
            "cave_air",
            "void_air",
        }:
            return "hazard"
        if self.surface_y is not None and self.surface_y != self.y + len(self.cover):
            return "obstacle"
        if self.cover:
            if not set(self.cover) <= COVER:
                return "obstacle"
            if len(self.cover) == 2:
                lower, upper = self.cover
                if "half=lower" not in lower or lower.replace("lower", "upper") != upper:
                    return "obstacle"
            elif "half=" in self.cover[0] or len(self.cover) > 2:
                return "obstacle"
            return "cover"
        return "ground"


def neighbors(x: int, z: int) -> tuple[XZ, ...]:
    return (x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)


@dataclass(frozen=True)
class Survey:
    world: World
    columns: dict[XZ, Surface]
    radius: int
    sampled_at: float | None = None
    source: str = "provided"
    cached_tiles: int = 0

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        x, _, z = self.world.player
        r = self.radius
        return x - r, z - r, x + r, z + r

    def status(self, x: int, z: int) -> str:
        c = self.columns.get((x, z))
        return c.status if c else "unknown"

    def slope(self, x: int, z: int) -> int | None:
        c = self.columns.get((x, z))
        if not c:
            return None
        return max(
            (abs(n.y - c.y) for p in neighbors(x, z) if (n := self.columns.get(p))),
            default=None,
        )

    def heightmap(self, kind: str = "ground", step: int = 8) -> list[list[int | None]]:
        """Sample X across rows, Z down. Nulls remain unknown or absent; no interpolation."""
        if type(step) is not int or not 1 <= step <= 257:
            raise ValueError("高度图步幅越界")
        if kind not in {"ground", "surface", "canopy", "water", "slope", "water_floor"}:
            raise ValueError("未知高度图")

        def sample(x, z):
            c = self.columns.get((x, z))
            if not c:
                return None
            if kind == "ground":
                return c.y
            if kind == "surface":
                return c.surface_y if c.surface_y is not None else c.y
            if kind == "water_floor":
                return c.y if c.water_y is not None else None
            if kind == "slope":
                return self.slope(x, z)
            return c.water_y if kind == "water" else c.canopy_y

        a, b, u, v = self.bounds
        return [[sample(x, z) for x in range(a, u + 1, step)] for z in range(b, v + 1, step)]

    @cached_property
    def stats(self) -> dict:
        ys = [v.y for v in self.columns.values()]
        categories = Counter(c.status for c in self.columns.values())
        slopes = Counter(self.slope(*p) for p in self.columns)
        available = {p for p, c in self.columns.items() if c.status in {"ground", "cover"}}
        largest = regions = 0
        while available:
            stack = [available.pop()]
            regions += 1
            size = 0
            while stack:
                p = stack.pop()
                size += 1
                for q in neighbors(*p):
                    if q in available and abs(self.columns[p].y - self.columns[q].y) <= 1:
                        available.remove(q)
                        stack.append(q)
            largest = max(largest, size)
        return dict(
            known=len(ys),
            unknown=(2 * self.radius + 1) ** 2 - len(ys),
            protected=sum(c.guarded or c.entity for c in self.columns.values()),
            elevation=(min(ys), max(ys)) if ys else None,
            water=sum(c.water_y is not None or c.ground == "water" for c in self.columns.values()),
            biomes=dict(Counter(c.biome for c in self.columns.values()).most_common(16)),
            surfaces=dict(Counter(c.ground for c in self.columns.values()).most_common(16)),
            categories=dict(categories),
            known_chunks=len({(x >> 4, z >> 4) for x, z in self.columns}),
            cliffs=sum(n for grade, n in slopes.items() if grade is not None and grade >= 4),
            max_slope=max((v for v in slopes if v is not None), default=None),
            largest_walkable=largest,
            regions=regions,
            bounds=self.bounds,
            version=self.world.terrain,
            sampled_at=self.sampled_at,
            source=self.source,
            cached_tiles=self.cached_tiles,
        )


class SurveyCache:
    """Opt-in, short-lived tiles for repeated planning. Never used by execution."""

    def __init__(self) -> None:
        self.tiles: dict[tuple, tuple[float, dict[XZ, Surface]]] = {}
        self.identity = None
        self.revision = 0

    def invalidate(self, x: int, z: int) -> None:
        self.revision += 1
        for tile in list(self.tiles):
            a, b, w, d = tile
            if a <= x < a + w and b <= z < b + d:
                self.tiles.pop(tile)


def _parse(row: list, world: World) -> tuple[XZ, Surface]:
    if not isinstance(row, list) or len(row) != (14 if world.terrain == 2 else 6):
        raise GameError("未知勘测格式")
    x, y, z, block, biome, guard, *detail = row
    if (
        any(type(i) is not int for i in (x, y, z))
        or not world.floor <= y <= world.ceiling
        or type(guard) is not bool
        or not all(isinstance(s, str) and s for s in (block, biome))
    ):
        raise GameError("无效勘测列")
    if not detail:
        return (x, z), Surface(y, block, biome, guard)
    top, visible, tree, water, entity, cover, ground, below = detail
    if (
        type(top) is not int
        or not y <= top <= world.ceiling
        or any(k is not None and (type(k) is not int or not y < k <= top) for k in (tree, water))
        or type(entity) is not bool
        or not isinstance(cover, list)
        or not all(isinstance(s, str) for s in (visible, ground, below, *cover))
        or ground.split("[")[0] != block
    ):
        raise GameError("无效地表状态")
    return (x, z), Surface(
        y, block, biome, guard, top, visible, tree, water, entity, tuple(cover), ground, below
    )


async def survey(
    game: FabricGame, radius: int = 128, *, cache: SurveyCache | None = None
) -> Survey:
    if type(radius) is not int or not 1 <= radius <= 128:
        raise ValueError("勘测半径越界")
    world = await game.info()
    px, _, pz = world.player
    cache = cache or SurveyCache()
    epoch = game.terrain_epoch
    identity = game, world, radius, epoch
    if cache.identity != identity:
        cache.tiles.clear()
        cache.identity = identity
        cache.revision += 1
    revision = cache.revision
    columns = {}
    stamp = time.time()
    reused = 0
    for x in range(px - radius, px + radius + 1, 128):
        for z in range(pz - radius, pz + radius + 1, 128):
            w, d = min(128, px + radius + 1 - x), min(128, pz + radius + 1 - z)
            key = x, z, w, d
            now = time.time()
            if key in cache.tiles and 0 <= now - cache.tiles[key][0] <= 5:
                cached_at, tile = cache.tiles[key]
                stamp = min(stamp, cached_at)
                reused += 1
            else:
                params = {"detail": 2} if world.terrain == 2 else {}
                data = await game.call("survey", x=x, z=z, width=w, depth=d, **params)
                if revision != cache.revision or game.terrain_epoch != epoch:
                    raise GameError("勘测期间场地已变化，请重新勘测")
                tile = {}
                for row in data["columns"]:
                    p, c = _parse(row, world)
                    if p in tile or not (x <= p[0] < x + w and z <= p[1] < z + d):
                        raise GameError("勘测坐标越界或重复")
                    tile[p] = c
                cache.tiles[key] = now, tile
            columns.update(tile)
    if not columns:
        raise GameError("场地未加载")
    return Survey(world, columns, radius, stamp, "fabric/26.1", reused)


def translate(p: Cell, offset: Cell) -> Cell:
    return p[0] + offset[0], p[1] + offset[1], p[2] + offset[2]


@dataclass(frozen=True)
class Plan:
    blueprint: Blueprint
    world: World
    origin: Cell
    stats: dict
    ground: Mapping[Cell, str]
    nonce: str
    first_world: str = ""
    turns: int = 0
    foundation: Mapping[Cell, str] = field(default_factory=dict)
    approach: Mapping[Cell, str] = field(default_factory=dict)
    originals: Mapping[Cell, str] = field(default_factory=dict)
    witnesses: Mapping[Cell, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if type(self.turns) is not int or not 0 <= self.turns < 4:
            raise ValueError("朝向越界")
        for name in ("ground", "foundation", "approach", "originals", "witnesses"):
            object.__setattr__(self, name, MappingProxyType(dict(getattr(self, name))))

    @cached_property
    def bounds(self) -> tuple[int, ...]:
        w, h, d = self.blueprint.size
        if self.turns % 2:
            w, d = d, w
        low = list(self.origin)
        high = list(translate(self.origin, (w - 1, h - 1, d - 1)))
        for positions in (self.foundation, self.approach):
            for p in positions:
                for i in range(3):
                    low[i] = min(low[i], p[i])
                    high[i] = max(high[i], p[i])
        return tuple(low + high)

    @cached_property
    def key(self) -> str:
        data = [
            self.original_identity,
            self.bounds,
            self.blueprint.version,
            self.nonce,
            sorted(self.ground.items()),
            "air-only-bottom-up-v1",
        ]
        if self.turns or self.foundation or self.approach or self.originals:
            data[-1] = [
                "terrain-cas-v2",
                self.origin,
                self.turns,
                sorted(self.foundation.items()),
                sorted(self.approach.items()),
                sorted(self.originals.items()),
            ]
        if self.witnesses:
            data.append(sorted(self.witnesses.items()))
        return digest(data)

    def approval(self, rollback: bool = False) -> str:
        return digest([self.key, self.world.identity, "rollback" if rollback else "build"])

    def original(self, p: Cell) -> str:
        return self.originals.get(p, "air")

    def targets(self) -> dict[Cell, str]:
        bp = self.blueprint.transform(self.turns) if self.turns else self.blueprint
        result = {translate(p, self.origin): b for p, b in bp.blocks.items()}
        for extra in (self.foundation, self.approach):
            if not result.keys().isdisjoint(extra):
                raise GameError("地形适配与原建筑重叠")
            result.update(extra)
        if not result.keys() >= self.originals.keys():
            raise GameError("原状态超出批准目标")
        return result

    def diff(self) -> dict[Cell, tuple[str, str]]:
        return {
            p: (original, target)
            for p, target in self.targets().items()
            if (original := self.original(p)) != target
        }

    def preview(self) -> Blueprint:
        if not (self.turns or self.approach or self.foundation):
            return self.blueprint
        x, y, z, u, v, w = self.bounds
        blocks = {translate(p, (-x, -y, -z)): b for p, b in self.targets().items()}
        return Blueprint(
            self.blueprint.name, self.blueprint.method, blocks, (u - x + 1, v - y + 1, w - z + 1)
        )

    @cached_property
    def count(self) -> int:
        if self.originals:
            return sum(self.original(p) != b for p, b in self.targets().items())
        return (
            len(self.blueprint.blocks)
            - self.blueprint.materials.get("air", 0)
            + sum(b != "air" for group in (self.foundation, self.approach) for b in group.values())
        )

    @property
    def original_identity(self) -> tuple[str, str, str]:
        return (self.first_world or self.world.world, self.world.save, self.world.dimension)

    def pack(self) -> dict:
        return dict(
            identity=self.original_identity,
            origin=self.origin,
            stats=self.stats,
            ground=[[*p, b] for p, b in self.ground.items()],
            nonce=self.nonce,
            turns=self.turns,
            foundation=[[*p, b] for p, b in self.foundation.items()],
            approach=[[*p, b] for p, b in self.approach.items()],
            originals=[[*p, b] for p, b in self.originals.items()],
            witnesses=[[*p, b] for p, b in self.witnesses.items()],
            key=self.key,
        )

    @classmethod
    def restore(cls, bp: Blueprint, world: World, data: dict) -> "Plan":
        plan = cls(
            bp,
            world,
            tuple(data["origin"]),
            data["stats"],
            {(x, y, z): b for x, y, z, b in data["ground"]},
            data["nonce"],
            data["identity"][0],
            data.get("turns", 0),
            {(x, y, z): b for x, y, z, b in data.get("foundation", ())},
            {(x, y, z): b for x, y, z, b in data.get("approach", ())},
            {(x, y, z): b for x, y, z, b in data.get("originals", ())},
            {(x, y, z): b for x, y, z, b in data.get("witnesses", ())},
        )
        if (
            list(plan.original_identity) != data["identity"]
            or plan.key != data["key"]
            or plan.first_world != world.world
            and plan.key not in world.resumed
        ):
            raise GameError("世界或蓝图已变，请重新勘测")
        return plan


def locate(bp: Blueprint, site: Survey) -> Plan:
    """Integral masks for obstacles and height discontinuities. Prefer an open foreground."""
    if site.world.terrain >= 2:
        from .terrain import candidates

        return candidates(bp, site, limit=1)[0]
    world = site.world
    px, _, pz = world.player
    w, h, d = bp.size
    r = site.radius
    n = 2 * r + 1
    if max(w, d) > n:
        raise GameError("占地过大，请降低复刻高度")
    if not any(y == 0 and b != "air" for (_, y, _), b in bp.blocks.items()):
        raise GameError("底层没有可接地的建筑构件")

    # All columns must be loaded, natural and level. Prefix sums avoid scanning each footprint.
    def integral(test):
        rows = [[0] * (n + 1) for _ in range(n + 1)]
        for i in range(n):
            total = 0
            for k in range(n):
                x, z = px - r + i, pz - r + k
                cell = site.columns.get((x, z))
                total += test(x, z, cell)
                rows[i + 1][k + 1] = rows[i][k + 1] + total
        return rows

    def blocked(x, z, c):
        return int(
            c is None
            or c.status != "ground"
            or c.y + h > world.ceiling
            or (abs(x - px) <= 1 and abs(z - pz) <= 1)
        )

    mask = integral(blocked)
    elev = integral(lambda x, z, c: c.y if c else 0)
    square = integral(lambda x, z, c: c.y * c.y if c else 0)

    def area(grid, i, k):
        return grid[i + w][k + d] + grid[i][k] - grid[i + w][k] - grid[i][k + d]

    best = None
    for i in range(n - w + 1):
        for k in range(n - d + 1):
            if area(mask, i, k) or area(elev, i, k) ** 2 != w * d * area(square, i, k):
                continue
            x, z = px - r + i, pz - r + k
            y = site.columns[x, z].y + 1
            # Local front is -Z. Favor an axial approach with room to step back.
            score = (x + (w - 1) / 2 - px) ** 2 + (z - pz - 6) ** 2
            if best is None or score < best[0]:
                best = score, (x, y, z)
    if best is None:
        raise GameError("未找到连续平坦且无保护对象的场地，请换位置或减小高度")
    x, y, z = best[1]
    ground = {
        (i, y - 1, k): site.columns[i, k].ground for i in range(x, x + w) for k in range(z, z + d)
    }
    return Plan(bp, world, (x, y, z), site.stats, ground, uuid4().hex)
