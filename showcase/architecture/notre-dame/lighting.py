"""B5-L1 lighting study. Edit material at existing cells only. No game or model calls."""

import argparse
import json
from collections import Counter
from pathlib import Path

from companion.architect.atelier import selection
from companion.architect.blueprint import Blueprint
from companion.architect.formats import decode, encode
from companion.architect.landmarks import identify
from companion.architect.precision import evaluate, study
from companion.world import Cell

BASE = "916c2594d89fa82ebfc2fa98d1cb95d29cb90139e106fe4bc703c9c752fe9f72"
WARM = "glowstone"
COOL = "sea_lantern"


def illuminate(base: Blueprint) -> dict[Cell, tuple[str, str]]:
    """Pair inlays about x=35.5, retaining the original axial stations and wall openings."""
    if base.version != BASE:
        raise ValueError("Requires the original 144-block B5 blueprint")
    lamps = {}

    def pair(x: int, y: int, z: int, group: str, material: str = WARM) -> None:
        for u in (x, 71 - x):
            point = (u, y, z)
            if point not in base.blocks or point in lamps:
                raise ValueError(f"Invalid inset at {point}")
            lamps[point] = (material, group)

    # Pier mouldings, gallery springers and recessed clerestory accents.
    stations = [*range(9, 91, 9), 111, 121, 132, 142, 152]
    for z in stations:
        for x in (10, 18, 27):
            pair(x, 4, z, "piers")
        pair(27, 16, z, "gallery")
        pair(27, 24, z, "upper_arcade")
        if z != 152:
            pair(27, 30, z, "springers", COOL)
        y = next(h for h in range(43, 53) if (32, h, z) in base.blocks)
        pair(32, y, z, "vault", COOL)

    # Pairs just inside each bay. Avoid placing a stripe along the central axis.
    for z in (7, 14, 23, 32, 41, 50, 59, 68, 77, 86, 116, 126, 137, 147, 157):
        pair(31, 0, z, "processional_path")
        pair(13, 0, z, "aisle")
        if 18 < z < 152:
            pair(5, 6, z - 1, "chapel")
            pair(26, 40, z - 1, "clerestory", COOL)

    # Crossing, curved ambulatory and choir. Follow the offsets of the radial piers.
    for x, z in ((7, 100), (16, 100), (25, 100), (30, 95), (30, 105), (35, 100)):
        pair(x, 0, z, "crossing")
    for x, z in ((26, 155), (16, 158), (29, 160), (33, 163), (21, 168), (30, 175)):
        pair(x, 4, z, "choir")
    for x, z in ((11, 163), (17, 173), (24, 180), (32, 184), (34, 170)):
        pair(x, 0, z, "ambulatory")
    pair(35, 50, 100, "crossing_key")

    # Deep jambs and bell openings. Keep rose windows, statuary and spire untouched.
    for x in (9, 21, 29):
        z = next(i for i in range(6) if (x, 5, i) in base.blocks)
        pair(x, 5, z, "portals")
    for x in (11, 19):
        for y in (72, 92):
            pair(x, y, 4, "belfry")
    for z in (*range(27, 90, 9), 121, 132, 142):
        pair(2, 14, z, "buttresses")
    for x, y, z in lamps:
        neighbors = (
            (x - 1, y, z),
            (x + 1, y, z),
            (x, y - 1, z),
            (x, y + 1, z),
            (x, y, z - 1),
            (x, y, z + 1),
        )
        if not any(p[1] >= 0 and p not in base.blocks for p in neighbors):
            raise ValueError(f"Enclosed lamp at {(x, y, z)}")
    return lamps


def make_variant() -> tuple[Blueprint, Blueprint, dict, dict]:
    base, meta = study(identify("巴黎圣母院"), 144)
    lamps = illuminate(base)
    blocks = dict(base.blocks)
    for point, (material, _) in lamps.items():
        blocks[point] = material
    bp = Blueprint("巴黎圣母院 · B5-L1", "B5 · 原位照明换材", blocks, base.size)
    if bp.blocks.keys() != base.blocks.keys() or bp.diff(base).keys() != lamps.keys():
        raise ValueError("Geometry or edit set changed")
    for key, part in meta["parts"].items():
        points = selection(base, meta, key)
        part["materials"] = dict(Counter(bp.blocks[p] for p in points))
    checks = evaluate(bp)
    if not checks["passed"] or checks["metrics"]["access"] != meta["review"]["metrics"]["access"]:
        raise ValueError("Lighting version did not pass the original checks")
    meta.update(review=checks, requested_height=144, parent_version=BASE)
    report = dict(
        parent=BASE,
        version=bp.version,
        size_xyz=bp.size,
        blocks=len(blocks),
        changed=len(lamps),
        lights=dict(Counter(m for m, _ in lamps.values())),
        groups=dict(Counter(k for _, k in lamps.values())),
        materials=bp.materials,
        access=checks["metrics"]["access"],
        reference_checks=checks["reference_audit"]["checks"],
        edits=[
            [*p, base.blocks[p], material, group] for p, (material, group) in sorted(lamps.items())
        ],
    )
    return base, bp, meta, report


def export(folder: Path) -> None:
    """Write a new directory only, leaving earlier versions intact."""
    _, bp, meta, report = make_variant()
    folder.mkdir(parents=True, exist_ok=False)
    for name, obj in (("blueprint", bp.pack()), ("components", meta), ("changes", report)):
        (folder / f"{name}.json").write_text(
            json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
        )
    if Blueprint.unpack(json.loads((folder / "blueprint.json").read_bytes())).version != bp.version:
        raise ValueError("Native replay mismatch")
    for ext in ("nbt", "schem"):
        path = folder / f"paris-144-L1.{ext}"
        path.write_bytes(encode(bp, sponge=ext == "schem"))
        restored = decode(path.read_bytes(), path.stem)
        if restored.size != bp.size or restored.blocks != bp.blocks:
            raise ValueError(f"{ext} round trip mismatch")
    print(bp.version, report["changed"], report["lights"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    export(parser.parse_args().destination)
