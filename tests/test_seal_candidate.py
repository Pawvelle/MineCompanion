"""Isolated CI packaging checks with synthetic releases, mock downloads and mock age."""

import hashlib
import io
import json
import subprocess
import tarfile
from types import SimpleNamespace
from zipfile import ZIP_STORED, ZipFile

import pytest

from scripts import seal_candidate as candidate

RECIPIENT = "age1pq1" + "a" * 1952
BUILD = {"tag": candidate.TAG, "commit": "c" * 40, "clean": True}


def _fixture(tmp_path, monkeypatch, target="macOS-arm64"):
    dist = tmp_path.resolve() / "临时 发行"
    resources = dist / "app"
    release = dist / "release"
    resources.mkdir(parents=True)
    release.mkdir()
    (resources / "build-info.json").write_text(json.dumps(BUILD), "utf-8")
    mac = target == "macOS-arm64"
    machine = {"macOS-arm64": "arm64", "Windows-x64": "AMD64", "Windows-arm64": "ARM64"}
    monkeypatch.setattr(candidate, "platform", SimpleNamespace(machine=lambda: machine[target]))
    monkeypatch.setattr(candidate, "DIST", dist)
    monkeypatch.setattr(candidate, "RESOURCES", resources)
    monkeypatch.setattr(candidate, "MAC", mac)
    monkeypatch.setenv("MC_PREVIEW_RECIPIENT", RECIPIENT)
    monkeypatch.setenv("GITHUB_SHA", BUILD["commit"])
    monkeypatch.setattr(candidate, "_fetch", lambda *args: pytest.fail("unexpected download"))
    name = f"MineCompanion-{candidate.VERSION}-{target}"
    files = [name + ".review.txt", name + "-notices.zip"]
    if mac:
        files += [
            name + ".dmg",
            name + ".cdx.json",
            f"MineCompanion-{candidate.VERSION}-qt-sources.zip",
        ]
    else:
        files += [name + "-Setup.exe", name + "-Setup.cdx.json"]
    for filename in files:
        data = filename.encode()
        (release / filename).write_bytes(data)
        checksum = f"{hashlib.sha256(data).hexdigest()}  {filename}\n"
        (release / (filename + ".sha256")).write_bytes(checksum.encode())
    return name, release


@pytest.mark.parametrize("target", ["macOS-arm64", "Windows-x64", "Windows-arm64"])
def test_mock_seal_native_candidate(tmp_path, monkeypatch, target):
    stem, release = _fixture(tmp_path, monkeypatch, target)
    files = {file.name: file.read_bytes() for file in release.iterdir()}
    files[stem + ".build.json"] = json.dumps(BUILD).encode()

    def fetch(url, path, expected):
        suffix, digest = candidate.AGE[target]
        assert (
            url
            == f"https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-{suffix}"
        )
        assert expected == digest and len(digest) == 64
        if target.startswith("macOS"):
            with tarfile.open(path, "w:gz") as package:
                info = tarfile.TarInfo("age/age")
                info.size = 4
                package.addfile(info, io.BytesIO(b"mock"))
        else:
            with ZipFile(path, "w") as package:
                package.writestr("age/age.exe", b"mock")
                package.writestr("age/unused.exe", b"unused")
        return path

    def encrypt(args, *, check, timeout):
        tool, option, recipient, output, sealed, archive = args
        assert check and timeout and (option, recipient, output) == ("-r", RECIPIENT, "-o")
        assert tool.read_bytes() == b"mock" and not (tool.parent / "unused.exe").exists()
        with ZipFile(archive) as bundle:
            assert all(entry.compress_type == ZIP_STORED for entry in bundle.infolist())
            assert {name: bundle.read(name) for name in bundle.namelist()} == files
        sealed.write_bytes(b"mock ciphertext")

    monkeypatch.setattr(candidate, "_fetch", fetch)
    monkeypatch.setattr(candidate.subprocess, "run", encrypt)
    output = candidate.seal()
    assert output == candidate.DIST / "private" / f"{stem}.zip.age"
    assert output.read_bytes() == b"mock ciphertext"
    assert {path.name for path in candidate.DIST.iterdir()} == {"app", "release", "private"}
    assert list(output.parent.iterdir()) == [output]


@pytest.mark.parametrize(
    "change", ["recipient", "revision", "extra", "missing", "content", "checksum", "stale"]
)
def test_reject_invalid_candidate_before_download(tmp_path, monkeypatch, change):
    stem, release = _fixture(tmp_path, monkeypatch)
    if change == "recipient":
        monkeypatch.setenv("MC_PREVIEW_RECIPIENT", RECIPIENT + "\n")
    elif change == "revision":
        monkeypatch.setenv("GITHUB_SHA", "not-a-commit")
    elif change == "extra":
        (release / "private.gguf").write_bytes(b"fixture")
    elif change == "missing":
        (release / (stem + ".cdx.json.sha256")).unlink()
    elif change == "content":
        (release / (stem + ".dmg")).write_bytes(b"changed")
    elif change == "checksum":
        checksum = release / (stem + ".dmg.sha256")
        checksum.write_bytes(checksum.read_bytes().replace(b".dmg", b".exe"))
    else:
        private = candidate.DIST / "private"
        private.mkdir()
        (private / "previous.age").write_bytes(b"stale")
    with pytest.raises(ValueError):
        candidate.seal()


@pytest.mark.parametrize(
    "change", [{"clean": False}, {"clean": 1}, {"tag": "old"}, {"commit": "d" * 40}, {"extra": 1}]
)
def test_reject_wrong_identity(tmp_path, monkeypatch, change):
    _fixture(tmp_path, monkeypatch)
    (candidate.RESOURCES / "build-info.json").write_text(json.dumps(BUILD | change), "utf-8")
    with pytest.raises(ValueError, match="identity"):
        candidate.seal()


@pytest.mark.parametrize("entry", [".dmg", ".dmg.sha256", "build-info.json", "release", "private"])
def test_reject_links(tmp_path, monkeypatch, entry):
    stem, release = _fixture(tmp_path, monkeypatch)
    if entry in ("private", "release"):
        path = candidate.DIST / entry
        path.mkdir(exist_ok=True)
    elif entry == "build-info.json":
        path = candidate.RESOURCES / entry
    else:
        path = release / (stem + entry)
    original = path.rename(tmp_path / "original")
    try:
        path.symlink_to(original, target_is_directory=original.is_dir())
    except OSError as exc:
        pytest.skip(f"Symbolic links unavailable: {exc}")
    with pytest.raises(ValueError):
        candidate.seal()


def test_failed_encryption_cannot_be_uploaded(tmp_path, monkeypatch):
    _fixture(tmp_path, monkeypatch)

    def fail(args, **kwargs):
        args[-2].write_bytes(b"incomplete ciphertext")
        raise subprocess.CalledProcessError(1, "mock-age")

    monkeypatch.setattr(candidate, "_age", lambda directory, target: directory / "mock-age")
    monkeypatch.setattr(candidate.subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        candidate.seal()
    assert {path.name for path in candidate.DIST.iterdir()} == {"app", "release"}
