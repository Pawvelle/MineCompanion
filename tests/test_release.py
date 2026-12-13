"""Validate attachment limits, checksum format and the uncompressed payload."""

import hashlib

import pytest

from scripts.freeze import audit
from scripts.release import LIMIT, checksums


def test_attachment_size_limit_and_hash(tmp_path):
    package = tmp_path / "测试 程序.dmg"
    for size in (0, LIMIT):
        with package.open("wb") as stream:
            stream.truncate(size)
        with pytest.raises(ValueError, match="2 GiB"):
            checksums(package)
        assert not list(tmp_path.glob("*.sha256"))
    package.write_bytes(b"fixture")
    checksums(package)
    digest = hashlib.sha256(b"fixture").hexdigest()
    assert package.with_suffix(".dmg.sha256").read_bytes() == (
        f"{digest}  {package.name}\n".encode()
    )


@pytest.mark.parametrize(
    "name",
    [
        "weights.GGuF",
        "interrupted.part",
        "memory.json",
        ".env",
        ".env.local",
        "world-1.json",
        "credentials.key",
        "client-v1-1.json",
        "renamed.bin",
    ],
)
def test_payload_rejects_private_or_model_files(tmp_path, name):
    assets = tmp_path / "Resources" / "models"
    assets.mkdir(parents=True)
    (assets / "manifest.json").write_text("{}")
    audit(tmp_path)
    (assets / name).write_bytes(b"GGUF\x03\0\0\0" if name == "renamed.bin" else b"fixture")
    with pytest.raises(ValueError):
        audit(tmp_path)


def test_installed_identity_rejects_stale_revision(tmp_path, monkeypatch):
    import json

    from scripts import freeze

    monkeypatch.setattr(freeze, "RESOURCES", tmp_path)
    identity = {"tag": freeze.TAG, "commit": "a" * 40, "clean": True}
    (tmp_path / "build-info.json").write_text(json.dumps(identity))
    freeze.validate_installed({"tag": freeze.TAG, "build": identity})
    with pytest.raises(RuntimeError, match="staged build"):
        freeze.validate_installed({"tag": freeze.TAG, "build": dict(identity, commit="b" * 40)})


def test_probe_log_only_reports_known_metrics(tmp_path):
    from scripts.installed_checks import engine_metrics

    assert engine_metrics(tmp_path) == {"log": False}
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs/llama.log").write_text(
        "fake secret, path and key\nload_tensors: offloaded 0/33 layers to GPU\n"
        "server is listening at http://example.invalid/?token=fixture\n"
    )
    assert engine_metrics(tmp_path) == {
        "log": True,
        "offloaded": ["0/33"],
        "events": ["load_tensors", "server is listening"],
    }
