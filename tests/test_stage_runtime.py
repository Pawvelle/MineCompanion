"""Synthetic release archives and mocked HTTP. No external downloads or execution."""

import hashlib
import io
import json
import tarfile
from functools import partial
from zipfile import ZipFile

import httpx
import pytest

from scripts import build_engine as engine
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
    source = cache / "licenses/llama-b13065.tar.gz"
    source.parent.mkdir()
    source.write_bytes(b"mock source")
    monkeypatch.setattr(engine, "SOURCE_SHA256", stage._sha256(source))
    monkeypatch.setattr(stage, "LLAMA_LICENSE_SHA256", hashlib.sha256(b"llama").hexdigest())

    def mock_build(archive, work, native):
        assert archive == source and native == target
        work.mkdir(parents=True)
        (work / "LICENSE").write_bytes(b"llama")
        (work / "llama-server.exe").write_bytes(fake_pe)
        (work / "llama-cli.exe").write_bytes(fake_pe)
        (work / "unexpected.dll").write_bytes(fake_pe)
        return work / "llama-server.exe", work / "LICENSE"

    monkeypatch.setattr(engine, "build", mock_build)
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime/manifest.json").write_text(json.dumps({"tag": engine.TAG}), "utf-8")
    dest = tmp_path / "中文 client"
    dest.mkdir()
    (dest / "unrelated").write_bytes(b"preserve")
    stage.stage_runtime(dest, cache)
    assert (dest / "unrelated").read_bytes() == b"preserve"
    assert (dest / "runtime/node.exe").read_bytes() == fake_pe
    binary = dest / "runtime/llama/llama-server.exe"
    assert binary.read_bytes() == fake_pe
    assert list(binary.parent.iterdir()) == [binary]
    record = json.loads((dest / "runtime-manifest.json").read_bytes())
    assert record["target"] == target and record["commit"] == engine.COMMIT
    assert record["sha256"] == stage._sha256(binary)
    assert record["source_sha256"] == engine.SOURCE_SHA256
    assert (dest / "client-mod/build/libs" / jar.name).read_bytes() == jar.read_bytes()
    assert (dest / "licenses/llama.txt").read_bytes() == b"llama"
    assert (dest / "licenses/fabric-api.txt").read_bytes() == b"fabric"
    assert not set(p.name for p in dest.rglob("*")) & {"llama-cli.exe", "unexpected.dll", "npm.cmd"}
    other = "Windows-ARM64" if arch == "AMD64" else "Windows-AMD64"
    with pytest.raises(ValueError, match=other):
        stage._verify_machine(dest / "runtime/node.exe", other)


def test_mac_rejects_escaping_library_link_and_wrong_cpu(tmp_path, monkeypatch):
    source = tmp_path / "test.tar.gz"
    with tarfile.open(source, "w:gz") as files:
        entry = tarfile.TarInfo(f"llama.cpp-{engine.COMMIT}/libllama.1.dylib")
        entry.type = tarfile.SYMTYPE
        entry.linkname = "../external"
        files.addfile(entry)
    monkeypatch.setattr(engine, "SOURCE_SHA256", stage._sha256(source))
    with pytest.raises(ValueError, match="Unexpected"):
        engine._source(source, tmp_path / "source")
    with pytest.raises(ValueError, match="Darwin-arm64"):
        stage._verify_machine(source, "Darwin-arm64")


def test_engine_source_cache_integrity(tmp_path, monkeypatch):
    archive = tmp_path / "llama.tar.gz"
    destination = tmp_path / "source"
    with tarfile.open(archive, "w:gz") as files:
        file = tarfile.TarInfo(f"llama.cpp-{engine.COMMIT}/tools/server/main.cpp")
        file.size = 4
        files.addfile(file, io.BytesIO(b"mock"))
    with pytest.raises(ValueError, match="SHA-256"):
        engine._source(archive, destination)
    monkeypatch.setattr(engine, "SOURCE_SHA256", stage._sha256(archive))
    engine._source(archive, destination)
    source = destination / "tools/server/main.cpp"
    original = source.stat().st_mtime_ns
    engine._source(archive, destination)
    assert source.read_bytes() == b"mock" and source.stat().st_mtime_ns == original
    extra = destination / "ui/apps/chat/dist/index.html"
    extra.parent.mkdir(parents=True)
    extra.write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="Unexpected cached"):
        engine._source(archive, destination)
    extra.unlink()
    source.write_bytes(b"modification")
    with pytest.raises(ValueError, match="Modified cached"):
        engine._source(archive, destination)


@pytest.mark.parametrize("target", engine.TARGETS)
def test_engine_build_boundaries(tmp_path, target):
    flags = engine._options(target, tmp_path / "build directory")
    for name in (
        "LLAMA_OPENSSL",
        "LLAMA_BUILD_BORINGSSL",
        "LLAMA_BUILD_LIBRESSL",
        "LLAMA_BUILD_UI",
        "LLAMA_USE_PREBUILT_UI",
        "GGML_OPENMP",
        "GGML_RPC",
        "BUILD_SHARED_LIBS",
    ):
        assert f"-D{name}=OFF" in flags
    assert "-DFETCHCONTENT_FULLY_DISCONNECTED=ON" in flags
    if target == "Darwin-arm64":
        assert "-DGGML_METAL_EMBED_LIBRARY=ON" in flags
    else:
        triple = "aarch64" if target.endswith("ARM64") else "x86_64"
        for lang in ("C", "CXX"):
            assert f"-DCMAKE_{lang}_COMPILER_TARGET={triple}-pc-windows-msvc" in flags
    cache = tmp_path / "CMakeCache.txt"
    records = [f"{key}:BOOL=OFF" for key in engine.DISABLED]
    records.extend(
        ["GGML_METAL:BOOL=ON", "GGML_METAL_EMBED_LIBRARY:BOOL=ON", "GGML_ACCELERATE:BOOL=ON"]
    )
    cache.write_text("\n".join(records), "utf-8")
    header = tmp_path / "ui/apps/chat/ui.h"
    header.parent.mkdir(parents=True)
    header.write_text("#define LLAMA_UI_HAS_ASSETS 1", "utf-8")
    with pytest.raises(ValueError, match="web assets"):
        engine._audit_build(tmp_path, target)
    header.write_text("/* #undef LLAMA_UI_HAS_ASSETS */\narray<llama_ui_asset, 0>", "utf-8")
    engine._audit_build(tmp_path, target)
    cache.write_text(
        cache.read_text("utf-8").replace("LLAMA_OPENSSL:BOOL=OFF", "LLAMA_OPENSSL:BOOL=ON")
    )
    with pytest.raises(ValueError, match="LLAMA_OPENSSL"):
        engine._audit_build(tmp_path, target)


@pytest.mark.parametrize("target", ["Windows-AMD64", "Windows-ARM64"])
def test_mock_engine_imports_reject_external_libraries(tmp_path, monkeypatch, target):
    from scripts import windows_runtime

    imports = {"kernel32.dll", "api-ms-win-crt-runtime-l1-1-0.dll", "msvcp140.dll"}
    monkeypatch.setattr(windows_runtime, "_imports", lambda _: imports)
    engine._audit_windows(tmp_path, target)
    imports.add("libomp.dll")
    with pytest.raises(ValueError, match="libomp"):
        engine._audit_windows(tmp_path, target)
