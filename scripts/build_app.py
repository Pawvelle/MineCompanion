"""Generate or refresh a local macOS development bundle without shipping any runtime."""

import argparse
import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QPainter

ROOT = Path(__file__).resolve().parents[1]


def icon(resources: Path) -> None:
    # Small pixel companion, drawn directly at each macOS icon size.
    with TemporaryDirectory(suffix=".iconset") as directory:
        for base in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                size = base * scale
                image = QImage(size, size, QImage.Format.Format_ARGB32)
                image.fill(0)
                pen = QPainter(image)
                pen.scale(size / 16, size / 16)
                pen.setRenderHint(QPainter.RenderHint.Antialiasing)
                pen.setBrush(QColor("#142631"))
                pen.setPen(QColor("#2b414a"))
                pen.drawRoundedRect(QRect(1, 1, 14, 14), 3, 3)
                pen.setRenderHint(QPainter.RenderHint.Antialiasing, False)
                mint = QColor("#88eac2")
                pen.fillRect(3, 5, 10, 6, mint)
                pen.fillRect(7, 3, 2, 2, mint)
                for x in (5, 10):
                    pen.fillRect(x, 7, 1, 2, QColor("#142631"))
                    pen.fillRect(x, 11, 1, 1, mint)
                pen.end()
                suffix = "@2x" if scale == 2 else ""
                image.save(f"{directory}/icon_{base}x{base}{suffix}.png")
        run("iconutil", "-c", "icns", directory, "-o", resources / "Companion.icns")


def run(*args: str | Path) -> None:
    subprocess.run(args, check=True, timeout=120)


def reuse_from(source: Path) -> None:
    """Link missing private assets only, never change the source tree."""
    source = source.resolve()
    model = json.loads((ROOT / "models/manifest.json").read_text())["filename"]
    tag = json.loads((ROOT / "runtime/manifest.json").read_text())["tag"]
    modules = Path("bridge/node_modules")
    if (source / "bridge/package-lock.json").read_bytes() != (
        ROOT / "bridge/package-lock.json"
    ).read_bytes():
        raise ValueError("Bridge 依赖版本不一致，无法复用")
    if Path(model).name != model or not model.endswith(".gguf") or not tag[1:].isdigit():
        raise ValueError("无效的资源清单")
    for relative in (modules, Path("models") / model):
        target = ROOT / relative
        original = source / relative
        if original.exists() and not target.exists() and not target.is_symlink():
            target.symlink_to(original, target_is_directory=original.is_dir())
    server = ROOT / "runtime/llama-server"
    if not server.exists() and not server.is_symlink():
        match = next((source / "runtime" / tag).glob("*/llama-server"), None)
        if match and match.is_file():
            server.symlink_to(match)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable, type=Path)
    parser.add_argument("--node", default=shutil.which("node"), type=Path)
    parser.add_argument("--reuse-from", type=Path, help="复用已有可信工作树的模型和依赖")
    args = parser.parse_args()
    if args.reuse_from:
        reuse_from(args.reuse_from)
    if not args.node or not args.python.is_file():
        parser.error("请指定 --python 和 --node")
    version = subprocess.check_output([args.node, "-v"], timeout=5)
    if not version.startswith(b"v22."):
        parser.error("请指定 --node 指向 Node.js 22")
    app = ROOT / "MineCompanion.app"
    with TemporaryDirectory(dir=ROOT) as staging:
        new = Path(staging) / app.name
        contents = new / "Contents"
        binary = contents / "MacOS/MineCompanion"
        binary.parent.mkdir(parents=True)
        resources = contents / "Resources"
        resources.mkdir()
        icon(resources)
        info = dict(
            CFBundleExecutable=binary.name,
            CFBundleIconFile="Companion.icns",
            CFBundleIdentifier="com.minecompanion.quicklaunch",
            CFBundleName="MineCompanion",
            CFBundlePackageType="APPL",
            CFBundleShortVersionString="3.0.1",
            CFBundleVersion="301",
            LSUIElement=True,
            MINECOMPANION_ROOT=str(ROOT),
            MINECOMPANION_PYTHON=str(args.python.absolute()),
            MINECOMPANION_NODE=str(args.node.absolute()),
        )
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        run("swiftc", "-O", ROOT / "scripts/QuickLaunch.swift", "-o", binary)
        run("codesign", "--force", "--sign", "-", new)
        run("codesign", "--verify", "--strict", new)
        old = Path(staging) / "previous.app"
        if app.exists():
            current = plistlib.loads((app / "Contents/Info.plist").read_bytes())
            if current.get("CFBundleIdentifier") != info["CFBundleIdentifier"] or app.is_symlink():
                raise ValueError("目标不是 Quick Launch 应用")
            os.rename(app, old)
        try:
            os.rename(new, app)
        except OSError:
            if old.exists():
                os.rename(old, app)
            raise
    print(app)


if __name__ == "__main__":
    main()
