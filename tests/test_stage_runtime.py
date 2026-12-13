"""Synthetic release archives and mocked HTTP. No external downloads or execution."""

import hashlib
import json
import tarfile
from functools import partial
from zipfile import ZipFile

import httpx
import pytest

from scripts import stage_runtime as stage


def test_fetch_validates_cache_downloads_and_redirects(monkeypatch, tmp_path):
    cache = tmp_path / "runtime.zip"
    url = "https://example.invalid/runtime.zip"
    digest = hashlib.sha256(b"expected").hexdigest()
    requests = []
    replies = [
        httpx.Response(200, content=b"corrupt"),
        httpx.Response(302, headers={"Location": "http://example.invalid/insecure"}),
        httpx.Response(302, headers={"Location": "https://cdn.invalid/verified"}),
        httpx.Response(200, content=b"expected"),
    ]

    def fake(request):
        requests.append(str(request.url))
        return replies.pop(0)

    client = partial(httpx.Client, transport=httpx.MockTransport(fake))
    monkeypatch.setattr(stage.httpx, "Client", client)
    cache.write_bytes(b"bad cache")
    with pytest.raises(ValueError, match="SHA-256"):
        stage._fetch(url, cache, digest)
    with pytest.raises(ValueError, match="HTTPS"):
        stage._fetch(url, cache, digest)
    assert cache.read_bytes() == b"bad cache"
    assert list(tmp_path.iterdir()) == [cache]
    assert stage._fetch(url, cache, digest).read_bytes() == b"expected"
    assert stage._fetch(url, cache, digest) == cache
    assert requests == [url, url, url, "https://cdn.invalid/verified"]


def test_native_build_and_cache_boundaries(monkeypatch, tmp_path):
    monkeypatch.setattr(stage.platform, "system", lambda: "Windows")
    monkeypatch.setattr(stage.platform, "machine", lambda: "ARM64")
    monkeypatch.setattr(stage.sysconfig, "get_platform", lambda: "win-amd64")
    with pytest.raises(ValueError, match="architecture"):
        stage.stage_runtime(tmp_path, tmp_path / "cache")
    monkeypatch.setattr(stage.platform, "machine", lambda: "x86")
    with pytest.raises(ValueError, match="Unsupported"):
        stage.stage_runtime(tmp_path, tmp_path / "cache")
    monkeypatch.setattr(stage.platform, "machine", lambda: "AMD64")
    with pytest.raises(ValueError, match="outside"):
        stage.stage_runtime(tmp_path, tmp_path / "cache")


@pytest.mark.parametrize("arch,code", [("AMD64", 0x8664), ("ARM64", 0xAA64)])
def test_windows_offline_staging(monkeypatch, tmp_path, arch, code):
    target = f"Windows-{arch}"
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(stage.platform, "system", lambda: "Windows")
    monkeypatch.setattr(stage.platform, "machine", lambda: arch)
    monkeypatch.setattr(stage.sysconfig, "get_platform", lambda: f"win-{arch.lower()}")
    monkeypatch.setattr(stage, "ROOT", tmp_path)
    monkeypatch.setenv("GRADLE_USER_HOME", str(tmp_path / "gradle"))
    fake_pe = b"MZ".ljust(60, b"\0") + b"@\0\0\0PE\0\0" + code.to_bytes(2, "little")
    node_suffix = stage.NODE_ASSETS[target][0]
    node = cache / f"node-v{stage.NODE_VERSION}-{node_suffix}"
    with ZipFile(node, "w") as archive:
        archive.writestr(f"{node.stem}/node.exe", fake_pe)
        archive.writestr(f"{node.stem}/LICENSE", "node")
        archive.writestr(f"{node.stem}/npm.cmd", "build only")
    monkeypatch.setitem(stage.NODE_ASSETS, target, (node_suffix, stage._sha256(node)))
    jar = cache / f"fabric-api-{stage.FABRIC_VERSION}.jar"
    with ZipFile(jar, "w") as archive:
        archive.writestr("LICENSE-fabric-api", "fabric")
    monkeypatch.setattr(stage, "FABRIC_SHA256", stage._sha256(jar))
    license_file = cache / "llama-b1-LICENSE"
    license_file.write_bytes(b"llama")
    monkeypatch.setattr(stage, "LLAMA_LICENSE_SHA256", stage._sha256(license_file))
    suffix = "win-cpu-x64.zip" if arch == "AMD64" else "win-cpu-arm64.zip"
    cpu = "ggml-cpu-x64.dll" if arch == "AMD64" else "ggml-cpu.dll"
    engine = cache / f"llama-b1-bin-{suffix}"
    with ZipFile(engine, "w") as archive:
        for name in (
            "llama-server.exe",
            "llama-server-impl.dll",
            "llama.dll",
            "llama-common.dll",
            "ggml.dll",
            "ggml-base.dll",
            "ggml-rpc.dll",
            "libomp.dll",
            "mtmd.dll",
            "llama-cli.exe",
            "../unexpected.dll",
            cpu,
        ):
            archive.writestr(name, fake_pe)
        archive.writestr("LICENSE-LLVM-OpenMP", "OpenMP")
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime/manifest.json").write_text(
        json.dumps({"tag": "b1", "assets": {target: [suffix, stage._sha256(engine)]}})
    )
    dest = tmp_path / "中文 client"
    dest.mkdir()
    (dest / "unrelated").write_bytes(b"preserve")
    stage.stage_runtime(dest, cache)
    assert (dest / "unrelated").read_bytes() == b"preserve"
    assert (dest / "runtime/node.exe").read_bytes() == fake_pe
    assert (dest / "runtime/llama" / cpu).read_bytes() == fake_pe
    assert (dest / "client-mod/build/libs" / jar.name).read_bytes() == jar.read_bytes()
    assert (dest / "licenses/llvm-openmp.txt").read_bytes() == b"OpenMP"
    assert (dest / "licenses/fabric-api.txt").read_bytes() == b"fabric"
    assert not set(p.name for p in dest.rglob("*")) & {"llama-cli.exe", "unexpected.dll", "npm.cmd"}
    other = "Windows-ARM64" if arch == "AMD64" else "Windows-AMD64"
    with pytest.raises(ValueError, match=other):
        stage._verify_machine(dest / "runtime/node.exe", other)


def test_mac_rejects_escaping_library_link_and_wrong_cpu(tmp_path):
    source = tmp_path / "test.tar.gz"
    with tarfile.open(source, "w:gz") as files:
        entry = tarfile.TarInfo("llama-b1/libllama.1.dylib")
        entry.type = tarfile.SYMTYPE
        entry.linkname = "../external"
        files.addfile(entry)
    with pytest.raises(ValueError, match="Unexpected"):
        stage._mac_engine(source, "b1", tmp_path, tmp_path)
    with pytest.raises(ValueError, match="Darwin-arm64"):
        stage._verify_machine(source, "Darwin-arm64")
