"""Direct, integrity-pinned npm installation for the three non-bundled game packages."""

import base64
import hashlib
import json
import os
import shutil
import tarfile
import tempfile
from pathlib import Path

import httpx

from .paths import user_paths

DATA = "minecraft-data-3.119.0"
EXTERNAL = {
    "node_modules/vec3": "vec3-0.1.10",
    "node_modules/prismarine-physics/node_modules/vec3": "vec3-0.2.0",
    "node_modules/minecraft-data": DATA,
}


def installed_dir() -> Path:
    return user_paths().data / "bridge" / ("+".join(EXTERNAL.values()))


def tree_digest(directory: Path) -> str:
    """Cover every name and byte, including added executable files, on each reuse."""
    digest = hashlib.sha256()
    if not directory.is_dir() or directory.is_symlink() or directory.is_junction():
        raise ValueError("Expected a real package directory")
    for path in sorted(directory.rglob("*"), key=lambda p: p.relative_to(directory).as_posix()):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Unexpected link")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError("Unexpected special file")
        digest.update(path.relative_to(directory).as_posix().encode() + b"\0")
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest()


def _extract(archive: Path, target: Path) -> None:
    remaining = 550_000_000
    with tarfile.open(archive, "r|gz") as files:
        for number, entry in enumerate(files):
            parts = entry.name.split("/")
            remaining -= entry.size
            if (
                number >= 1500
                or remaining < 0
                or not entry.isfile()
                or entry.size < 0
                or not entry.name.startswith("package/")
                or any(p in ("", ".", "..") or ":" in p or "\\" in p for p in parts)
            ):
                raise ValueError("Unexpected package entry")
            dest = target.joinpath(*parts[1:])
            dest.parent.mkdir(parents=True, exist_ok=True)
            with files.extractfile(entry) as source, dest.open("xb") as output:
                shutil.copyfileobj(source, output)


def _install(client: httpx.Client, pin: dict, spec: str, temp: Path, target: Path) -> None:
    name, version = spec.rsplit("-", 1)
    url = f"https://registry.npmjs.org/{name}/-/{spec}.tgz"
    if pin["resolved"] != url or pin["version"] != version:
        raise ValueError("Unexpected registry or package version")
    archive = temp / (spec + ".tgz")
    digest = hashlib.sha512()
    with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
        response.raise_for_status()
        with archive.open("xb") as stream:
            for chunk in response.iter_raw(256 * 1024):
                if stream.tell() + len(chunk) > 30_000_000:
                    raise ValueError("Unexpected package size")
                stream.write(chunk)
                digest.update(chunk)
    if "sha512-" + base64.b64encode(digest.digest()).decode() != pin["integrity"]:
        raise ValueError("Package integrity mismatch")
    _extract(archive, target)


def _verified(directory: Path, hashes: dict) -> bool:
    return (
        directory.is_dir()
        and not directory.is_symlink()
        and not directory.is_junction()
        and set(hashes) == set(EXTERNAL.values()) == {p.name for p in directory.iterdir()}
        and all(tree_digest(directory / spec) == hashes[spec] for spec in EXTERNAL.values())
    )


def ensure_bridge(bridge: Path) -> Path:
    """Run in a worker. Publish one complete set and never run a package lifecycle script."""
    dest = installed_dir()
    try:
        expected = json.loads((bridge / "upstream.json").read_bytes())
        if _verified(dest, expected):
            return dest
        pins = json.loads((bridge / "package-lock.json").read_bytes())["packages"]
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if shutil.disk_usage(dest.parent).free < 600_000_000:
            raise OSError("Insufficient space")
        with tempfile.TemporaryDirectory(dir=dest.parent) as work:
            temp = Path(work)
            stage = temp / "packages"
            with httpx.Client(timeout=45, follow_redirects=False) as client:
                for relative, spec in EXTERNAL.items():
                    _install(client, pins[relative], spec, temp, stage / spec)
            if not _verified(stage, expected):
                raise ValueError("Unexpected extracted files")
            if _verified(dest, expected):  # Another instance already finished.
                return dest
            if os.path.lexists(dest):
                # Preserve unexpected files without ever loading them.
                dest.rename(Path(tempfile.mkdtemp(dir=dest.parent, prefix="invalid-")) / "old")
            stage.rename(dest)
        return dest
    except (OSError, httpx.HTTPError, tarfile.TarError, ValueError, KeyError) as error:
        raise ValueError(
            "游戏组件校验或安装失败，请确认可访问 registry.npmjs.org 并预留 600 MB 后重试。"
            " Game setup failed. Check registry.npmjs.org access and 600 MB free space."
        ) from error
