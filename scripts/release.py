"""Build and smoke-test one native installer. Never publish a release or read signing files."""

import argparse
import json
import os
import platform
import plistlib
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .freeze import (
    APP,
    DIST,
    FRAMEWORKS,
    MAC,
    RESOURCES,
    VERSION,
    WORK,
    assemble,
    audit,
    run,
    sha256,
    validate_installed,
)

LIMIT = 2 * 1024**3


def checksums(path: Path) -> None:
    size = path.stat().st_size
    if size <= 0 or size >= LIMIT:
        raise ValueError(f"Release attachment size must be in (0, 2 GiB): {path.name}: {size}")
    digest = sha256(path)
    path.with_name(path.name + ".sha256").write_text(
        f"{digest}  {path.name}\n", encoding="utf-8", newline="\n"
    )
    print(f"{path.name}  {size} bytes  SHA-256 {digest}", flush=True)


def verify_signature(app: Path) -> None:
    run("codesign", "--verify", "--deep", "--strict", "--verbose=1", app)


def sign_mac(app: Path, identity: str) -> None:
    # Python and Qt are signed during freezing. Sign extra native files inside out.
    options = ["--force", "--sign", identity]
    if identity != "-":
        options.extend(["--options", "runtime", "--timestamp"])
    jit = WORK / "node.entitlements"
    jit.write_bytes(plistlib.dumps({"com.apple.security.cs.allow-jit": True}))
    for path in (FRAMEWORKS / "runtime").rglob("*"):
        if path.is_file() and not path.is_symlink():
            flags = ["--entitlements", str(jit)] if path.name == "node" and identity != "-" else []
            run("codesign", *options, *flags, path)
    manifest = RESOURCES / "runtime-manifest.json"
    metadata = json.loads(manifest.read_bytes())
    metadata.update(sha256=sha256(FRAMEWORKS / "runtime/llama/llama-server"), hash_scope="signed")
    manifest.write_text(json.dumps(metadata, indent=2), "utf-8")
    run("codesign", *options, app)
    verify_signature(app)


def mac_installer(out: Path) -> Path:
    from .macos_audit import audit_macos

    audit_macos(APP)
    identity = os.environ.get("MAC_SIGN_IDENTITY") or "-"
    profile = os.environ.get("MAC_NOTARY_PROFILE")
    if profile and identity == "-":
        raise ValueError("Notarization requires a Developer ID")
    sign_mac(APP, identity)
    dmg = out / f"MineCompanion-{VERSION}-macOS-arm64.dmg"
    with TemporaryDirectory(dir=WORK) as temp:
        root = Path(temp)
        run("ditto", APP, root / APP.name)
        (root / "Applications").symlink_to("/Applications", target_is_directory=True)
        run(
            "hdiutil",
            "create",
            "-ov",
            "-fs",
            "HFS+",
            "-volname",
            "MineCompanion",
            "-srcfolder",
            root,
            "-format",
            "UDZO",
            dmg,
        )
    if identity != "-":
        run("codesign", "--force", "--sign", identity, "--timestamp", dmg)
    if profile:
        run("xcrun", "notarytool", "submit", dmg, "--keychain-profile", profile, "--wait")
        run("xcrun", "stapler", "staple", dmg)
        run("xcrun", "stapler", "validate", dmg)
        run("spctl", "-a", "-t", "open", "--context", "context:primary-signature", "-v", dmg)
    run("hdiutil", "verify", dmg)
    return dmg


def test_mac_install(
    dmg: Path, model: Path | None = None, *, exercise_ui: bool = False, download: bool = False
) -> None:
    with TemporaryDirectory(prefix="MineCompanion 验收 ") as temp:
        home = Path(temp).resolve()
        mount = home / "mounted"
        mount.mkdir()
        installed = home / APP.name
        run("hdiutil", "attach", dmg, "-readonly", "-mountpoint", mount, "-nobrowse", "-noautoopen")
        try:
            if (mount / "Applications").readlink() != Path("/Applications"):
                raise ValueError("Missing Applications link")
            run("ditto", mount / APP.name, installed)
        finally:
            run("hdiutil", "detach", mount)
        verify_signature(installed)
        checked = None
        ui = home / "MC-验收-安装"
        for index in range(2):
            if index:
                new = home / "移动后 App" / APP.name
                new.parent.mkdir()
                installed.rename(new)
                installed = new
            env = {
                "HOME": str(home),
                "PATH": "/nonexistent",
                "MINECOMPANION_HOME": str(home / "用户 数据"),
                "QT_QPA_PLATFORM": "offscreen",
                "MINECOMPANION_NO_KEYRING": "1",
            }
            report = home / "用户 数据/cache/smoke.json"
            report.unlink(missing_ok=True)
            executable = installed / "Contents/MacOS/MineCompanion"
            probe = [str(model.resolve(strict=True))] if index and model else []
            if probe:
                env["LLAMA_ARG_LOG_VERBOSITY"] = "4"
            try:
                subprocess.run(
                    [executable, "--smoke-test", *probe], check=True, env=env, cwd=home, timeout=330
                )
            except subprocess.CalledProcessError:
                failure = home / "用户 数据/smoke-error.txt"
                if failure.exists():
                    print(failure.read_text("utf-8"), flush=True)
                raise
            data = json.loads(report.read_bytes())
            validate_installed(data)
            if (
                data["arch"] != "arm64"
                or data["version"] != VERSION
                or not data["engine"]
                or data["inference"] != bool(probe)
            ):
                raise ValueError(f"Installed smoke test failed: {data}")
            if probe:
                log = (home / "用户 数据/logs/llama.log").read_text("utf-8", errors="replace")
                print(
                    "Metal runtime:",
                    [
                        line
                        for line in log.splitlines()
                        if "offloaded" in line or "using device" in line or "GPU name:" in line
                    ][:3],
                )
            print("Moved" if index else "Fresh", data, flush=True)
            if not index and exercise_ui:
                from .installed_checks import exercise

                checked = exercise(executable, ui, env, download)
                # Replace the entire app with a second copy. User storage stays external.
                installed.rename(home / "prior.app")
                run("ditto", APP, installed)
            if index and checked:
                from .installed_checks import reuse

                reuse(executable, ui, env, checked)
        verify_signature(installed)


def release(
    jar: Path | None = None,
    model: Path | None = None,
    *,
    exercise_ui: bool = False,
    download: bool = False,
) -> Path:
    assemble(WORK / "downloads", jar)
    audit(APP)
    out = DIST / "release"
    out.mkdir(exist_ok=True)
    if MAC:
        installer = mac_installer(out)
        test_mac_install(installer, model, exercise_ui=exercise_ui or download, download=download)
    else:
        from .windows_setup import installer as windows_installer
        from .windows_setup import smoke

        arch = {"AMD64": "x64", "ARM64": "arm64"}[platform.machine()]
        installer = windows_installer(APP, VERSION, arch, out)
        smoke(installer, model, exercise_ui=exercise_ui or download, download=download)
    inventory = out / f"{installer.stem}.cdx.json"
    shutil.copyfile(RESOURCES / "sbom.json", inventory)
    for attachment in (installer, inventory):
        checksums(attachment)
    return installer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path, help="CI only: project JAR built from this checkout")
    parser.add_argument("--model", type=Path, help="Optional external GGUF for installed test")
    parser.add_argument("--exercise-ui", action="store_true", help="Test the installed Mod manager")
    parser.add_argument("--download", action="store_true", help="Test a full 3.03 GB Qt download")
    args = parser.parse_args()
    release(args.jar, args.model, exercise_ui=args.exercise_ui, download=args.download)
