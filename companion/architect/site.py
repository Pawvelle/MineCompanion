"""Bounded read-only survey and site selection, in absolute XYZ coordinates."""

from collections import Counter
from dataclasses import dataclass
from uuid import uuid4

from ..client import GameError
from ..world import Cell
from .blueprint import Blueprint, digest
from .game import FabricGame, World

GROUND = frozenset(
    "grass_block dirt stone coarse_dirt sand sandstone red_sand gravel "
    "podzol moss_block terracotta snow_block deepslate".split()
)


@dataclass(frozen=True)
class Surface:
    y: int
    ground: str
    biome: str
    guarded: bool


@dataclass(frozen=True)
class Survey:
    world: World
    columns: dict[tuple[int, int], Surface]
    radius: int

    @property
    def stats(self) -> dict:
        values = list(self.columns.values())
        ys = [v.y for v in values]
        return dict(
            known=len(ys),
            unknown=(2 * self.radius + 1) ** 2 - len(ys),
            protected=sum(c.guarded for c in values),
            elevation=(min(ys), max(ys)),
            water=sum(c.ground == "water" for c in values),
            biomes=dict(Counter(c.biome for c in values)),
        )


async def survey(game: FabricGame, radius: int = 128) -> Survey:
    if not 1 <= radius <= 128:
        raise ValueError("勘测半径越界")
    world = await game.info()
    px, _, pz = world.player
    columns = {}
    for x in range(px - radius, px + radius + 1, 128):
        for z in range(pz - radius, pz + radius + 1, 128):
            data = await game.call(
                "survey",
                x=x,
                z=z,
                width=min(128, px + radius + 1 - x),
                depth=min(128, pz + radius + 1 - z),
            )
            for i, y, k, b, biome, guard in data["columns"]:
                if type(guard) is not bool or (i, k) in columns:
                    raise GameError("无效勘测列")
                columns[i, k] = Surface(y, b, biome, guard)
    if not columns:
        raise GameError("场地未加载")
    return Survey(world, columns, radius)


def translate(p: Cell, offset: Cell) -> Cell:
    return p[0] + offset[0], p[1] + offset[1], p[2] + offset[2]


@dataclass(frozen=True)
class Plan:
    blueprint: Blueprint
    world: World
    origin: Cell
    stats: dict
    ground: dict[Cell, str]
    nonce: str
    first_world: str = ""

    @property
    def bounds(self) -> tuple[int, ...]:
        return self.origin + translate(self.origin, tuple(n - 1 for n in self.blueprint.size))

    @property
    def key(self) -> str:
        return digest(
            [
                self.original_identity,
                self.bounds,
                self.blueprint.version,
                self.nonce,
                sorted(self.ground.items()),
                "air-only-bottom-up-v1",
            ]
        )

    def approval(self, rollback: bool = False) -> str:
        return digest([self.key, self.world.identity, "rollback" if rollback else "build"])

    def targets(self) -> dict[Cell, str]:
        return {translate(p, self.origin): b for p, b in self.blueprint.blocks.items()}

    @property
    def count(self) -> int:
        return len(self.blueprint.blocks) - self.blueprint.materials.get("air", 0)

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
            or c.guarded
            or c.ground not in GROUND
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
