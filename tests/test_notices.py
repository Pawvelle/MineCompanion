"""Small, synthetic distribution fixtures. No network and no installed Qt required."""

import io
import json
import platform
import sys
import tarfile
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts import notices


def test_portable_notices_only_copy_texts_and_builtin_static_links(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.delenv("MC_PYTHON_LICENSES", raising=False)
    notices._portable_notices(output)
    assert not list(output.iterdir())
    monkeypatch.setenv("MC_PYTHON_LICENSES", "relative")
    with pytest.raises(ValueError, match="absolute"):
        notices._portable_notices(output)
    monkeypatch.setenv("MC_PYTHON_LICENSES", str(source))
    metadata = {
        "python_version": platform.python_version(),
        "build_info": {
            "extensions": {
                sys.builtin_module_names[0]: [
                    {
                        "links": [{"path_static": "build/lib/mock.a"}, {"system": True}],
                        "license_paths": ["licenses/LICENSE.mock.txt"],
                    }
                ],
                "_not_built_in": [{"links": [{"path_static": "other.a"}]}],
            }
        },
        "private": str(source),
    }
    (source / "PYTHON.json").write_text(json.dumps(metadata), "utf-8")
    (source / "LICENSE.cpython.txt").write_bytes(b"CPython fixture")
    with pytest.raises(ValueError, match="Incomplete"):
        notices._portable_notices(output)
    (source / "LICENSE.mock.txt").write_bytes(b"Module fixture")
    notices._portable_notices(output)
    text = (output / "portable-python.txt").read_text("utf-8")
    assert "CPython fixture" in text and "Module fixture" in text
    rows = (output / "cpython-static.tsv").read_text("utf-8")
    assert "mock.a" in rows and "other.a" not in rows
    assert str(source) not in text + rows and "build/lib" not in rows
    assert not (output / "PYTHON.json").exists()


def _npm_fixture(bridge: Path, declared: str = "MIT") -> Path:
    package = bridge / "node_modules/vec3"
    package.mkdir(parents=True)
    pin = {"version": "0.1.10", "license": declared}
    (package / "package.json").write_text(json.dumps(dict(pin, name="vec3")), "utf-8")
    lock = {
        "packages": {
            "": {},
            "node_modules/vec3": pin,
            "node_modules/mock-tool": {"dev": True},
            "node_modules/mock-optional": {"optional": True},
        }
    }
    (bridge / "package-lock.json").write_text(json.dumps(lock), "utf-8")
    return package


def test_includes_npm_license_and_notice_and_rejects_drift(tmp_path):
    package = _npm_fixture(tmp_path)
    (package / "LICENSE").write_text("Mock license", "utf-8")
    (package / "NOTICE.md").write_text("Mock notice", "utf-8")
    components = notices._npm_notices(tmp_path, tmp_path)
    assert [entry["name"] for entry in components] == ["vec3"]
    text = (tmp_path / "npm.txt").read_text("utf-8")
    assert "Mock license" in text and "Mock notice" in text
    (package / "package.json").write_text('{"name":"vec3","version":"9"}', "utf-8")
    with pytest.raises(ValueError, match="metadata differs"):
        notices._npm_notices(tmp_path, tmp_path)


def test_unknown_bsd_terms_require_review(tmp_path):
    _npm_fixture(tmp_path, "BSD")
    (entry,) = notices._npm_notices(tmp_path, tmp_path)
    assert "vec3@0.1.10" in (tmp_path / "REVIEW.txt").read_text("utf-8")
    assert "BSD-3-Clause" not in (tmp_path / "npm.txt").read_text("utf-8")
    assert entry["authors"] == [{"name": "Andrew Kelley"}]
    source = entry["externalReferences"][0]["url"]
    assert source.endswith("/0e571deb0d892d0ddc9f4612ec937ae113c343be/package.json")
    assert source in (tmp_path / "npm.txt").read_text("utf-8")


def test_reviewed_mit_package_keeps_credit_and_source_offline(tmp_path):
    root = tmp_path / "node_modules/prismarine-item"
    root.mkdir(parents=True)
    for version in ("1.18.0", "9.9.9"):
        pin = {"version": version, "license": "MIT"}
        (root / "package.json").write_text(json.dumps(dict(pin, name=root.name)), "utf-8")
        lock = {"packages": {"node_modules/prismarine-item": pin}}
        (tmp_path / "package-lock.json").write_text(json.dumps(lock), "utf-8")
        (entry,) = notices._npm_notices(tmp_path, tmp_path)
        text = (tmp_path / "npm.txt").read_text("utf-8")
        assert "Permission is hereby granted" in text
        if version == "1.18.0":
            assert entry["authors"] == [{"name": "Romain Beaumont"}]
            assert "e734157ec9153b1f4ca5d921c9ddaa2bc8ca880b" in text
        else:
            assert "authors" not in entry
            assert "9.9.9" in (tmp_path / "REVIEW.txt").read_text("utf-8")


def test_qt_notices_read_selected_text_without_unpacking(tmp_path, monkeypatch):
    archive = tmp_path / "mock.tar.xz"
    with tarfile.open(archive, "w:xz") as files:
        for name in (
            "LICENSES/LGPL-3.0-only.txt",
            "LICENSES/GPL-3.0-only.txt",
            "LICENSES/CC0-1.0.txt",
            "sub/qt_attribution.json",
            "../../NOTICE",
            "secret.txt",
        ):
            data = f"Mock {name}".encode()
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            files.addfile(entry, io.BytesIO(data))
    folder = tmp_path / "licenses"
    folder.mkdir()
    monkeypatch.setattr(notices, "_fetch", lambda *args: archive)
    notices._qt_notices(folder)
    text = (folder / "qtbase.txt").read_text("utf-8")
    assert "sub/qt_attribution.json" in text and "secret" not in text
    assert not (tmp_path / "NOTICE").exists()
    assert (folder / "LGPL-3.0-only.txt").read_bytes().startswith(b"Mock")


def test_inventory_excludes_weights_and_local_paths(tmp_path, monkeypatch):
    monkeypatch.delenv("MC_PYTHON_LICENSES", raising=False)
    folder = tmp_path / "licenses"
    folder.mkdir()
    for name in ("node.txt", "llama.txt", "fabric-api.txt"):
        (folder / name).write_text("Mock license", "utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion="2.0.1"', "utf-8")
    (tmp_path / "runtime-manifest.json").write_text('{"tag":"mock"}', "utf-8")
    (tmp_path / "models").mkdir()
    model = (notices.ROOT / "models/manifest.json").read_bytes()
    (tmp_path / "models/manifest.json").write_bytes(model)
    libs = tmp_path / "client-mod/build/libs"
    libs.mkdir(parents=True)
    for name, identifier in (
        ("minecompanion-client-0.1.14", "minecompanion_client"),
        (f"fabric-api-{notices.FABRIC_VERSION}", "fabric-api"),
    ):
        with ZipFile(libs / f"{name}.jar", "w") as archive:
            metadata = {"id": identifier, "version": "fixture", "license": "Mock"}
            if identifier == "fabric-api":
                buffer = io.BytesIO()
                with ZipFile(buffer, "w") as nested:
                    module = {"id": "fixture-module", "version": "1", "license": "Apache-2.0"}
                    nested.writestr("fabric.mod.json", json.dumps(module))
                    nested.writestr("LICENSE-example", "Mock nested notice")
                archive.writestr("META-INF/jars/example.jar", buffer.getvalue())
                metadata["jars"] = [{"file": "META-INF/jars/example.jar"}]
            archive.writestr("fabric.mod.json", json.dumps(metadata))
    _npm_fixture(tmp_path / "bridge")
    for method in ("_qt_notices", "_llama_notices", "_native_notices", "_python_notices"):
        monkeypatch.setattr(notices, method, lambda *args: [])
    # Synthetic test roots have no staged interpreter or platform binaries.
    if notices.sys.platform == "win32":
        monkeypatch.setattr("scripts.windows_python_notices.generate", lambda root: [])
    notices.generate(tmp_path)
    text = (tmp_path / "sbom.json").read_text("utf-8")
    assert str(tmp_path) not in text
    bom = json.loads(text)
    assert bom["metadata"]["component"]["version"] == "2.0.1"
    (optional,) = [entry for entry in bom["components"] if entry.get("scope") == "optional"]
    assert optional["hashes"][0]["content"] == json.loads(model)["sha256"]
    assert "vec3" in (folder / "inventory.tsv").read_text("utf-8")
    (nested,) = [entry for entry in bom["components"] if entry["name"] == "fixture-module"]
    assert nested["hashes"][0]["alg"] == "SHA-256"
    assert "llama.cpp" in (folder / "REVIEW.txt").read_text("utf-8")
    assert not list(tmp_path.rglob("*.gguf"))


def test_llama_collects_licence_and_comments_without_implementation(tmp_path, monkeypatch):
    archive = tmp_path / "fixture.tar.gz"
    with tarfile.open(archive, "w:gz") as files:
        for name, data in (
            ("vendor/LICENCE.md", b"mock licence"),
            ("vendor/example.h", b"mock code\nmock embedded notice\nmock code\n"),
            ("cmake/license.cmake", b"mock code"),
        ):
            entry = tarfile.TarInfo(f"fixture/{name}")
            entry.size = len(data)
            files.addfile(entry, io.BytesIO(data))
    folder = tmp_path / "licenses"
    folder.mkdir()
    (tmp_path / "runtime-manifest.json").write_text('{"tag":"b13065"}', "utf-8")
    monkeypatch.setattr(notices, "_fetch", lambda *args: archive)
    monkeypatch.setattr(notices, "LLAMA_COMMENTS", {"vendor/example.h": (2, 2)})
    notices._llama_notices(folder)
    text = (folder / "llama-vendors.txt").read_text("utf-8")
    assert "mock licence" in text and "mock embedded notice" in text
    assert "mock code" not in text


def test_archive_only_verified_sources_and_notices(tmp_path, monkeypatch):
    import hashlib

    from scripts import license_archive as export

    folder = tmp_path / "licenses"
    folder.mkdir()
    out = tmp_path / "output"
    for name in export.REQUIRED:
        (folder / name).write_bytes(b"synthetic license")
    assert len(notices.QT_ARCHIVES) == 5
    assert "qttranslations" in notices.QT_ARCHIVES
    source = tmp_path / f"test-everywhere-src-{notices.QT_VERSION}.tar.xz"
    source.write_bytes(b"mock source")
    monkeypatch.setattr(
        export, "QT_ARCHIVES", {"test": hashlib.sha256(source.read_bytes()).hexdigest()}
    )
    export.archive(tmp_path, out, "macOS-arm64", tmp_path)
    with ZipFile(next(out.glob("*-qt-sources.zip"))) as archive:
        assert archive.read(source.name) == b"mock source"
        assert source.name.encode() in archive.read("SHA256SUMS")
    with ZipFile(next(out.glob("*-notices.zip"))) as archive:
        assert set(archive.namelist()) == export.REQUIRED
    assert next(out.glob("*.review.txt")).read_bytes() == b"synthetic license"
    assert len(list(out.glob("*.sha256"))) == 3
    source.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="unverified"):
        export._sources(tmp_path)
    with pytest.raises(ValueError, match="windows-python"):
        export.archive(tmp_path, out, "Windows-arm64")
    (folder / "user-private.txt").write_text("fixture", "utf-8")
    with pytest.raises(ValueError, match="Unexpected license"):
        export.archive(tmp_path, out, "macOS-arm64")


def test_npm_sbom_references_pinned_archive_integrity(tmp_path):
    import base64

    _npm_fixture(tmp_path, "BSD")
    path = tmp_path / "package-lock.json"
    lock = json.loads(path.read_bytes())
    pin = lock["packages"]["node_modules/vec3"]
    pin["integrity"] = "sha512-" + base64.b64encode(bytes(64)).decode("ascii")
    pin["resolved"] = "https://registry.npmjs.org/vec3/-/vec3-0.1.10.tgz"
    path.write_text(json.dumps(lock), "utf-8")
    (package,) = notices._npm_notices(tmp_path, tmp_path)
    assert package["hashes"] == [{"alg": "SHA-512", "content": bytes(64).hex()}]
    assert package["externalReferences"][1]["url"] == pin["resolved"]
    pin["integrity"] = "sha512-AQ=="
    path.write_text(json.dumps(lock), "utf-8")
    with pytest.raises(ValueError, match="npm integrity"):
        notices._npm_notices(tmp_path, tmp_path)


def test_qt_inventory_tracks_translations_and_flags_extra_native_modules(tmp_path):
    (tmp_path / "licenses").mkdir()
    qt = tmp_path / "PySide6"
    qt.mkdir()
    for name in ("Qt6Core.dll", "Qt6Qml.dll", "opengl32sw.dll", "qtbase_zh_CN.qm"):
        (qt / name).write_bytes(b"fixture")
    review = "\n".join(notices._qt_inventory(tmp_path))
    assert "Qt6Qml.dll" in review and "opengl32sw.dll" in review
    assert "Qt6Core.dll" not in review
    assert "qtbase_zh_CN.qm" in (tmp_path / "licenses/qt-deployed.txt").read_text()
