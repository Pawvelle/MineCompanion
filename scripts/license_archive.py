"""Archive staged notices and the exact Qt source set. Does not publish anything."""

import hashlib
import platform
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from scripts.freeze import DIST, MAC, RESOURCES, VERSION, sha256
from scripts.notices import CACHE, QT_ARCHIVES, QT_VERSION
from scripts.release import checksums

REQUIRED = {
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "DISTRIBUTION_LICENSES.md",
    "BRIDGE_LICENSES.md",
    "WINDOWS_LICENSES.md",
    "ENGINE_LICENSES.md",
    "REVIEW.txt",
    "GPL-3.0-only.txt",
    "LGPL-3.0-only.txt",
    "CC0-1.0.txt",
    "fabric-api.txt",
    "inventory.tsv",
    "llama-vendors.txt",
    "llama.txt",
    "node.txt",
    "npm.txt",
    "python-packages.txt",
    "python.txt",
    "qt-deployed.txt",
    "qt-sources.sha256",
    *(f"{name}.txt" for name in QT_ARCHIVES),
}


def _write_zip(path: Path, files: dict[str, bytes]) -> None:
    with ZipFile(path, "w") as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            if not name.endswith(".xz"):
                info.compress_type = ZIP_DEFLATED
            archive.writestr(info, data)
    checksums(path)


def _sources(directory: Path) -> dict[str, bytes]:
    files = {}
    rows = []
    for module, digest in QT_ARCHIVES.items():
        name = f"{module}-everywhere-src-{QT_VERSION}.tar.xz"
        source = directory / name
        if source.is_symlink() or not source.is_file() or sha256(source) != digest:
            raise ValueError(f"Missing or unverified Qt source: {name}")
        files[name] = source.read_bytes()
        if hashlib.sha256(files[name]).hexdigest() != digest:
            raise ValueError(f"Qt source changed while reading: {name}")
        rows.append(f"{digest}  {name}")
    files["SHA256SUMS"] = ("\n".join(rows) + "\n").encode()
    return files


def archive(resources: Path, out: Path, target: str, sources: Path | None = None) -> None:
    folder = resources / "licenses"
    required = REQUIRED.copy()
    if target.startswith("Windows-"):
        required.add("windows-python.txt")
    if (folder / "portable-python.txt").exists():
        required.update(("portable-python.txt", "cpython-static.tsv"))
    data = {}
    for path in sorted(folder.iterdir()):
        if (
            path.is_symlink()
            or not path.is_file()
            or path.name not in required
            and not re.fullmatch(r"native-[a-zA-Z0-9_.+-]+\.txt", path.name)
        ):
            raise ValueError(f"Unexpected license entry: {path.name}")
        value = path.read_bytes()
        if not value or b"\x00" in value or value.startswith(b"GGUF"):
            raise ValueError(f"Missing or binary notice: {path.name}")
        data[path.name] = value
    if missing := required.difference(data):
        raise ValueError(f"Missing notices: {sorted(missing)}")
    out.mkdir(parents=True, exist_ok=True)
    stem = f"MineCompanion-{VERSION}-{target}"
    review = out / f"{stem}.review.txt"
    review.write_bytes(data["REVIEW.txt"])
    checksums(review)
    _write_zip(out / f"{stem}-notices.zip", data)
    if sources:
        archives = _sources(sources)
        archives["DISTRIBUTION_LICENSES.md"] = data["DISTRIBUTION_LICENSES.md"]
        archives["qt-sources.sha256"] = data["qt-sources.sha256"]
        _write_zip(out / f"MineCompanion-{VERSION}-qt-sources.zip", archives)


if __name__ == "__main__":
    target = (
        "macOS-arm64"
        if MAC
        else {"AMD64": "Windows-x64", "ARM64": "Windows-arm64"}[platform.machine()]
    )
    archive(RESOURCES, DIST / "release", target, CACHE / "qt-sources" if MAC else None)
