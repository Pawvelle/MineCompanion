"""Verify and encrypt one CI build for private review. Never publish the plaintext."""

import hashlib
import json
import os
import platform
import re
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile

from companion.version import TAG
from scripts.freeze import DIST, MAC, RESOURCES, VERSION
from scripts.stage_runtime import _fetch

AGE_URL = "https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-"
AGE = {
    "macOS-arm64": (
        "darwin-arm64.tar.gz",
        "4df1e454ac5385da12332df159e74c1c834cd59aac80dc084d0dcac3a9ce4876",
    ),
    "Windows-x64": (
        "windows-amd64.zip",
        "127128b0b996b289f83515cf623665c720260cbfbb3546fbf5954e5f50b7b45f",
    ),
    "Windows-arm64": (
        "windows-arm64.zip",
        "30ba340886f9841ba92b6b53c486356ba80d6f8646894e7397cce73d7b5d22a3",
    ),
}


def _age(directory: Path, target: str) -> Path:
    suffix, digest = AGE[target]
    source = _fetch(AGE_URL + suffix, directory / suffix, digest)
    if suffix.endswith(".zip"):
        binary = directory / "age.exe"
        with ZipFile(source) as files:
            binary.write_bytes(files.read("age/age.exe"))
    else:
        binary = directory / "age"
        with tarfile.open(source) as files, files.extractfile("age/age") as stream:
            binary.write_bytes(stream.read())
    binary.chmod(0o700)
    return binary


def _file(path: Path) -> Path:
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size < 2**31:
        raise ValueError(f"Invalid candidate file: {path.name}")
    return path


def _archive(archive: Path, stem: str, commit: str) -> None:
    release = DIST / "release"
    if release.resolve() != release or RESOURCES.resolve() != RESOURCES:
        raise ValueError("Refusing linked candidate directories")
    metadata = _file(RESOURCES / "build-info.json")
    if metadata.stat().st_size > 1024:
        raise ValueError("Oversized build identity")
    identity = json.loads(metadata.read_bytes())
    expected = {"tag": TAG, "commit": commit, "clean": True}
    if identity != expected or identity["clean"] is not True:
        raise ValueError("Candidate build identity mismatch")

    binary = stem if MAC else stem + "-Setup"
    names = {
        binary + (".dmg" if MAC else ".exe"),
        binary + ".cdx.json",
        stem + ".review.txt",
        stem + "-notices.zip",
    }
    if MAC:
        names.add(f"MineCompanion-{VERSION}-qt-sources.zip")
    if {p.name for p in release.iterdir()} != names | {name + ".sha256" for name in names}:
        raise ValueError("Missing or unexpected candidate files")

    with ZipFile(archive, "x", compression=ZIP_STORED) as bundle:
        for name in sorted(names):
            checksum = _file(release / (name + ".sha256"))
            digest = hashlib.sha256()
            # Hash the exact bytes copied into the archive, not an earlier read.
            with _file(release / name).open("rb") as src, bundle.open(name, "w") as dst:
                while block := src.read(1024**2):
                    digest.update(block)
                    dst.write(block)
            line = f"{digest.hexdigest()}  {name}\n".encode("ascii")
            if checksum.stat().st_size != len(line) or checksum.read_bytes() != line:
                raise ValueError(f"SHA-256 mismatch: {name}")
            bundle.writestr(checksum.name, line)
        bundle.writestr(stem + ".build.json", json.dumps(expected))


def seal() -> Path:
    recipient = os.environ["MC_PREVIEW_RECIPIENT"]
    commit = os.environ["GITHUB_SHA"]
    if not re.fullmatch("age1[a-z0-9]{50,2200}", recipient):
        raise ValueError("Invalid age recipient")
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Invalid GitHub revision")
    target = (
        "macOS-arm64"
        if MAC
        else {"AMD64": "Windows-x64", "ARM64": "Windows-arm64"}[platform.machine()]
    )
    stem = f"MineCompanion-{VERSION}-{target}"
    private = DIST / "private"
    if (
        private.is_symlink()
        or private.is_junction()
        or (private.exists() and any(private.iterdir()))
    ):
        raise ValueError("Private output must be an empty directory")
    with TemporaryDirectory(dir=DIST) as tmp:
        stage = Path(tmp)
        archive = stage / f"{stem}.zip"
        _archive(archive, stem, commit)
        age = _age(stage, target)
        sealed = stage / f"{archive.name}.age"
        subprocess.run([age, "-r", recipient, "-o", sealed, archive], check=True, timeout=600)
        # A failed encryption must never leave a partial file in the CI upload glob.
        private.mkdir(mode=0o700, exist_ok=True)
        return _file(sealed).rename(private / sealed.name)


if __name__ == "__main__":
    print("Sealed private candidate", seal().name, flush=True)
