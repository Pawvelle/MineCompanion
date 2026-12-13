"""Independent ND-West-1 probes. Sources, registration and tolerances in REFERENCE.md.

The only inputs are occupied cells and their materials. A missing cell in these optical
sections is unmodelled. It provides no evidence about what is in the game world.
"""

from collections.abc import Iterable
from itertools import groupby, pairwise
from math import atan2, cos, hypot, pi, sin
from statistics import median

from .blueprint import Blueprint

_PROTOCOL = "ND-West-1"
_VOID = {"air", "cave_air", "void_air", "structure_void"}
_GLASS = {
    "glass",
    "glass_pane",
    "lapis_block",
    "blue_concrete",
    "cyan_concrete",
    "purple_concrete",
    "light_blue_concrete",
    "magenta_concrete",
    "red_concrete",
    "pink_concrete",
    "lime_concrete",
    "orange_concrete",
}
_DARK = {
    "black_concrete",
    "gray_concrete",
    "dark_oak_planks",
    "brown_concrete",
    "spruce_planks",
    "blackstone",
    "polished_blackstone",
}
# West-to-east stations digitized from Hunnewell's plan, fig. 535, independently of the model.
_STATIONS = (21.5, 27.3, 32.8, 37.7, 43.0, 48.5, 53.8)
_CROSSING = 66.1
type Surface = dict[tuple[int, int], tuple[int, str]]


def _span(values: Iterable[int], scale: float) -> float:
    points = list(values)
    return round((max(points) - min(points) + 1) / scale, 2) if points else 0.0


def _bands(mask: Iterable[bool]) -> list[tuple[int, int]]:
    """Closed intervals of consecutive positive samples."""
    return [
        (v[0], v[-1])
        for value, run in groupby(enumerate(mask), key=lambda t: t[1])
        if value and (v := [i for i, _ in run])
    ]


def _changes(sequence: list) -> int:
    return sum(a != b for a, b in pairwise(sequence))


class _Survey:
    """Index the first visible surfaces in three views using a single scale."""

    def __init__(self, bp: Blueprint):
        blocks = {
            p: name for p, raw in bp.blocks.items() if (name := raw.partition("[")[0]) not in _VOID
        }
        if not blocks:
            raise ValueError("参考审查需要可见实体")
        extents = [(min(v), max(v)) for v in zip(*blocks, strict=True)]
        w, h, d = (hi - lo + 1 for lo, hi in extents)
        self.size = w, h, d
        self.s = h / 96.0
        self.cx = (w - 1) / 2
        self.x = [(i - self.cx) / self.s for i in range(w)]
        self.y = [(i + 0.5) / self.s for i in range(h)]
        self.z = [(i + 0.5) / self.s for i in range(d)]
        self.front: Surface = {}
        self.sides: tuple[Surface, Surface] = ({}, {})
        self.crown: dict[tuple[int, int], int] = {}
        self.apse: dict[int, set[int]] = {}
        self.cells = set()
        (ox, _), (oy, _), (oz, _) = extents
        for (i, j, k), name in blocks.items():
            x, y, z = i - ox, j - oy, k - oz
            self.cells.add((x, y, z))
            if self.z[z] <= 9:
                self.front[x, y] = min((z, name), self.front.get((x, y), (d, "")))
            if abs(self.x[x]) >= 17:
                side = self.sides[int(self.x[x] > 0)]
                side[z, y] = min((min(x, w - 1 - x), name), side.get((z, y), (w, "")))
            if 1 <= self.y[y] <= 14:
                self.apse.setdefault(z, set()).add(x)
            self.crown[x, z] = max(y, self.crown.get((x, z), -1))

    def i(self, x: float) -> int:
        return round(x * self.s + self.cx)

    def j(self, distance: float) -> int:
        return round(distance * self.s - 0.5)

    def band(self, lo: float, hi: float) -> range:
        return range(self.j(lo), self.j(hi) + 1)

    def strip(self, lo: float, hi: float) -> range:
        return range(self.i(lo), self.i(hi) + 1)

    def opening(self, x: int, y: int, depth: float) -> bool:
        hit = self.front.get((x, y))
        return not hit or hit[0] / self.s >= depth or hit[1] in _DARK | _GLASS

    def west(self, checks: dict, metrics: dict) -> None:
        widths = [
            _span((x for x, j in self.front if j == self.j(y)), self.s) for y in (7, 11, 19, 23, 35)
        ]
        top = max((y + 1 for x, y in self.front if abs(self.x[x]) <= 4), default=0) / self.s
        towers, windows = [], []
        for sign in (-1, 1):
            height = max((y + 1 for x, y in self.front if sign * self.x[x] > 5), default=0)
            towers.append(round(height / self.s, 2))
            rows = self.band(49, 58)
            stripes = _bands(
                sum(self.opening(x, y, 4) for y in rows) >= len(rows) * 0.60
                for x in self.strip(*sorted((sign * 7.5, sign * 19.5)))
            )
            windows.append(len(stripes))
        section = [x for x, y in self.front if y == self.j(54)]
        half_widths = [
            _span((x for x in section if sign * self.x[x] > 0), self.s) for sign in (-1, 1)
        ]
        gap = not any(abs(self.x[x]) < 3 for x in section)
        checks["西立面宽高"] = abs(median(widths) - 43.5) <= 3 and abs(top - 45) <= 3
        checks["双塔与中隙"] = (
            gap and min(half_widths) >= 8 and all(abs(t - 69) <= 2.5 for t in towers)
        )
        checks["塔上成对长孔"] = min(windows) >= 2
        metrics["west"] = dict(
            widths_m=widths,
            center_height_m=round(top, 2),
            tower_heights_m=towers,
            tower_spans_m=half_widths,
            clear_gap_at_54m=gap,
            dark_stripes=windows,
        )

    def portals(self, checks: dict, metrics: dict) -> None:
        portals = []
        for center in (-12, 0, 12):
            shadow = [
                self.opening(x, y, 3.5)
                for x in self.strip(center - 3.5, center + 3.5)
                for y in self.band(1.5, 5)
            ]
            rows = [
                tuple(self.front.get((x, y)) for x in self.strip(center - 5, center + 5))
                for y in self.band(6, 14)
            ]
            portals.append(
                dict(
                    shadow=round(sum(shadow) / len(shadow), 3),
                    max_edges=max(_changes(row) for row in rows),
                    profiles=len(set(rows)),
                )
            )
        checks["西面三门和券层"] = all(
            p["shadow"] >= 0.18 and p["max_edges"] >= 4 and p["profiles"] >= 3 for p in portals
        )
        edges = max(
            _changes([self.front.get((x, y)) for x in self.strip(-21.75, 21.75)])
            for y in self.band(16, 21)
        )
        checks["王像带重复细节"] = edges >= 22
        metrics.update(portals=portals, gallery_edges=edges)

    def rose(self, surface: Surface, side: bool) -> dict:
        """Identify the strongest glass-to-surround contrast within a fixed aperture region."""
        r = (13.1 if side else 9.7) * self.s / 2
        glass = {
            p for p, (_, name) in surface.items() if name in _GLASS or "_stained_glass" in name
        }
        cx = self.j(_CROSSING) if side else self.cx
        offsets = range(-round(2 * self.s), round(2 * self.s) + 1) if side else (0,)
        heights = self.band(18, 29) if side else self.band(25.2, 29.2)
        disk, rim = [], []
        reach = int(1.35 * r) + 1
        for a in range(-reach, reach + 1):
            for b in range(-reach, reach + 1):
                u = a + int(cx) - cx
                dist = hypot(u, b) / r
                if dist <= 1:
                    disk.append((a, b))
                elif 1.05 <= dist <= 1.35:
                    rim.append((a, b))

        def contrast(center: tuple[int, int]) -> float:
            x, y = center
            return sum((x + a, y + b) in glass for a, b in disk) / len(disk) - sum(
                (x + a, y + b) in glass for a, b in rim
            ) / len(rim)

        x, y = max(((int(cx) + dx, y) for dx in offsets for y in heights), key=contrast)
        hit = [(a, b) for a, b in disk if (x + a, y + b) in glass]
        ratio = len(hit) / len(disk)
        sectors = len(
            {
                int((atan2(b, a + int(cx) - cx) % (2 * pi)) * 4 / pi) % 8
                for a, b in hit
                if hypot(a + int(cx) - cx, b) > r * 0.25
            }
        )
        spans = [_span((p[i] for p in hit), self.s) for i in (0, 1)]
        spokes = 0
        for factor in (0.60, 0.72, 0.84):
            samples = [
                (
                    round(x + cx - int(cx) + r * factor * cos(k * pi / 24)),
                    round(y + r * factor * sin(k * pi / 24)),
                )
                in glass
                for k in range(48)
            ]
            spokes = max(spokes, _changes(samples + samples[:1]))
        delta = contrast((x, y))
        ok = (
            0.18 <= ratio <= 0.90
            and delta >= 0.1
            and sectors >= 6
            and spokes >= 8
            and min(spans) >= 0.65 * 2 * r / self.s
        )
        return dict(
            passed=ok,
            center_m=[round((x + 0.5) / self.s, 2) if side else 0, round((y + 0.5) / self.s, 2)],
            color_fraction=round(ratio, 3),
            contrast=round(delta, 3),
            octants=sectors,
            spans_m=spans,
            edge_crossings=spokes,
        )

    def nave(self, checks: dict, metrics: dict) -> None:
        vault, ridge = [], []
        for z in (24.5, 30, 35, 40, 46, 51, 56):
            for x in (int(self.cx), int(self.cx + 0.5)):
                column = x, self.j(z)
                roof = self.crown.get(column, -1)
                ridge.append(round((roof + 1) / self.s, 2))
                y = next((y for y in self.band(5, 45) if (x, y, column[1]) in self.cells), 0)
                vault.append(round(y / self.s, 2))
        open_pairs = sum(min(a, b) >= 29 for a, b in zip(vault[::2], vault[1::2], strict=True))
        checks["中殿拱顶与屋面"] = (
            open_pairs >= 5 and abs(median(vault) - 33) <= 4 and abs(median(ridge) - 43) <= 4
        )
        columns = []
        for center in (-11.6, -6.8, 6.8, 11.6):
            xs, ys, zs = (
                self.strip(center - 1.7, center + 1.7),
                self.band(2.5, 6.5),
                self.band(19, 56),
            )
            runs = _bands(
                any(sum((x, y, z) in self.cells for y in ys) >= len(ys) * 2 / 3 for x in xs)
                for z in zs
            )
            detected = [
                round((zs.start + (lo + hi + 1) / 2) / self.s, 2)
                for lo, hi in runs
                if (hi - lo + 1) / self.s <= 3.5
            ]
            count = sum(any(abs(s - z) <= 2.2 for z in detected) for s in _STATIONS)
            columns.append(dict(x_m=center, z_m=detected, matched=count))
        checks["双侧四排离散柱列"] = all(c["matched"] >= 4 for c in columns)
        metrics["nave"] = dict(
            clear_stations=open_pairs, vault_m=vault, ridge_m=ridge, rows=columns
        )

    def _flyer(self, sign: int, z: int) -> bool:
        samples = [
            (x, self.crown.get((x, z), -1))
            for x in [self.i(sign * r) for r in (10, 11.5, 13, 14.5, 16, 17.5)]
        ]
        if any(not 14 <= (y + 1) / self.s <= 37 for _, y in samples):
            return False
        descent = (samples[0][1] - samples[-1][1]) / self.s
        void = sum((x, y - round(2.7 * self.s), z) not in self.cells for x, y in samples)
        return 1.5 <= descent <= 12 and void >= 3

    def exterior(self, checks: dict, metrics: dict) -> None:
        zs = self.band(20, 57)
        wings = [len(_bands(self._flyer(sign, z) for z in zs)) for sign in (-1, 1)]
        checks["两侧飞扶壁"] = min(wings) >= 4
        widths = [
            _span(self.apse.get(round(f * (self.size[2] - 1)), ()), self.s)
            for f in (0.80, 0.90, 0.94, 0.97)
        ]
        error = sum(abs(w - t) for w, t in zip(widths, (45, 37, 30, 17), strict=True)) / 4
        checks["后殿平面收分"] = error <= 6 and widths[0] - widths[-1] >= 14
        metrics.update(flyer_bands=wings, apse_widths_m=widths, apse_mae_m=round(error, 2))
        high = [(x, y, z) for x, y, z in self.cells if self.y[y] >= 70]
        axis = (median(self.x[x] for x, _, _ in high), median(self.z[z] for _, _, z in high))
        continuous = len({y for _, y, _ in high}) == sum(y >= 70 for y in self.y)
        spans = []
        for lo, hi in ((48, 61), (73, 83), (90, 96)):
            points = [
                (x, z)
                for x, y, z in self.cells
                if lo <= self.y[y] < hi and abs(self.z[z] - _CROSSING) < 11 and abs(self.x[x]) < 11
            ]
            spans.append(max(_span((p[i] for p in points), self.s) for i in (0, 1)))
        checks["交叉部尖塔"] = (
            continuous
            and abs(axis[0]) <= 2
            and abs(axis[1] - _CROSSING) <= 4
            and spans[0] > spans[1] >= spans[2] > 0
            and spans[2] <= 5
        )
        metrics["spire"] = dict(
            axis_xz_m=[round(x, 2) for x in axis], continuous=continuous, spans_m=spans
        )


def assess(bp: Blueprint) -> dict:
    """Screen a west-facing cathedral against independent historical evidence, never its name."""
    survey = _Survey(bp)
    w, h, d = survey.size
    checks = {
        "可辨细节的分辨率": h >= 120,
        "长宽高关系": abs(w / survey.s - 48) <= 2 and abs(d / survey.s - 127) <= 3,
    }
    metrics = {
        "size": [w, h, d],
        "blocks_per_m": round(survey.s, 5),
        "width_m": round(w / survey.s, 2),
        "length_m": round(d / survey.s, 2),
    }
    if h >= 48 and 28 <= w / survey.s <= 70 and 85 <= d / survey.s <= 160:
        survey.west(checks, metrics)
        survey.portals(checks, metrics)
        metrics["roses"] = {}
        for name, surface, side in (
            ("西", survey.front, False),
            ("北", survey.sides[0], True),
            ("南", survey.sides[1], True),
        ):
            item = survey.rose(surface, side)
            metrics["roses"][name] = item
            checks[name + "玫瑰与窗棂"] = item["passed"]
        survey.nave(checks, metrics)
        survey.exterior(checks, metrics)
    else:
        metrics["unmeasured"] = "包络超出参考域，未运行局部探针。"
    failed = [k for k, v in checks.items() if not v]
    summary = "需复核 " + "、".join(failed) if failed else "通过全部已定义的几何探针"
    return dict(
        protocol=_PROTOCOL,
        passed=not failed,
        checks=checks,
        metrics=metrics,
        summary=summary + "。仍需人工比对实景，施工一致性另行检查。",
        evidence={
            "sources": "docs/architect/high-fidelity/REFERENCE.md",
            "published": "P/W/I/S 的尺寸、窗与拱廊结构",
            "estimated": "D 的柱位、横厅与后殿，F 的西立面标高和门轴",
            "unverified": "雕像身份、真实材料、实测网格、完整内部和现场状态",
        },
        limitations=["独立几何探针，不能换算为照片相似度。", "按可见方块色类估算窗格。"],
    )
