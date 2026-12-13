"""Generate or refresh a local macOS development bundle without shipping any runtime."""

import argparse
import json
import os
import plistlib
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def icon(resources: Path) -> None:
    from desktop.brand import render_icon

    with TemporaryDirectory(suffix=".iconset") as directory:
        for base in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                size = base * scale
                image = render_icon(size)
                suffix = "@2x" if scale == 2 else ""
                path = Path(directory) / f"icon_{base}x{base}{suffix}.png"
                if not image.save(str(path)):
                    raise OSError(path)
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


def replace_bundle(new: Path, app: Path, identifier: str) -> None:
    old = new.with_name("previous.app")
    if app.is_symlink():
        raise ValueError("应用目标不能是符号链接")
    if app.exists():
        current = plistlib.loads((app / "Contents/Info.plist").read_bytes())
        if current.get("CFBundleIdentifier") != identifier:
            raise ValueError("目标不是 Quick Launch 应用")
        os.rename(app, old)
    try:
        os.rename(new, app)
    except OSError:
        if old.exists():
            os.rename(old, app)
        raise


def dock_identity(app: Path, python: Path) -> None:
    """Give the existing Qt child its own Dock name without copying the interpreter.

    Keep the interpreter link outside the signed app. If pinned in the Dock, reopening
    this identity must go through the real supervisor, never a bare Python prompt.
    """
    cache = app.parent / ".local" / "qt.noindex"
    if cache.resolve() != cache:
        raise ValueError("无法在链接目录中创建 Dock 标识")
    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as staging:
        new = Path(staging) / app.name
        contents = new / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        (contents / "Resources").mkdir()
        (contents / "MacOS/MineCompanion").symlink_to(python.absolute())
        icon_path = Path("Contents/Resources/Companion.icns")
        (new / icon_path).symlink_to(app / icon_path)
        opener = contents / "MacOS/Open"
        opener.write_text(f"#!/bin/sh\nexec /usr/bin/open {shlex.quote(str(app))}\n")
        opener.chmod(0o755)
        identifier = "com.minecompanion.quicklaunch.desktop"
        info = dict(
            CFBundleIdentifier=identifier,
            CFBundleName="MineCompanion",
            CFBundleDisplayName="MineCompanion",
            CFBundlePackageType="APPL",
            CFBundleExecutable="Open",
            CFBundleIconFile="Companion.icns",
        )
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        replace_bundle(new, cache / app.name, identifier)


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
    # Also support invoking the script by path from outside the project.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from desktop.brand import APP_VERSION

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
            CFBundleShortVersionString=APP_VERSION,
            CFBundleVersion="306",
            LSUIElement=True,
            MINECOMPANION_ROOT=str(ROOT),
            MINECOMPANION_PYTHON=str(args.python.absolute()),
            MINECOMPANION_NODE=str(args.node.absolute()),
        )
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        run("swiftc", "-O", ROOT / "scripts/QuickLaunch.swift", "-o", binary)
        run("codesign", "--force", "--sign", "-", new)
        run("codesign", "--verify", "--strict", new)
        replace_bundle(new, app, info["CFBundleIdentifier"])
    try:
        dock_identity(app, args.python)
    except (OSError, ValueError, plistlib.InvalidFileException) as exc:
        print(f"Dock 名称可能显示为 Python，主应用仍可使用。{exc}", file=sys.stderr)
    print(app)


if __name__ == "__main__":
    main()
