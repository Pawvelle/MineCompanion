"""Install the locked Node dependencies and optionally fetch local inference assets."""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def install_runtime() -> None:
    runtime = ROOT / "runtime"
    manifest = json.loads((runtime / "manifest.json").read_text(encoding="utf-8"))
    key = f"{platform.system()}-{platform.machine()}"
    if key not in manifest["assets"]:
        raise SystemExit(f"请安装适用于 {key} 的官方 llama-server，并设置 --llama-server")
    suffix, expected = manifest["assets"][key]
    tag = manifest["tag"]
    archive = f"llama-{tag}-bin-{suffix}"
    url = f"https://github.com/ggml-org/llama.cpp/releases/download/{tag}/{archive}"
    curl = shutil.which("curl")
    if not curl:
        raise SystemExit("请先安装 curl")
    destination = runtime / tag
    server = "llama-server.exe" if platform.system() == "Windows" else "llama-server"
    if any(destination.rglob(server)):
        return
    with tempfile.TemporaryDirectory(dir=runtime) as temporary:
        path = Path(temporary) / archive
        subprocess.run(
            [
                curl,
                "-fL",
                "--connect-timeout",
                "15",
                "--max-time",
                "300",
                "--retry",
                "1",
                "-o",
                str(path),
                url,
            ],
            check=True,
        )
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise SystemExit("llama.cpp SHA-256 校验失败")
        extracted = Path(temporary) / "extracted"
        if path.name.endswith(".zip"):
            shutil.unpack_archive(path, extracted)
        else:
            shutil.unpack_archive(path, extracted, filter="data")
        if not any(extracted.rglob(server)):
            raise SystemExit("官方压缩包中没有找到 llama-server")
        extracted.rename(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("full", "lite"), default="lite")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--runtime-only", action="store_true")
    args = parser.parse_args()
    if args.runtime_only:
        install_runtime()
        return
    npm = shutil.which("npm.cmd" if platform.system() == "Windows" else "npm")
    if not npm:
        raise SystemExit("请先激活 minecompanion Conda 环境")
    subprocess.run(
        [npm, "ci", "--no-audit", "--no-fund"], cwd=ROOT / "bridge", check=True, timeout=300
    )
    if args.local or args.edition == "full":
        install_runtime()
        subprocess.run([sys.executable, str(ROOT / "scripts/download_model.py")], check=True)


if __name__ == "__main__":
    main()
