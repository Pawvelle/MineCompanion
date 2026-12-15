"""Reference-based planning and review. No file, model, game or approval capabilities."""

from collections import Counter
from dataclasses import asdict

from .atelier import Elevation, Layout, selection
from .blueprint import PALETTE, Blueprint
from .briefing import evidence
from .gothic import Cathedral
from .inspection import components
from .landmarks import Reference
from .reference_audit import assess


class EmptyDetail(ValueError):
    """A subtractive DSL component may have no visible cells until edited."""


def detail(bp: Blueprint, meta: dict, key: str) -> Blueprint:
    """Rebase the selected masonry or the assembled neighbourhood of one DSL instance."""
    if "parts" in meta:
        points = selection(bp, meta, key)
    else:
        node = meta.get("assembly", {}).get("components", {}).get(key)
        if not node:
            raise ValueError("此方案没有该构件")
        lo, hi = node["first"]
        points = {
            p
            for p in bp.blocks
            if all(a - 1 <= v <= b + 1 for a, v, b in zip(lo, p, hi, strict=True))
        }
    if not points:
        raise EmptyDetail("构件所在区域没有可见方块")
    ox, oy, oz = map(min, zip(*points, strict=True))
    return Blueprint(
        key, "局部检查", {(x - ox, y - oy, z - oz): bp.blocks[x, y, z] for x, y, z in points}
    )


def ground_access(bp: Blueprint) -> dict:
    """Two-block head clearance on a single level, assuming undrawn cells are empty."""
    w, h, _ = bp.size
    s = h / 96
    floor = {
        (x, z)
        for (x, y, z), b in bp.blocks.items()
        if y == 0 and b != "air" and all(bp.blocks.get((x, i, z), "air") == "air" for i in (1, 2))
    }
    start = (w // 2, round(s * 67))
    stack = [start] if start in floor else []
    reached = set(stack)
    while stack:
        x, z = stack.pop()
        for p in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if p in floor and p not in reached:
                reached.add(p)
                stack.append(p)
    doors = []
    for axis in (-13.5, 0, 13.5):
        x = round((w - 1) / 2 + axis * s)
        # A connected apron can mask a blocked door. Require a separate passage
        # through each jamb band before entering the shared circulation graph.
        span = round(3.6 * s)
        strip = {(u, 0) for u in range(x - span, x + span + 1) if (u, 0) in reached}
        pending = list(strip)
        depth = round(6 * s)
        while pending:
            u, z = pending.pop()
            for q in ((u + 1, z), (u - 1, z), (u, z - 1), (u, z + 1)):
                if abs(q[0] - x) <= span and q[1] <= depth and q in reached and q not in strip:
                    strip.add(q)
                    pending.append(q)
        doors.append(any(z == depth for u, z in strip))
    return dict(
        candidates=len(floor),
        reachable=len(reached),
        west=doors,
        crossing=start in reached,
        choir=(w // 2, round(s * 84)) in reached,
        rear=(w // 2, round(s * 120)) in reached,
    )


def evaluate(bp: Blueprint) -> dict:
    """Check actual volumes, not a single front plane. Run the frozen protocol separately."""
    reference = assess(bp)
    access = ground_access(bp)
    cells = {p for p, b in bp.blocks.items() if b != "air"}
    w, h, d = bp.size
    symmetry = sum((w - 1 - x, y, z) in cells for x, y, z in cells) / max(len(cells), 1)
    checks = {
        "尺寸比例": all(
            abs(n - m * h / 96) <= max(1.5, 0.03 * m * h / 96) for n, m in ((w, 48), (d, 127))
        ),
        "每层非空": len({y for x, y, z in cells}) == h,
        "镜像对称": symmetry >= 0.985,
        "面连通": components(cells)[0] == 1,
        "三门通向交叉厅": all(access["west"]) and access["crossing"],
        "唱诗席与后回廊通行": access["choir"] and access["rear"],
        "独立参考": reference["passed"],
    }
    failed = [k for k, v in checks.items() if not v]
    passed = sum(reference["checks"].values())
    text = f"参照探针 {passed}/{len(reference['checks'])} · "
    if failed:
        text += "需复核 " + "、".join(failed)
    else:
        text += "三门可达，仍需对照实景。"
    return dict(
        passed=not failed,
        checks=checks,
        summary=text,
        reference_audit=reference,
        metrics=dict(symmetry=symmetry, size=bp.size, access=access),
    )


def study(ref: Reference, height: int) -> tuple[Blueprint, dict]:
    survey = Elevation.paris(ref)
    layout = Layout.solve(ref, height, survey)
    bp, meta = Cathedral(layout).construct(ref.name)
    meta.update(
        reference=asdict(ref),
        scale=layout.scale,
        route="metric",
        period="巴黎圣母院 · 19 世纪改建后至 2019 年火灾前",
        evidence=evidence(ref),
        review=evaluate(bp),
    )
    return bp, meta


def recolour(bp: Blueprint, meta: dict, key: str, source: str, target: str) -> Blueprint:
    """Restrict a revision to the stored ownership mask. Caller invalidates the old plan."""
    if source == target or target not in PALETTE or "parts" not in meta:
        raise ValueError("请选择有效构件和不同的可用材料")
    points = selection(bp, meta, key)
    update = {p: target for p in points if bp.blocks[p] == source}
    if not update:
        raise ValueError("此构件不含该材料")
    new = Blueprint(bp.name, bp.method, {**bp.blocks, **update}, bp.size)
    part = meta["parts"][key]
    meta["parts"] = {
        **meta["parts"],
        key: {**part, "materials": dict(Counter(new.blocks[p] for p in points))},
    }
    meta["review"] = evaluate(new)
    return new
