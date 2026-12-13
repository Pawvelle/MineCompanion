"""Reproduce the offline Notre-Dame experiment archive.

Run python -m scripts.benchmark_notre_dame --output DIR [--preview | --metrics-only].
The inputs are archived Codex experiments and deterministic rebuilds. Neither the
application agent, a model endpoint nor a Minecraft client is invoked here.
"""

import argparse
import hashlib
import json
import math
import os
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from PySide6.QtCore import QRect, Qt, qVersion
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion.architect import formats, landmarks, quality, reference_audit
from companion.architect.atelier import Elevation, Layout
from companion.architect.blueprint import Blueprint
from companion.architect.gothic import Cathedral
from companion.architect.landmarks import Reference
from companion.architect.precision import ground_access
from desktop.architect_view import Camera, Scene

EVIDENCE = Path(__file__).resolve().parents[1] / "docs/architect/high-fidelity"
PRIMARY = {
    "old64": "旧版 64 格",
    "old144": "旧版 144 格",
    "workbench": "A   Workbench",
    "final": "B   MineCompanion",
}


def _legacy(ref: Reference, height: int) -> Blueprint:
    return Blueprint(ref.name, "landmarks.reconstruct", landmarks.reconstruct(ref, height))


def _archived(path: Path) -> tuple[Blueprint, dict]:
    data = path.read_bytes()
    bp = (
        formats.decode(data, path.stem)
        if path.suffix == ".nbt"
        else Blueprint.unpack(json.loads(data))
    )
    return bp, dict(file=path.name, sha256=hashlib.sha256(data).hexdigest())


def _verify(bp: Blueprint, path: Path) -> dict:
    if not path.exists():
        return {}
    archived, source = _archived(path)
    if archived.version != bp.version:
        raise ValueError(f"{path.name} 与现场重建版本不一致，停止生成对照档案")
    return dict(**source, verified_version=archived.version)


def _cases(ref: Reference, folder: Path) -> dict[str, tuple[Blueprint, dict]]:
    cases = {
        f"old{h}": (_legacy(ref, h), dict(function="landmarks.reconstruct", height=h))
        for h in (64, 144)
    }
    for name in ("workbench-1", "workbench-2", "workbench"):
        cases[name] = _archived(folder / f"{name}.nbt")
    for i in (1, 2, 3, 4):
        path = folder / f"iteration-{i}.json"
        if i == 1 or path.exists():
            cases[path.stem] = _archived(path)
    layout = Layout.solve(ref, 144, Elevation.paris(ref))
    for name, ornate in (("plain", False), ("final", True)):
        bp = Cathedral(layout, ornate=ornate).construct(ref.name)[0]
        origin = dict(function="Cathedral.construct", ornate=ornate, height=144)
        if ornate:
            origin.update(_verify(bp, folder / "final.json"))
        cases[name] = (bp, origin)
    return cases


def _measure(ref: Reference, bp: Blueprint) -> dict:
    return dict(
        version=bp.version,
        size=bp.size,
        blocks=sum(n for b, n in bp.materials.items() if b not in ("air", "structure_void")),
        materials=bp.materials,
        legacy=quality.review(ref, bp.blocks),
        audit=reference_audit.assess(bp),
    )


def _ablations(ref: Reference, base: Blueprint) -> dict:
    """One intervention per case, using the original legacy output each time."""
    stripped = replace(ref, facts=(), sources=(), estimates=(), photo="", description="")
    lowered = replace(ref, levels=(*ref.levels[:-1], ref.levels[-1] - 5))
    keep = {"lapis_block", "glass", "air", "structure_void"}
    variants = {
        "no_text_or_urls": (stripped, _legacy(stripped, base.size[1])),
        "tower_minus_5m": (lowered, _legacy(lowered, base.size[1])),
        "stone_except_glass_and_lapis": (
            ref,
            base.transform(replace={k: "stone" for k in base.materials if k not in keep}),
        ),
        "west_lapis_to_glass": (
            ref,
            Blueprint(
                base.name,
                base.method,
                {
                    p: "glass" if p[2] == 0 and b == "lapis_block" else b
                    for p, b in base.blocks.items()
                },
                base.size,
            ),
        ),
    }
    return {
        key: dict(
            base=f"old{base.size[1]}",
            changed_cells=len(base.diff(bp)),
            levels_m=r.levels,
            **_measure(r, bp),
        )
        for key, (r, bp) in variants.items()
    }


@dataclass(frozen=True)
class View:
    title: str
    pixels: tuple[int, int]
    yaw: float
    pitch: float = 0.0
    zoom: float = 1.10
    pan: tuple[float, float] = (0, 0)
    # In the common 144-block reference frame: target x/y/z and horizontal field of view.
    focus: tuple[int, int, int, int] | None = None
    section_m: float | None = None

    def camera(self, height: int = 144) -> Camera:
        zoom, pan = self.zoom, self.pan
        if self.focus:
            x, y, z, span = self.focus
            s, c = math.sin(self.yaw), math.cos(self.yaw)
            t, r = math.sin(self.pitch), math.cos(self.pitch)
            aspect = self.pixels[0] / self.pixels[1]
            # Invert Scene's orthographic fit. Leave all shadow casters in the scene.
            zoom = max(
                abs(c) * 72 + abs(s) * 190 + 0.01,
                (abs(s * t) * 72 + abs(c * t) * 190 + 144 * r + 0.01) * aspect,
            ) / (span * 0.84)
            pan = (
                -(c * (x - 36) + s * (z - 95)) / span,
                -(s * t * (x - 36) - r * (y - 72) - c * t * (z - 95)) * aspect / span,
            )
        camera = Camera(yaw=self.yaw, pitch=self.pitch, zoom=zoom, pan=pan, relief=True)
        if self.section_m is None:
            return camera
        return replace(camera, layer=round(self.section_m * height / 96), floor=True)


VIEWS = {
    "west": View("西立面", (1080, 1920), 0),
    "side": View("南立面", (1920, 1470), math.pi / 2),
    "east": View("东立面", (1080, 1920), math.pi),
    "aerial": View("鸟瞰", (1920, 1470), 1.25, 0.99, 1.27, (0.012, -0.13)),
    "oblique": View("西南斜视", (1800, 1710), 0.74, 0.32, 1.21, (0.031, -0.073)),
    "portals": View("西门与王像带", (1800, 1080), 0, focus=(36, 19, 0, 78)),
    "rose": View("西玫瑰窗", (1260, 1080), 0, focus=(36, 42, 0, 29)),
    "flyers": View("中殿飞扶壁", (1800, 1200), 2.12, 0.38, focus=(58, 37, 56, 76)),
    "apse": View("后殿", (1650, 1350), 2.48, 0.5, focus=(36, 26, 157, 111)),
    "nave": View("中殿纵剖", (1800, 1200), 1.24, 0.15, 1.08),
    "plan": View("近地剖面", (2100, 840), math.pi / 2, math.pi / 2, section_m=3),
}
PANELS = {"west": 4, "oblique": 2, "rose": 2, "nave": 2, "plan": 2}


def _section(bp: Blueprint) -> Blueprint:
    """Clip at the longitudinal axis, from the back of the towers through the crossing."""
    w, h, d = bp.size
    x1, y1, z0, z1 = w // 2, round(h * 0.47), round(d * 0.14), round(d * 0.59)
    cells = {
        (x, y, z - z0): material
        for (x, y, z), material in bp.blocks.items()
        if x < x1 and y < y1 and z0 <= z < z1
    }
    return Blueprint(bp.name, "纵剖视图", cells, (x1, y1, z1 - z0))


def _save(image: QImage, path: Path) -> None:
    if image.isNull() or not image.save(str(path), "JPEG", 94):
        raise OSError(f"无法保存渲染图 {path}")


def _render(bp: Blueprint, name: str, output: Path, scale: int) -> dict[str, str]:
    views = {}
    scene = Scene(bp)
    for key, view in VIEWS.items():
        if name not in PRIMARY and key not in ("oblique", "west", "rose", "plan"):
            continue
        source = Scene(_section(bp)) if key == "nave" else scene
        camera = view.camera(bp.size[1])
        image = source.render(*(n // scale for n in view.pixels), camera)
        views[key] = f"{name}-{key}.jpg"
        _save(image, output / views[key])
    return views


def _panel(key: str, rows: dict, output: Path, scale: int) -> str:
    columns = PANELS[key]
    view = VIEWS[key]
    width = 780 if columns == 4 else 1260
    height = round(width * view.pixels[1] / view.pixels[0])
    margin, gap, header, strip = 54, 30, 148, 94
    total = margin * 2 + columns * (width + gap) - gap
    bottom = header + len(PRIMARY) // columns * (height + strip + gap) - gap + margin
    sheet = QImage(total // scale, bottom // scale, QImage.Format.Format_RGB32)
    sheet.fill(QColor("#102732"))
    p = QPainter(sheet)
    p.scale(1 / scale, 1 / scale)

    def label(rect: QRect, text: str, size: int, color: str, right: bool = False) -> None:
        font = QFont()
        font.setFamilies(["PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "sans-serif"])
        font.setPixelSize(size)
        font.setBold(not right)
        p.setFont(font)
        p.setPen(QColor(color))
        align = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
        p.drawText(rect, align | Qt.AlignmentFlag.AlignVCenter, text)

    try:
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        title = QRect(margin, 0, total - 2 * margin, header)
        label(title, f"巴黎圣母院    /    {view.title}", 57, "#fffaf0")
        label(
            title,
            "离线蓝图   ·   同视角等画幅   ·   A / B 均由 Codex 直接设计",
            32,
            "#c7dfe2",
            True,
        )
        for i, (name, text) in enumerate(PRIMARY.items()):
            x = margin + i % columns * (width + gap)
            y = header + i // columns * (height + strip + gap)
            row = rows[name]
            image = QImage(str(output / row["views"][key]))
            if image.isNull():
                raise OSError(f"无法读取对照图 {name} / {key}")
            p.drawImage(QRect(x, y, width, height), image)
            p.fillRect(x, y + height, width, strip, QColor("#fdfbf5"))
            caption = QRect(x + 30, y + height, width - 60, strip)
            label(caption, text, 37, "#162e3b")
            details = f"{row['size'][1]} 格高  ·  {row['blocks']:,} 块"
            label(caption, details, 29, "#355763", True)
    finally:
        p.end()
    filename = f"compare-{key}.jpg"
    _save(sheet, output / filename)
    return filename


def benchmark(output: Path, *, preview: bool = False, metrics_only: bool = False) -> dict:
    ref = landmarks.identify("巴黎圣母院")
    cases = _cases(ref, EVIDENCE / "blueprints")
    output.mkdir(parents=True, exist_ok=True)
    rows = {k: dict(input=src, **_measure(ref, bp)) for k, (bp, src) in cases.items()}
    for key, (bp, _) in cases.items():
        if key.startswith("iteration-") or key in ("plain", "final"):
            rows[key]["ground_access"] = ground_access(bp)
    for lineage in (
        ["workbench-1", "workbench-2", "workbench"],
        [k for k in cases if k.startswith("iteration-")] + ["final"],
        ["final", "plain"],
    ):
        for before, after in zip(lineage, lineage[1:]):
            changed = len(cases[before][0].diff(cases[after][0]))
            rows[after].update(previous=before, changed_cells=changed)
    report = dict(
        scope="离线蓝图。A 与 B 均为 Codex 直接实验。无游戏回读、模型调用或自动审美验收。",
        ground_access_scope=(
            "仅诊断 B 的地面站位。假定未画处为空，按交叉厅起点和两格净空搜索，"
            "不计入独立几何评测或 A/B 对比得分。"
        ),
        audit_sha256=hashlib.sha256(Path(reference_audit.__file__).read_bytes()).hexdigest(),
        reference_sha256=hashlib.sha256((EVIDENCE / "REFERENCE.md").read_bytes()).hexdigest(),
        cases=rows,
        ablations=_ablations(ref, cases["old144"][0]),
    )
    if not metrics_only:
        scale = 3 if preview else 1
        report["render"] = dict(
            qt=qVersion(),
            divisor=scale,
            sections="plan 取 y=round(3 × 高度 / 96) 单层，西朝左。nave 沿中轴纵剖。",
            cameras={
                key: dict(
                    title=view.title,
                    pixels=[n // scale for n in view.pixels],
                    camera=asdict(view.camera()),
                    layer_64=view.camera(64).layer,
                )
                for key, view in VIEWS.items()
            },
        )
        for name, (bp, _) in cases.items():
            rows[name]["views"] = _render(bp, name, output, scale)
        report["comparisons"] = {key: _panel(key, rows, output, scale) for key in PANELS}
    (output / "benchmark.json").write_text(
        json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="离线重建、评测并渲染巴黎圣母院的实验蓝图")
    parser.add_argument("--output", type=Path, required=True, help="本次档案输出目录")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="缩小至 1/3 线性分辨率")
    mode.add_argument("--metrics-only", action="store_true", help="仅生成测量 JSON")
    args = parser.parse_args()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = None if args.metrics_only else QGuiApplication([])
    report = benchmark(args.output, preview=args.preview, metrics_only=args.metrics_only)
    for name, row in report["cases"].items():
        checks = row["audit"]["checks"]
        print(name, f"{sum(checks.values())}/{len(checks)}", row["audit"]["summary"])
    if app:
        app.quit()


if __name__ == "__main__":
    main()
