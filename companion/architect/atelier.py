"""Data-driven layout, draw order and editable provenance for axial masonry structures."""

import math
from collections import Counter
from dataclasses import asdict, dataclass
from functools import cached_property

from ..world import Cell
from .blueprint import PALETTE, Blueprint, check_size
from .geometry import Field, beam
from .landmarks import Reference


@dataclass(frozen=True)
class Elevation:
    """Measured dimensions in metres. The two estimated stations are explicit inputs."""

    nave_length: float
    nave_width: float
    cross_width: float
    aisle_width: float
    front_width: float
    rose: float
    side_rose: float
    bays: int
    east_curve: float
    rose_height: float
    vault: float
    ridge: float
    parapet: float
    tower: float

    @classmethod
    def paris(cls, ref: Reference) -> "Elevation":
        if ref.family != "cathedral" or len(ref.levels) != 4:
            raise ValueError("缺少哥特教堂的测量标高")
        return cls(60, 13, 14, 5.9, 43.5, 9.7, 13.1, 10, 101, 27.2, *ref.levels)


@dataclass(frozen=True)
class Layout:
    size: Cell
    scale: float
    survey: Elevation
    transept: tuple[int, int]
    bays: tuple[int, ...]
    choir: tuple[int, ...]
    axes: tuple[int, int, int]
    levels: tuple[int, int, int, int]

    @classmethod
    def solve(cls, ref: Reference, h: int, data: Elevation) -> "Layout":
        """Quantize shared stations once. Adjacent elements cannot accumulate rounding drift."""
        if type(h) is not int or not 120 <= h <= 192:
            raise ValueError("细部重建需要 120–192 格高度，建议 144 格")
        if not all(
            type(x) in (int, float) and math.isfinite(x) and x > 0
            for x in (*asdict(data).values(), ref.width_m, ref.height_m, ref.depth_m)
        ):
            raise ValueError("测量值必须是有限正数")
        scale = h / ref.height_m
        w, d = round(ref.width_m * scale), round(ref.depth_m * scale)
        check_size((w, h, d))
        a = round(data.nave_length * scale)
        b = round((data.nave_length + data.cross_width) * scale)
        c = round(data.east_curve * scale)
        levels = tuple(round(v * scale) for v in (data.vault, data.ridge, data.parapet, data.tower))
        if not (
            type(data.bays) is int
            and 6 <= data.bays <= 20
            and 7 * data.bays <= a < b - 15 < c - 44 < d - 66
            and 0.41 * w < d - c < 0.68 * w
            and data.nave_width + 4 * data.aisle_width < data.front_width < ref.width_m
            and data.rose < data.nave_width
            and data.side_rose <= data.cross_width
            and data.rose_height + data.rose / 2 < data.vault
            and data.vault < data.ridge <= data.parapet < data.tower < ref.height_m
            and min(levels) >= 38
        ):
            raise ValueError("交叉口、开间、屋顶或回廊约束不相容")
        bays = tuple(round(i * a / data.bays) for i in range(data.bays + 1))
        choir = tuple(round(b + (c - b) * i / 4) for i in range(5))
        axes = tuple(
            round(w / 2 - (data.nave_width / 2 + i * data.aisle_width) * scale) for i in range(3)
        )
        return cls((w, h, d), scale, data, (a, b), bays, choir, axes, levels)

    @cached_property
    def tasks(self) -> dict[str, dict]:
        # Later tasks attach to the datums or supports of earlier tasks.
        return {
            "floor": dict(label="五廊地面", after=[]),
            "nave/aisles": dict(label="中殿与双侧廊", after=["floor"]),
            "nave/ribs": dict(label="柱列与六分肋架", after=["nave/aisles"]),
            "nave/flyers": dict(label="侧墙飞扶壁", after=["nave/aisles"]),
            "east/apse": dict(label="后殿与双回廊", after=["nave/ribs"]),
            "east/flyers": dict(label="放射式飞扶壁", after=["east/apse"]),
            "cross/transept": dict(label="横厅山墙与花窗", after=["nave/aisles"]),
            "cross/roof": dict(label="交叉屋面", after=["cross/transept", "east/apse"]),
            "cross/spire": dict(label="八角尖塔", after=["cross/roof"]),
            "west/towers": dict(label="双塔与钟楼开口", after=["floor"]),
            "west/portals": dict(label="三座门廊", after=["west/towers"]),
            "west/kings": dict(label="王廊与栏杆", after=["west/portals"]),
            "west/rose": dict(label="西玫瑰窗与侧窗", after=["west/kings"]),
            "west/gallery": dict(label="镂空上廊", after=["west/rose"]),
        }


class Masonry:
    """Symmetric voxel field. Ownership follows the last surface deposited at a cell."""

    def __init__(self, layout: Layout):
        self.layout = layout
        self.w, self.h, self.d = layout.size
        self.mid = (self.w - 1) / 2
        self.field = Field()
        self.owner: dict[Cell, str] = {}
        self.current = ""
        self.done: set[str] = set()
        self.adjustments: list[dict] = []

    def begin(self, task: str) -> None:
        if task not in self.layout.tasks or set(self.layout.tasks[task]["after"]) - self.done:
            raise ValueError("构件缺少前置支撑")
        self.current = task
        self.done.add(task)

    def put(self, x: int, y: int, z: int, block: str) -> None:
        if not self.current or block not in PALETTE:
            raise ValueError("未登记的构件或材料")
        if not 0 <= x < self.w or not 0 <= y < self.h or not 0 <= z < self.d:
            raise ValueError(f"构件 {self.current} 超出局部包围盒 {(x, y, z)}")
        pair = ((x, y, z), (self.w - 1 - x, y, z))
        self.field.add(pair, block)
        self.owner.update(dict.fromkeys(pair, self.current))

    def line(self, a: Cell, b: Cell, block: str) -> None:
        for p in beam(a, b):
            self.put(*p, block)

    def anchor_trim(self, trim: list[Cell], depth: int, material: str) -> None:
        """Repair isolated single ornaments along +Z, only into an existing visible wall."""
        cells = self.field.blocks
        for x, y, z in trim:
            if (x, y, z) not in cells or (x, y, z + 1) in cells:
                continue
            if any(
                (x + i, y + j, k) in cells
                for i, j in ((-1, 0), (1, 0), (0, -1), (0, 1))
                for k in range(z + 1)
            ):
                continue
            support = next((k for k in range(z + 2, z + depth + 1) if (x, y, k) in cells), None)
            if support is not None:
                for k in range(z + 1, support):
                    self.put(x, y, k, material)
                self.adjustments.append(dict(task=self.current, point=(x, y, z), support_z=support))

    def finish(self, name: str) -> tuple[Blueprint, dict]:
        if self.done != self.layout.tasks.keys():
            raise ValueError("尚有构件未生成")
        bp = Blueprint(name, "参数化重建 · 分层构件", self.field.blocks, self.layout.size)
        parts = {}
        for task, spec in self.layout.tasks.items():
            points = [p for p, k in self.owner.items() if k == task]
            if not points:
                raise ValueError(f"构件完全被遮盖 {task}")
            bounds = [f(v) for f in (min, max) for v in zip(*points, strict=True)]
            parts[task] = dict(
                **spec,
                bounds=bounds,
                count=len(points),
                materials=dict(Counter(bp.blocks[p] for p in points)),
            )
        # Compact column runs persist the exact selection mask through offline re-opening.
        keys = list(parts)
        runs = []
        for x, z, y in sorted((x, z, y) for x, y, z in self.owner):
            k = keys.index(self.owner[x, y, z])
            if runs and runs[-1][:2] == [x, z] and runs[-1][4] == k and runs[-1][3] + 1 == y:
                runs[-1][3] = y
            else:
                runs.append([x, z, y, y, k])
        return bp, dict(
            layout=asdict(self.layout),
            parts=parts,
            spans=encode_runs(runs),
            adjustments=self.adjustments,
        )


def encode_runs(runs: list[list[int]]) -> str:
    import base64
    import struct
    import zlib

    raw = b"".join(struct.pack(">4HB", *row) for row in runs)
    return base64.b64encode(zlib.compress(raw)).decode("ascii")


def selection(bp: Blueprint, meta: dict, key: str) -> set[Cell]:
    """Decode only inert, bounded masks. Reject a damaged or stale partition."""
    import base64
    import struct
    import zlib

    keys = list(meta["parts"])
    if key not in keys or len(meta["spans"]) > 4_000_000:
        raise ValueError("无效构件选择")
    target = keys.index(key)
    reader = zlib.decompressobj()
    try:
        raw = reader.decompress(
            base64.b64decode(meta["spans"], validate=True), 9 * len(bp.blocks) + 1
        )
    except (ValueError, zlib.error):
        raise ValueError("构件索引无效") from None
    if not reader.eof or reader.unused_data or len(raw) % 9:
        raise ValueError("构件索引无效")
    points = set()
    budget = len(bp.blocks)
    for x, z, lo, hi, k in struct.iter_unpack(">4HB", raw):
        budget -= hi - lo + 1
        if lo > hi or budget < 0 or k >= len(keys):
            raise ValueError("构件索引越界")
        if k == target:
            points.update((x, y, z) for y in range(lo, hi + 1))
    if budget or len(points) != meta["parts"][key]["count"] or not points <= bp.blocks.keys():
        raise ValueError("构件与蓝图不匹配")
    return points
