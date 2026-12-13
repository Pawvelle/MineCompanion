"""Offline desktop preview benchmark. Run python -m scripts.benchmark_architect --output DIR.

Each measurement uses one local reference, a new scene and two equal camera poses.
Python peak allocations are measured on a separate repeat to keep tracing out of timings.
No settings, player data, online research, model credentials or game connection are needed.
"""

import argparse
import gc
import json
import os
import platform
import sys
import time
import tracemalloc
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import QRect, Qt, qVersion
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion.architect.agent import fit
from companion.architect.blueprint import DATA_VERSION
from companion.architect.landmarks import identify
from desktop.architect_view import Camera, Scene

# Keep the approval cases and same-family holdout at their agreed target heights.
CASES = (
    ("eiffel", "埃菲尔铁塔", 96, Camera(yaw=0.42, pitch=0.16)),
    ("khufu", "胡夫金字塔", 64, Camera(yaw=0.53, pitch=0.29)),
    ("heaven", "天坛祈年殿", 48, Camera(yaw=0.36, pitch=0.32)),
    ("pisa", "比萨斜塔", 64, Camera(yaw=0.23, pitch=0.18)),
    ("khafre", "卡夫拉金字塔", 48, Camera(yaw=0.65, pitch=0.21)),
    ("elizabeth", "伊丽莎白塔", 64, Camera(yaw=0.52, pitch=0.17)),
    ("taj", "泰姬陵", 64, Camera(yaw=0.31, pitch=0.29)),
    ("colosseum", "古罗马斗兽场", 64, Camera(yaw=0.63, pitch=0.55)),
    ("notre-dame", "巴黎圣母院", 64, Camera(yaw=0.87, pitch=0.31)),
    ("sydney", "悉尼歌剧院", 64, Camera(yaw=0.95, pitch=0.36)),
)
FRAME = (1536, 1248)
TILE = (672, 546)


def _measure(name: str, height: int, camera: Camera) -> tuple[dict, QImage]:
    gc.collect()
    started = time.perf_counter_ns()
    project = fit(identify(name), height, None)
    bp = project.blueprint
    version = bp.version
    built = time.perf_counter_ns()
    scene = Scene(bp)
    first = scene.render(*FRAME, camera)
    rendered = time.perf_counter_ns()
    second = scene.render(*FRAME, camera)
    finished = time.perf_counter_ns()
    if first.isNull() or first != second:
        raise RuntimeError(f"{name} 返回空图或前后两帧不一致")
    return {
        "name": bp.name,
        "height": height,
        "version": version,
        "blocks": len(bp.blocks),
        "size": bp.size,
        "materials": bp.materials,
        "geometry": project.meta["review"],
        "camera": asdict(camera),
        "blueprint_ms": round((built - started) / 1e6, 3),
        "first_frame_ms": round((rendered - built) / 1e6, 3),
        "second_frame_ms": round((finished - rendered) / 1e6, 3),
    }, first


def _case(name: str, height: int, camera: Camera) -> tuple[dict, QImage]:
    metrics, frame = _measure(name, height, camera)
    tracemalloc.start()
    try:
        repeat, _ = _measure(name, height, camera)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    if repeat["version"] != metrics["version"]:
        raise RuntimeError(f"{name} 重建版本不一致")
    metrics["tracemalloc_peak_bytes"] = peak
    return metrics, frame


def _font(pixels: int, bold: bool = False) -> QFont:
    font = QFont()
    font.setFamilies(["PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "sans-serif"])
    font.setPixelSize(pixels)
    if bold:
        font.setWeight(QFont.Weight.DemiBold)
    return font


def _atlas(rows: list[dict], images: list[QImage]) -> QImage:
    width, height = TILE
    margin, gap, top, caption = 48, 24, 130, 108
    total = 2 * margin + 5 * width + 4 * gap
    sheet = QImage(total, top + 2 * (height + caption) + gap + margin, QImage.Format.Format_RGB32)
    sheet.fill(QColor("#132535"))
    painter = QPainter(sheet)
    left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    try:
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setFont(_font(52, True))
        painter.setPen(QColor("#f5f9fa"))
        heading = QRect(margin, 0, total - 2 * margin, top)
        painter.drawText(heading, left, "MineCompanion Architect")
        painter.setFont(_font(34))
        painter.setPen(QColor("#baddde"))
        painter.drawText(heading, right, "地标复刻   /   离线三维蓝图")
        for i, (item, image) in enumerate(zip(rows, images, strict=True)):
            x = margin + i % 5 * (width + gap)
            y = top + i // 5 * (height + caption + gap)
            painter.drawImage(x, y, image)
            y += height
            painter.fillRect(x, y, width, caption, QColor("#fcfbf7"))
            painter.setFont(_font(39, True))
            painter.setPen(QColor("#162f40"))
            strip = QRect(x + 25, y, width - 50, caption)
            painter.drawText(strip, left, item["name"])
            painter.setFont(_font(28))
            painter.setPen(QColor("#385968"))
            label = f"高 {item['height']} 格  ·  {item['blocks']:,} 方块"
            painter.drawText(strip, right, label)
    finally:
        painter.end()
    return sheet


def _save(frame: QImage, path: Path) -> None:
    if not frame.save(str(path), "PNG"):
        raise OSError(f"无法写入 {path}")


def benchmark(output: Path | None = None) -> dict:
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
    rows, tiles = [], []
    for slug, name, height, camera in CASES:
        metrics, frame = _case(name, height, camera)
        if output is not None:
            metrics["image"] = f"{slug}.png"
            _save(frame, output / metrics["image"])
            tiles.append(frame.scaled(*TILE, mode=Qt.TransformationMode.SmoothTransformation))
        rows.append(metrics)
    report = {
        "scope": "离线参数化蓝图与桌面渲染，不连接游戏、网络或模型。",
        "protocol": (
            "每例单次计时。蓝图含识别、生成、几何检查和版本计算。首帧含新建 Scene，"
            "第二帧复用同一视角与表面缓存。另行复测 Python 分配峰值，不含 Qt 原生内存。"
        ),
        "platform": platform.system(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "qt": qVersion(),
        "data_version": DATA_VERSION,
        "render_size": FRAME,
        "cases": rows,
        "passed": all(row["geometry"]["passed"] for row in rows),
    }
    if output is not None:
        _save(_atlas(rows, tiles), output / "atlas.png")
        report["atlas"] = "atlas.png"
        (output / "benchmark.json").write_text(_json(report), encoding="utf-8")
    return report


def _json(report: dict) -> str:
    return json.dumps(report, allow_nan=False, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="离线测量十座地标的蓝图生成和桌面渲染性能。")
    parser.add_argument("--output", type=Path, help="保存 JSON、单图和 5×2 图集的本地目录")
    args = parser.parse_args()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QGuiApplication([])
    report = benchmark(args.output)
    sys.stdout.write(_json(report))
    app.quit()
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
