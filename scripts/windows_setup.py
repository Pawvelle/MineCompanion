"""Build with native Python, then exercise the installed Windows client on a clean runner."""

import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from companion.version import DISPLAY_VERSION, TAG
from scripts.freeze import WORK, audit, validate_installed
from scripts.stage_runtime import _verify_machine

SCRIPT = Path(__file__).with_name("MineCompanion.iss").resolve()
MACHINES = {"x64": ("AMD64", 0x8664, "x64os"), "arm64": ("ARM64", 0xAA64, "arm64")}
PACKAGE = re.compile(r"MineCompanion-(\d+\.\d+\.\d+)-Windows-(x64|arm64)-Setup\.exe")
SILENT = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")


def _native(arch: str) -> None:
    if arch not in MACHINES or sys.platform != "win32":
        raise RuntimeError("Build and test on matching Windows x64 or ARM64")
    name, machine, _ = MACHINES[arch]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    process = ctypes.c_ushort()
    host = ctypes.c_ushort()
    if not kernel.IsWow64Process2(ctypes.c_void_p(-1), ctypes.byref(process), ctypes.byref(host)):
        raise ctypes.WinError(ctypes.get_last_error())
    if host.value != machine or process.value or platform.machine().upper() != name:
        raise RuntimeError(f"Native {arch} Python and OS required")


def _signing(client: Path) -> list[str]:
    """Select an existing current-user certificate. Never put private keys in build arguments."""
    thumbprint = os.getenv("WINDOWS_CERT_SHA1")
    if not thumbprint:
        return []
    if not re.fullmatch("[0-9a-fA-F]{40}", thumbprint):
        raise ValueError("Invalid certificate thumbprint")
    program = os.getenv("SIGNTOOL") or shutil.which("signtool.exe")
    if not program:
        raise RuntimeError("Configure SIGNTOOL to use Windows code signing")
    signer = Path(program).resolve(strict=True)
    args = [
        "sign",
        "/sha1",
        thumbprint,
        "/fd",
        "SHA256",
        "/tr",
        "http://timestamp.digicert.com",
        "/td",
        "SHA256",
    ]
    subprocess.run([signer, *args, client], check=True, timeout=180)
    command = f"$q{str(signer).replace('$', '$$')}$q {' '.join(args)} $f"
    return ["--define=SignBuild", f"--signtool=MineCompanionStore={command}"]


def installer(app: Path, version: str, arch: str, out: Path) -> Path:
    _native(arch)
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected a numeric major.minor.patch version")
    compiler = os.getenv("ISCC") or shutil.which("iscc.exe")
    if not compiler:
        raise RuntimeError("Set ISCC to the path of Inno Setup 7.1.1 ISCC.exe")
    details = subprocess.check_output([compiler, "--version"], timeout=30)
    if not re.search(rb"\b7\.1\.1\b", details):
        raise RuntimeError(f"Expected Inno Setup 7.1.1, found {details!r}")
    app = app.resolve(strict=True)
    icon = (WORK / "MineCompanion.ico").resolve(strict=True)
    client = app / "MineCompanion.exe"
    _verify_machine(client, f"Windows-{MACHINES[arch][0]}")
    audit(app)
    name = f"MineCompanion-{version}-Windows-{arch}-Setup"
    out = out.resolve()
    if out.is_relative_to(app):
        raise ValueError("Installer output must be outside the payload")
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as stage:
        subprocess.run(
            [
                compiler,
                "--quiet",
                "--no-ide-signtools",
                f"--output-dir={stage}",
                f"--define=PackageName={name}",
                f"--define=ReleaseVersion={version}",
                f"--define=ReleaseTag={TAG}",
                f"--define=PayloadVersion={DISPLAY_VERSION}",
                f"--define=HostArchitecture={MACHINES[arch][2]}",
                f"--define=PayloadRoot={app}",
                f"--define=ProductIcon={icon}",
                *_signing(client),
                SCRIPT,
            ],
            check=True,
            timeout=1800,
        )
        exe = Path(stage) / f"{name}.exe"
        if not 0 < exe.stat().st_size < 2**31:
            raise ValueError("Empty or oversized setup executable")
        return exe.replace(out / exe.name)


def _installed() -> bool:
    import winreg

    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\com.minecompanion.desktop_is1"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key):
            return True
    except FileNotFoundError:
        return False


def _client_env(home: Path) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "SYSTEMDRIVE",
            "PROCESSOR_ARCHITECTURE",
            "COMSPEC",
        }
    }
    env.update(
        MINECOMPANION_HOME=str(home),
        MINECOMPANION_NO_KEYRING="1",
        PATH=str(Path(os.environ["SystemRoot"]) / "System32"),
        LOCALAPPDATA=str(home / "Local"),
        APPDATA=str(home / "Roaming"),
    )
    return env


def _launch(folder: Path, home: Path, version: str, arch: str, model: Path | None = None) -> None:
    client = folder / "versions" / DISPLAY_VERSION / "MineCompanion.exe"
    _verify_machine(client, f"Windows-{MACHINES[arch][0]}")
    env = _client_env(home)
    report = home / "cache/smoke.json"
    report.unlink(missing_ok=True)
    failure = home / "smoke-error.txt"
    failure.unlink(missing_ok=True)
    try:
        probe = [model.resolve(strict=True)] if model else []
        subprocess.run([client, "--smoke-test", *probe], env=env, cwd=home, check=True, timeout=260)
    except subprocess.CalledProcessError:
        if failure.exists():
            print(failure.read_text("utf-8"), flush=True)
        raise
    info = json.loads(report.read_bytes())
    validate_installed(info)
    if not (
        info.get("version") == version
        and info.get("arch", "").upper() == MACHINES[arch][0]
        and info.get("engine") is True
        and info.get("bridge") == "disconnected"
        and info.get("inference") is bool(model)
        and info.get("mod")
        and info.get("qt")
    ):
        raise RuntimeError(f"Invalid installed smoke report: {info}")
    print("Windows installed smoke", info, flush=True)


def smoke(
    installer_path: Path,
    model: Path | None = None,
    *,
    exercise_ui: bool = False,
    download: bool = False,
) -> None:
    """Run on a disposable Windows account. Never overlay a user's existing installation."""
    installer_path = installer_path.resolve(strict=True)
    match = PACKAGE.fullmatch(installer_path.name)
    if not match:
        raise ValueError("Unexpected Windows installer name")
    version, arch = match.groups()
    _native(arch)
    if _installed():
        raise RuntimeError("Use a clean Windows account for installation tests")
    initial = installer_path
    if previous := os.getenv("MC_PREVIOUS_SETUP"):
        if exercise_ui or download:
            raise ValueError("Run the installed UI check separately from MC_PREVIOUS_SETUP")
        initial = Path(previous).resolve(strict=True)
        old = PACKAGE.fullmatch(initial.name)
        if not old or old[2] != arch or initial.samefile(installer_path):
            raise ValueError("Expected a previous setup for the same architecture")
    with TemporaryDirectory(prefix="MineCompanion 安装 ") as tmp:
        root = Path(tmp)
        home, folder = root / "用户 数据", root / "安装 目标"
        home.mkdir()
        args = [
            *SILENT,
            "/SP-",
            "/NOICONS",
            "/NOCLOSEAPPLICATIONS",
            "/RESTARTEXITCODE=37",
            f"/DIR={folder}",
        ]
        sentinels = {
            home / "memory.json": b"[]",
            home / "launcher-config.json": b"{}",
            home / "models/retained.gguf": b"retention fixture only",
        }
        checked = None
        ui = root / "MC-验收-安装"
        client = folder / "versions" / DISPLAY_VERSION / "MineCompanion.exe"
        try:
            subprocess.run([initial, *args], cwd=root, check=True, timeout=600)
            if not _installed():
                raise RuntimeError("Missing current-user uninstall registration")
            if initial == installer_path:
                _launch(folder, home, version, arch)
                if exercise_ui:
                    from scripts.installed_checks import exercise

                    checked = exercise(client, ui, _client_env(ui), download)
                    if checked:
                        profile = ui / "launcher-config.json"
                        sentinels[profile] = profile.read_bytes()
            for file, data in sentinels.items():
                file.parent.mkdir(exist_ok=True)
                if not file.exists():
                    file.write_bytes(data)
            print("Testing", "repair" if initial == installer_path else "upgrade", flush=True)
            subprocess.run([installer_path, *args], cwd=root, check=True, timeout=600)
            if any(file.read_bytes() != data for file, data in sentinels.items()):
                raise RuntimeError("Installation changed user data")
            _launch(folder, home, version, arch, model)
            if checked:
                from scripts.installed_checks import reuse

                reuse(client, ui, _client_env(ui), checked)
        finally:
            if (uninstaller := folder / "unins000.exe").is_file():
                subprocess.run([uninstaller, *SILENT], cwd=root, check=True, timeout=600)
                # Inno's detached cleanup helper removes the original executable
                # after the parent exits. Wait for it, including under Arm emulation.
                deadline = time.monotonic() + 45
                while uninstaller.exists():
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Uninstaller failed to remove itself")
                    time.sleep(0.2)
        if _installed() or any(folder.rglob("MineCompanion.exe")):
            raise RuntimeError("Uninstall left the client installed")
        if any(file.read_bytes() != data for file, data in sentinels.items()):
            raise RuntimeError("Uninstall changed user data")
        if checked:
            from companion.model_store import ModelSpec
            from scripts.freeze import sha256

            if sha256(checked) != ModelSpec.read().sha256:
                raise RuntimeError("Uninstall changed verified weights")
        print("Windows uninstall and data retention passed", flush=True)
