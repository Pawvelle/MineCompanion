"""Build a native onedir desktop client. Run as python -m scripts.freeze."""

import hashlib
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

from companion.bridge_resources import EXTERNAL, tree_digest
from companion.version import TAG, VERSION

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build/distribution"
DIST = ROOT / "dist"
MAC = sys.platform == "darwin"
APP = DIST / ("MineCompanion.app" if MAC else "MineCompanion")
RESOURCES = APP / ("Contents/Resources" if MAC else "_internal")
FRAMEWORKS = APP / "Contents/Frameworks" if MAC else RESOURCES


def run(*args: str | Path, cwd: Path = ROOT, **kwargs) -> None:
    subprocess.run(args, cwd=cwd, check=True, timeout=1200, **kwargs)


def stage_bridge(target: Path) -> None:
    source = ROOT / "bridge"
    target.mkdir(parents=True)
    for name in ("package.json", "package-lock.json", "index.js", "perception.js"):
        shutil.copyfile(source / name, target / name)
    (target / "actions").mkdir()
    for path in (source / "actions").glob("*.js"):
        shutil.copyfile(path, target / "actions" / path.name)
    npm = shutil.which("npm" if MAC else "npm.cmd")
    if not npm:
        raise RuntimeError("npm is required at build time")
    run(
        npm,
        "ci",
        "--omit=dev",
        "--ignore-scripts",
        "--no-bin-links",
        "--no-audit",
        "--no-fund",
        cwd=target,
    )


def externalize_bridge(bridge: Path) -> None:
    """Keep only private forwarding modules at the original Node resolution sites."""
    if not bridge.resolve().is_relative_to(DIST.resolve()):
        raise ValueError("Only transform the staged Bridge")
    hashes = {}
    lock = json.loads((bridge / "package-lock.json").read_bytes())["packages"]
    excluded = {
        k for k in lock if k.rsplit("/", 1)[-1] in {"vec3", "minecraft-data"}
    }
    if excluded != EXTERNAL.keys():
        raise ValueError("Review changed game dependencies")
    for relative, spec in EXTERNAL.items():
        package = bridge / relative
        if (
            not package.resolve().is_relative_to(bridge.resolve())
            or spec != package.name + "-" + lock[relative]["version"]
            or not (package / "index.js").is_file()
        ):
            raise ValueError("Unexpected package layout")
        hashes[spec] = tree_digest(package)
        shutil.rmtree(package)
        package.mkdir()
        stub = (
            "const path = require('node:path')\n"
            f"module.exports = require(path.join(process.env.MC_BRIDGE_MODULES, '{spec}',"
            " 'index.js'))\n"
        )
        (package / "index.js").write_text(stub, "utf-8")
    (bridge / "upstream.json").write_text(json.dumps(hashes, sort_keys=True), "utf-8")


def build_mod() -> Path:
    project = ROOT / "client-mod"
    run(
        project / ("gradlew" if MAC else "gradlew.bat"),
        "--no-daemon",
        "build",
        cwd=project,
        env=dict(
            os.environ,
            MINECOMPANION_PYTHON=sys.executable,
            MINECOMPANION_HOME=str(WORK / "gradle-home"),
            PYTHONUTF8="1",
        ),
    )
    properties = dict(
        line.split("=", 1)
        for line in (project / "gradle.properties").read_text("utf-8").splitlines()
        if "=" in line
    )
    return project / "build/libs" / f"minecompanion-client-{properties['mod_version']}.jar"


def freeze() -> None:
    if (sys.platform, platform.machine().lower()) not in {
        ("darwin", "arm64"),
        ("win32", "amd64"),
        ("win32", "arm64"),
    }:
        raise RuntimeError("Build on a supported native host")
    WORK.mkdir(parents=True, exist_ok=True)
    if MAC:
        options = [
            "--target-arch",
            "arm64",
            "--osx-bundle-identifier",
            "com.minecompanion.desktop",
            "--icon",
            ROOT / "brand/Companion.icns",
            "--hidden-import",
            "keyring.backends.macOS",
        ]
        if identity := os.getenv("MAC_SIGN_IDENTITY"):
            options.extend(["--codesign-identity", identity])
    else:
        from desktop.brand import render_icon

        icon = WORK / "MineCompanion.ico"
        if not render_icon(256).save(str(icon), "ICO"):
            raise RuntimeError("ICO generation failed")
        options = ["--icon", icon, "--hidden-import", "keyring.backends.Windows"]
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "-y",
        "--windowed",
        "--onedir",
        "--noupx",
        "--name",
        "MineCompanion",
        "--paths",
        ROOT,
        "--specpath",
        WORK,
        "--workpath",
        WORK,
        "--distpath",
        DIST,
        "--copy-metadata",
        "keyring",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "readline",
        "--exclude-module",
        "curses",
        "--exclude-module",
        "_curses",
        *options,
        ROOT / "scripts/desktop_entry.py",
    )
    if MAC:
        info = APP / "Contents/Info.plist"
        data = plistlib.loads(info.read_bytes())
        data.update(
            CFBundleVersion=VERSION,
            MineCompanionRelease=TAG,
            CFBundleShortVersionString=VERSION,
            CFBundleDisplayName="MineCompanion",
            LSMinimumSystemVersion="15.0",
            NSHighResolutionCapable=True,
        )
        info.write_bytes(plistlib.dumps(data))


def audit(app: Path) -> None:
    for path in app.rglob("*"):
        if path.is_symlink() and not path.resolve(strict=True).is_relative_to(app.resolve()):
            raise ValueError(f"External symlink: {path}")
        name = path.name.lower()
        if (
            name
            in {
                ".env",
                "internal.key",
                "microsoft",
                "launcher.lock",
                "companion-skin.json",
                "memory.json.d",
                "launcher_accounts.json",
                "accounts.json",
                "usercache.json",
                ".local",
                ".git",
                "memory.json",
                "launcher-config.json",
                "active-client.json",
                "skin-session.json",
                "saves",
                "worlds",
            }
            or name.endswith((".part", ".log", ".local.yaml", ".pfx", ".p12", "-sources.jar"))
            or name.startswith((".env.", "world-", "client-v1-", ".minecompanion-"))
            or name.endswith((".key", ".local.yml", ".jks", ".age"))
            or ".gguf" in name
        ):
            raise ValueError(f"Private or unexpected resource: {path}")
        if path.is_file():
            if path.stat().st_size >= 512 * 1024**2:
                raise ValueError(f"Oversized payload: {path}")
            with path.open("rb") as stream:
                if stream.read(4) == b"GGUF":
                    raise ValueError(f"Model payload: {path}")


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_installed(info: dict) -> None:
    expected = json.loads((RESOURCES / "build-info.json").read_bytes())
    if info.get("tag") != TAG or info.get("build") != expected or expected["tag"] != TAG:
        raise RuntimeError("Installed application does not match the staged build")


def assemble(cache: Path, jar: Path | None = None) -> None:
    from scripts.notices import generate
    from scripts.stage_runtime import stage_runtime

    jar = jar or build_mod()
    from desktop.prism import mod_version

    mod_version(jar)
    freeze()
    stage_runtime(RESOURCES, cache)
    if MAC:
        (RESOURCES / "runtime").rename(FRAMEWORKS / "runtime")
        run(
            "clang",
            "-arch",
            "arm64",
            "-mmacosx-version-min=15.0",
            "-Os",
            "-Wall",
            "-Werror",
            ROOT / "scripts/process_guard.c",
            "-o",
            FRAMEWORKS / "runtime/process-guard",
        )
    shutil.copyfile(jar, RESOURCES / "client-mod/build/libs" / jar.name)
    stage_bridge(RESOURCES / "bridge")
    copy_resources()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)
    if os.getenv("GITHUB_ACTIONS") and (dirty or commit != os.environ["GITHUB_SHA"]):
        raise ValueError("Unexpected source revision or modified files on CI")
    provenance = dict(tag=TAG, commit=commit, clean=not bool(dirty))
    (RESOURCES / "build-info.json").write_text(json.dumps(provenance), "utf-8")
    print("Build identity", provenance, flush=True)
    if not MAC:
        from scripts.windows_runtime import prepare

        prepare(APP)
    generate(RESOURCES)
    externalize_bridge(RESOURCES / "bridge")
    audit(APP)
    print(json.dumps({"app": str(APP), "version": VERSION}))


def copy_resources() -> None:
    for relative in (
        "pyproject.toml",
        "LICENSE",
        "configs/default.yaml",
        "models/manifest.json",
        "brand/skins/companion_classic.png",
        "brand/skins/companion_slim.png",
        "desktop/down.svg",
        "desktop/up.svg",
        "desktop/check.svg",
        "desktop/assets/companion.svg",
        "desktop/assets/companion-small.svg",
        "desktop/assets/app-tile.svg",
    ):
        target = RESOURCES / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)


if __name__ == "__main__":
    assemble(WORK / "downloads")
