"""Simulated Windows staging. No installers or network access are required."""

import json
from pathlib import Path

import pytest

from scripts import notices
from scripts import windows_python_notices as windows


def _stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arch: str) -> Path:
    root = tmp_path / "_internal"
    base = tmp_path / "interpreter"
    root.mkdir()
    (base / "DLLs").mkdir(parents=True)
    monkeypatch.setattr(windows.platform, "machine", lambda: arch.upper())
    monkeypatch.setattr(windows.platform, "python_version", lambda: "3.13.17")
    monkeypatch.setattr(windows.sys, "base_prefix", str(base))
    suffix = "-arm64" if arch == "arm64" else ""
    for name in (
        "python313.dll",
        "_ssl.pyd",
        f"libcrypto-3{suffix}.dll",
        f"libssl-3{suffix}.dll",
        "pyexpat.pyd",
        "_decimal.pyd",
    ):
        source = base if name == "python313.dll" else base / "DLLs"
        for folder in (source, root):
            (folder / name).write_bytes(name.encode())
    return root


@pytest.mark.parametrize("arch", ["amd64", "arm64"])
def test_installer_notices_match_selected_binaries(tmp_path, monkeypatch, arch):
    root = _stage(tmp_path, monkeypatch, arch)
    versions = [(n, v) for n, (v, _, _) in windows.LIBRARIES.items()]
    versions.extend([("mpdecimal", "2.5.1"), ("pip", "26.2.2")])

    def fake_fetch(url, target, digest):
        local = tmp_path / target.name
        if url.endswith(".json"):
            assert url.endswith(f"-{arch}.exe.spdx.json")
            assert digest == windows.SPDX[arch]
            packages = [
                {"name": n, "versionInfo": v, "downloadLocation": "https://example.org/"}
                for n, v in versions
            ]
            local.write_text(json.dumps({"packages": packages}), "utf-8")
        elif url.endswith("/Doc/license.rst"):
            local.write_text("Licenses and Acknowledgements for Incorporated Software", "utf-8")
        else:
            assert len(digest) == 64
            local.write_text("/* Copyright example */\nprivate implementation", "utf-8")
            if not url.endswith((".h", ".c")):
                local.write_text("Full license", "utf-8")
        return local

    monkeypatch.setattr(notices, "_fetch", fake_fetch)
    records = windows.generate(root)
    assert {r["name"] for r in records} == {
        "openssl",
        "zlib",
        "libb2",
        "hacl-star",
        "expat",
        "mpdecimal",
    }
    output = (root / "licenses/windows-python.txt").read_text("utf-8")
    assert "Acknowledgements for Incorporated Software" in output
    assert "openssl 3.5.9" in output and "Full license" in output
    assert "mpdecimal 4.0.0" in output and "2.5.1" not in output
    assert "Copyright example" in output and "private implementation" not in output


def test_unverified_interpreter_binary_is_rejected(tmp_path, monkeypatch):
    root = _stage(tmp_path, monkeypatch, "amd64")
    (root / "libssl-3.dll").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="libssl-3.dll"):
        windows.generate(root)
    (root / "libssl-3.dll").unlink()
    with pytest.raises(ValueError, match="Missing CPython"):
        windows.generate(root)
