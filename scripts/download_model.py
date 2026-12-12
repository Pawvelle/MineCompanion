"""Resume and verify the pinned Hugging Face GGUF using macOS/Windows curl."""

import hashlib
import json
import os
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"


def valid(path: Path, metadata: dict) -> bool:
    if not path.is_file() or path.stat().st_size != metadata["size"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == metadata["sha256"]


@contextmanager
def download_lock():
    # The OS releases the handle lock if the downloader is interrupted or killed.
    with (MODELS / ".download.lock").open("ab") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("另一个进程正在下载或校验模型，请等它完成后重试。") from exc
        yield


def download(metadata: dict) -> None:
    target = MODELS / metadata["filename"]
    if valid(target, metadata):
        print(f"已验证 {target}")
        return
    if target.exists():
        raise SystemExit(f"文件校验失败，请先移走 {target}")
    curl = shutil.which("curl")
    if not curl:
        raise SystemExit("请先安装 curl")
    partial = target.with_suffix(".gguf.part")
    url = "https://huggingface.co/{repo}/resolve/{revision}/{filename}".format(**metadata)
    if not partial.exists() or partial.stat().st_size < metadata["size"]:
        subprocess.run(
            [
                curl,
                "--fail",
                "--location",
                "--connect-timeout",
                "15",
                "--max-time",
                "1200",
                "--speed-limit",
                "1024",
                "--speed-time",
                "60",
                "--retry",
                "1",
                "--continue-at",
                "-",
                "--output",
                str(partial),
                url,
            ],
            check=True,
        )
    if not valid(partial, metadata):
        raise SystemExit(f"SHA-256 或文件大小校验失败，请先移走 {partial}")
    partial.replace(target)
    print(f"已验证 {target} SHA-256 {metadata['sha256']}")


def main() -> None:
    metadata = json.loads((MODELS / "manifest.json").read_text(encoding="utf-8"))
    with download_lock():
        download(metadata)


if __name__ == "__main__":
    main()
