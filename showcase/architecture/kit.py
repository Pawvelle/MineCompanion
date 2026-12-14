"""Deterministic showcase geometry. Outputs files only, with no world access."""

import json
from collections import Counter
from itertools import product
from pathlib import Path

from companion.architect import formats
from companion.architect.atelier import encode_runs
from companion.architect.blueprint import MAX_CELLS, Blueprint
from companion.architect.geometry import beam


def stair(direction, material="quartz"):
    return f"{material}_stairs[facing={direction},half=bottom,shape=straight,waterlogged=false]"


def slab(material="quartz", side="bottom"):
    return f"{material}_slab[type={side},waterlogged=false]"


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")


class Studio:
    def __init__(self):
        self.cells = {}
        self.part = "base"

    def put(self, x, y, z, b):
        p = x, y, z
        if b is None:
            self.cells.pop(p, None)
        else:
            if p not in self.cells and len(self.cells) >= MAX_CELLS:
                raise ValueError("Architecture limit")
            self.cells[p] = self.part, b

    def box(self, x, y, z, u, v, w, b):
        for p in product(range(x, u + 1), range(y, v + 1), range(z, w + 1)):
            self.put(*p, b)

    def line(self, a, b, block):
        for p in beam(a, b):
            self.put(*p, block)

    def save(self, directory, name, params, offset):
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        ox, oy, oz = offset
        cells = {(x + ox, y + oy, z + oz): v for (x, y, z), v in self.cells.items()}
        bp = Blueprint(
            name, "Codex · development session / Python", {p: v[1] for p, v in cells.items()}
        )
        keys = sorted({k for k, b in cells.values()})
        parts = {}
        for k in keys:
            pts = [p for p, v in cells.items() if v[0] == k]
            parts[k] = dict(
                name=k,
                title=k,
                bounds=[f(a) for f in (min, max) for a in zip(*pts, strict=True)],
                count=len(pts),
                materials=dict(Counter(bp.blocks[p] for p in pts)),
            )
        runs = []
        for x, z, y in sorted((x, z, y) for x, y, z in cells):
            i = keys.index(cells[x, y, z][0])
            if runs and runs[-1][:2] == [x, z] and runs[-1][4] == i and runs[-1][3] == y - 1:
                runs[-1][3] = y
            else:
                runs.append([x, z, y, y, i])
        meta = dict(
            parts=parts,
            spans=encode_runs(runs),
            parameters=params,
            offset=offset,
            source="Codex 开发会话辅助设计 · 地形实测 · 本地程序重放",
            backend="offline",
        )
        write(d / "components.json", meta)
        write(d / "blueprint.json", bp.pack())
        write(
            d / "stats.json",
            dict(
                version=bp.version,
                size=bp.size,
                count=len(cells),
                materials=bp.materials,
                parts=len(keys),
            ),
        )
        for ext in ("nbt", "schem"):
            (d / f"model.{ext}").write_bytes(formats.encode(bp, ext == "schem"))
        print(name, bp.size, len(cells), bp.version, flush=True)
