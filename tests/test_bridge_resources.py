"""Synthetic package tests. Installed release probes use the real npm registry."""

import base64
import hashlib
import io
import json
import tarfile
from pathlib import Path

import httpx
import pytest

from companion import bridge_resources as resources
from scripts import freeze


def _archive(name="package/index.js", link=False):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        entry = tarfile.TarInfo(name)
        if link:
            entry.type, entry.linkname = tarfile.SYMTYPE, "escape"
        else:
            entry.size = 4
        archive.addfile(entry, io.BytesIO(b"mock"))
    return stream.getvalue()


@pytest.mark.parametrize(
    ("name", "link"),
    [("package/../escape", False), ("package/C:/a", False), ("package/x", True)],
)
def test_unsafe_package(tmp_path, name, link):
    archive = tmp_path / "test.tar.gz"
    archive.write_bytes(_archive(name, link))
    with pytest.raises(ValueError, match="Unexpected package entry"):
        resources._extract(archive, tmp_path / "out")


def _layout(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path / "课程 验收"))
    monkeypatch.setattr(freeze, "DIST", tmp_path)
    bridge = tmp_path / "app/bridge"
    pins = {}
    for relative, spec in resources.EXTERNAL.items():
        directory = bridge / relative
        directory.mkdir(parents=True)
        (directory / "index.js").write_bytes(b"mock")
        pins[relative] = {
            "version": spec.rsplit("-", 1)[1],
            "resolved": f"https://registry.npmjs.org/{directory.name}/-/{spec}.tgz",
            "integrity": "sha512-" + base64.b64encode(hashlib.sha512(_archive()).digest()).decode(),
        }
    (bridge / "package-lock.json").write_text(json.dumps({"packages": pins}))
    freeze.externalize_bridge(bridge)
    return bridge


def test_exclusion_first_use_offline_reuse_and_corruption(tmp_path, monkeypatch):
    monkeypatch.setattr("time.time", lambda: 123)
    archive = _archive()
    bridge = _layout(tmp_path, monkeypatch)
    for relative, spec in resources.EXTERNAL.items():
        (stub,) = (bridge / relative).iterdir()
        assert stub.name == "index.js" and spec in stub.read_text()
        assert "mock" not in stub.read_text()
    calls = []

    def mock(request):
        calls.append(request.url)
        return httpx.Response(200, stream=httpx.ByteStream(archive))

    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(mock), **kw)
    )
    result = resources.ensure_bridge(bridge)
    assert resources.ensure_bridge(bridge) == result
    assert len(calls) == 3
    (result / resources.DATA / "index.js").write_bytes(b"changed")
    archive = b"corrupt"
    with pytest.raises(ValueError, match="registry"):
        resources.ensure_bridge(bridge)
    assert (result / resources.DATA / "index.js").read_bytes() == b"changed"
    archive = _archive()
    resources.ensure_bridge(bridge)
    assert (result / resources.DATA / "index.js").read_bytes() == b"mock"


def test_external_registry_rejected_before_download(tmp_path):
    with httpx.Client() as client, pytest.raises(ValueError, match="registry"):
        resources._install(
            client,
            {"resolved": "https://example.org/not-allowed"},
            resources.DATA,
            tmp_path,
            tmp_path,
        )
