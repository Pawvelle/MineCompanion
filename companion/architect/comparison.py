"""Align two sparse solids and report geometry metrics without declaring authenticity."""

from dataclasses import dataclass
from math import sqrt

from ..world import Cell
from .blueprint import Blueprint

_SAMPLE_LIMIT = 1024
_EMPTY = {"air", "cave_air", "void_air", "structure_void"}
type Intervals = list[list[tuple[int, int]]]


@dataclass(frozen=True)
class _Solid:
    occupied: set[Cell]
    size: Cell


def _trim(bp: Blueprint, turns: int) -> _Solid:
    # Work only with occupancy. Directional state conversion is unnecessary for geometry.
    cells = set()
    for (x, y, z), block in bp.blocks.items():
        if block.partition("[")[0] in _EMPTY:
            continue
        for _ in range(turns):
            x, z = -z, x
        cells.add((x, y, z))
    if not cells:
        raise ValueError("蓝图无可对齐的非空气体素。")
    x0, y0, z0 = (min(p[i] for p in cells) for i in range(3))
    shape = {(x - x0, y - y0, z - z0) for x, y, z in cells}
    return _Solid(shape, tuple(max(p[i] for p in shape) + 1 for i in range(3)))


@dataclass(frozen=True)
class _Grid:
    solid: _Solid
    pitch: int

    @property
    def origin(self) -> Cell:
        # Coordinates in a common integer grid. All edges and centres are integral.
        w, _, d = self.solid.size
        return -(w * self.pitch // 2), 0, -(d * self.pitch // 2)

    def intervals(self, other: "_Grid", axis: int) -> Intervals:
        """Intersect each fine interval with at most two coarser intervals."""
        offset = self.origin[axis] - other.origin[axis]
        step = other.pitch
        result = []
        for index in range(self.solid.size[axis]):
            lo = offset + index * self.pitch
            hi = lo + self.pitch
            first = max(0, lo // step)
            stop = min(other.solid.size[axis], (hi - 1) // step + 1)
            result.append(
                [(i, min(hi, (i + 1) * step) - max(lo, i * step)) for i in range(first, stop)]
            )
        return result


def _projection(a: _Grid, b: _Grid, intervals: list[Intervals], i: int, j: int) -> float:
    first = {(p[i], p[j]) for p in a.solid.occupied}
    second = {(p[i], p[j]) for p in b.solid.occupied}
    overlap = sum(
        du * dv
        for u, v in first
        for x, du in intervals[i][u]
        for y, dv in intervals[j][v]
        if (x, y) in second
    )
    return overlap / (len(first) * a.pitch**2 + len(second) * b.pitch**2 - overlap)


def _overlap(candidate: _Grid, reference: _Grid) -> dict:
    a, b = sorted((candidate, reference), key=lambda g: g.pitch)
    intervals = [a.intervals(b, axis) for axis in range(3)]
    xs, ys, zs = intervals
    shared = sum(
        dx * dy * dz
        for x, y, z in a.solid.occupied
        for i, dx in xs[x]
        for j, dy in ys[y]
        for k, dz in zs[z]
        if (i, j, k) in b.solid.occupied
    )
    cv = len(candidate.solid.occupied) * candidate.pitch**3
    rv = len(reference.solid.occupied) * reference.pitch**3
    return {
        "voxel_iou": shared / (cv + rv - shared),
        "reference_coverage": shared / rv,
        "candidate_coverage": shared / cv,
        "front_iou": _projection(a, b, intervals, 0, 1),
        "side_iou": _projection(a, b, intervals, 2, 1),
        "top_iou": _projection(a, b, intervals, 0, 2),
    }


def _sample(grid: _Grid) -> tuple[list[Cell], int]:
    cells = grid.solid.occupied
    exposed = sorted(
        (x, y, z)
        for x, y, z in cells
        if (x - 1, y, z) not in cells
        or (x + 1, y, z) not in cells
        or (x, y - 1, z) not in cells
        or (x, y + 1, z) not in cells
        or (x, y, z - 1) not in cells
        or (x, y, z + 1) not in cells
    )
    count = len(exposed)
    n = min(count, _SAMPLE_LIMIT)
    step = grid.pitch
    x0, y0, z0 = (v + step // 2 for v in grid.origin)
    points = []
    for i in range(n):
        # Use the midpoint of each equal-population stratum in XYZ order.
        x, y, z = exposed[(2 * i + 1) * count // (2 * n)]
        points.append((x0 + step * x, y0 + step * y, z0 + step * z))
    return points, count


type Tree = tuple[Cell, Tree | None, Tree | None]


def _tree(points: list[Cell], axis: int = 0) -> Tree | None:
    if not points:
        return None
    points.sort(key=lambda p: p[axis])
    mid = len(points) // 2
    child = (axis + 1) % 3
    return points[mid], _tree(points[:mid], child), _tree(points[mid + 1 :], child)


def _nearest(point: Cell, node: Tree | None, axis: int, best: float) -> float:
    if not node or not best:
        return best
    centre, left, right = node
    delta = point[axis] - centre[axis]
    if delta > 0:
        left, right = right, left
    x, y, z = point
    d2 = (x - centre[0]) ** 2 + (y - centre[1]) ** 2 + (z - centre[2]) ** 2
    child = (axis + 1) % 3
    best = _nearest(point, left, child, min(best, d2))
    if delta * delta < best:
        best = _nearest(point, right, child, best)
    return best


def _directed(source: list[Cell], target: list[Cell]) -> float:
    root = _tree(target.copy())
    return sum(sqrt(_nearest(p, root, 0, float("inf"))) for p in source) / len(source)


def compare(candidate: Blueprint, reference: Blueprint, turns: int = 0) -> dict:
    """Turn the reference clockwise around Y, normalize height, and compare occupied volumes."""
    if type(turns) is not int or turns not in range(4):
        raise ValueError("参考模型旋转次数须为顺时针 0 至 3 个直角。")
    if not isinstance(candidate, Blueprint) or not isinstance(reference, Blueprint):
        raise ValueError("对比需要候选蓝图与参考蓝图。")
    c, r = _trim(candidate, 0), _trim(reference, turns)
    cw, ch, cd = c.size
    rw, rh, rd = r.size
    # Setting pitches to twice the opposite height preserves half-block offsets exactly.
    a, b = _Grid(c, 2 * rh), _Grid(r, 2 * ch)
    metrics = _overlap(a, b)
    ca, total_a = _sample(a)
    rb, total_b = _sample(b)
    distance = (_directed(ca, rb) + _directed(rb, ca)) / (2 * a.pitch)
    width_error = abs(cw * rh - rw * ch) / (rw * ch)
    depth_error = abs(cd * rh - rd * ch) / (rd * ch)
    metrics.update(
        width_ratio_error=width_error,
        depth_ratio_error=depth_error,
        chamfer_blocks=distance,
    )
    if candidate.version == reference.version:
        caveat = "蓝图版本相同，仅供自检。"
    elif metrics["voxel_iou"] == 1:
        caveat = "对齐后占用体积相同，需核实参考来源独立性。"
    else:
        caveat = "须另核参考资料的来源和独立性。"
    summary = (
        f"参考顺时针旋转 {turns * 90}°，等比缩放 {ch / rh:.4g} 倍。"
        f"体素 IoU {metrics['voxel_iou']:.2%}，覆盖参考体积 {metrics['reference_coverage']:.2%}。"
        f"正、侧、顶轮廓 IoU 分别为 {metrics['front_iou']:.2%}、"
        f"{metrics['side_iou']:.2%}、{metrics['top_iou']:.2%}。"
        f"宽高比误差 {width_error:.2%}，深高比误差 {depth_error:.2%}。"
        f"边界体素中心采样 {len(ca)} / {len(rb)} 点，双向 Chamfer {distance:.3f} 候选格。"
        f"分辨率和采样会影响距离。{caveat}"
    )
    return {
        "metrics": metrics,
        "summary": summary,
        "candidate_sha256": candidate.version,
        "reference_sha256": reference.version,
        "alignment": {
            "turns": turns,
            "candidate_size": c.size,
            "reference_rotated_size": r.size,
            "reference_scale": ch / rh,
            "origin": "bottom_center",
            "trim_empty": True,
        },
        "sampling": {
            "method": "boundary_voxel_centres_xyz_strata",
            "unit": "candidate_blocks",
            "candidate_points": len(ca),
            "reference_points": len(rb),
            "candidate_population": total_a,
            "reference_population": total_b,
        },
    }
