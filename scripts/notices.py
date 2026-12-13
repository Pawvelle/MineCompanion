"""Generate notices and a CycloneDX inventory from the staged, native distribution."""

import hashlib
import json
import platform
import re
import shutil
import sys
import sysconfig
import tarfile
import tomllib
from importlib.metadata import distribution
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipFile

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from scripts.stage_runtime import FABRIC_VERSION, NODE_VERSION, _fetch

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "build/distribution/downloads"
QT_VERSION = "6.11.1"
QT_ARCHIVES = {
    "qtbase": "d9594a31228aa23ad6b531719a29b45f0f3989fe6c136d45767ea179f233c1ac",
    "qtsvg": "7f3cf02f4824bf03c2c5859ea6db173bf1482a1daf24e6cdf7bc78cfa26a8a94",
    "qtimageformats": "b2bf6c6845ac175ed7f819145483ba4676f617aaa6a5012c8efee63c8bbac413",
    "pyside-setup": "6ffd9835bb0dd2c56f061d62f1616bb1707cfc0202b80e3165d6be087f3965e2",
}


def _component(name: str, version: str, license_name: str, kind: str = "library", **extra) -> dict:
    return {
        "type": kind,
        "name": name,
        "version": version,
        "licenses": [{"license": {"name": license_name}}],
        **extra,
    }


def _qt_notices(folder: Path) -> None:
    """Keep corresponding sources outside the app. Never unpack archive paths."""
    sources = []
    for module, digest in QT_ARCHIVES.items():
        filename = f"{module}-everywhere-src-{QT_VERSION}.tar.xz"
        base = (
            f"official_releases/QtForPython/pyside6/PySide6-{QT_VERSION}-src"
            if module == "pyside-setup"
            else f"archive/qt/6.11/{QT_VERSION}/submodules"
        )
        url = f"https://download.qt.io/{base}/{filename}"
        archive = _fetch(url, CACHE / "qt-sources" / filename, digest)
        sources.append(f"{digest}  {url}")
        with (
            tarfile.open(archive, "r|xz") as files,
            (folder / f"{module}.txt").open("wb") as output,
        ):
            for entry in files:
                name = entry.name.rsplit("/", 1)[-1]
                if not entry.isfile() or not (
                    "LICENSES" in entry.name.split("/")
                    or re.search(r"licen[cs]e|copyright|copying|notice", name, re.I)
                    or name in {"qt_attribution.json", "PSF-3.7.0.txt", "bufferprocs_py37.h"}
                ):
                    continue
                with files.extractfile(entry) as source:
                    text = source.read()
                # Ignore test images and compiled examples whose names mention licenses.
                if b"\0" in text:
                    continue
                if module == "qtbase" and name in {
                    "GPL-3.0-only.txt",
                    "LGPL-3.0-only.txt",
                    "CC0-1.0.txt",
                }:
                    (folder / name).write_bytes(text)
                output.write(f"\n\n=== {entry.name} ===\n\n".encode())
                output.write(text)
    (folder / "qt-sources.sha256").write_text("\n".join(sources) + "\n", "utf-8")
    for name in ("GPL-3.0-only.txt", "LGPL-3.0-only.txt", "CC0-1.0.txt"):
        if not (folder / name).is_file():
            raise ValueError(f"Missing Qt license: {name}")


def _python_notices(folder: Path) -> list[dict]:
    paths = [Path(sysconfig.get_path("stdlib")), Path(sys.base_prefix)]
    license_file = next(
        (p / f for p in paths for f in ("LICENSE.txt", "LICENSE") if (p / f).is_file()), None
    )
    if not license_file:
        raise ValueError("The Python distribution must include its LICENSE.txt")
    shutil.copyfile(license_file, folder / "python.txt")
    result = [
        _component("CPython", platform.python_version(), "Python-2.0", "application"),
        _component("Qt", QT_VERSION, "LGPL-3.0-only"),
    ]
    pins = []
    for file in ("requirements-runtime.txt", "desktop/requirements.txt", "requirements-build.txt"):
        for line in (ROOT / file).read_text("utf-8").splitlines():
            if not line.strip() or line.startswith(("#", "-r ")):
                continue
            req = Requirement(line)
            if req.marker and not req.marker.evaluate():
                continue
            if file == "requirements-build.txt" and req.name not in {"pyinstaller", "packaging"}:
                if req.name != "setuptools" or not (folder.parent / "setuptools").is_dir():
                    continue
            pins.append(req)

    with (folder / "python-packages.txt").open("wb") as output:
        for req in pins:
            name = canonicalize_name(req.name)
            package = distribution(name)
            if str(req.specifier) != f"=={package.version}":
                raise ValueError(f"Expected {req}, found {package.version}")
            license_name = (
                package.metadata.get("License-Expression")
                or package.metadata.get("License")
                or {"jaraco-classes": "MIT", "pywin32-ctypes": "BSD-3-Clause"}.get(name)
            )
            if not license_name:
                raise ValueError(f"Review license metadata for {name}")
            if name in {"pyside6-essentials", "shiboken6"}:
                if package.version != QT_VERSION:
                    raise ValueError("Update Qt source hashes and notices for this version")
                license_name = "LGPL-3.0-only"
            else:
                texts = [
                    path
                    for path in package.files or []
                    if path.parts[0].endswith(".dist-info")
                    and re.match("license|licence|copying|notice|authors", path.name, re.I)
                ]
                if not texts:
                    raise ValueError(f"Missing Python license: {name}")
                for text in sorted(texts):
                    output.write(f"\n\n=== {text} ===\n\n".encode())
                    output.write(package.locate_file(text).read_bytes())
            result.append(
                _component(
                    name,
                    package.version,
                    license_name,
                    purl=f"pkg:pypi/{name}@{package.version}",
                )
            )
    return result


def _npm_notices(bridge: Path, folder: Path) -> list[dict]:
    lock = json.loads((bridge / "package-lock.json").read_bytes())
    packages, review = [], []
    with (folder / "npm.txt").open("wb") as output:
        for relative, pin in sorted(lock["packages"].items()):
            if not relative or pin.get("dev"):
                continue
            package = bridge / relative
            if not package.resolve().is_relative_to((bridge / "node_modules").resolve()):
                raise ValueError("Unexpected npm path")
            if pin.get("optional") and not package.exists():
                continue
            meta = json.loads((package / "package.json").read_bytes())
            name, version, declared = meta["name"], meta["version"], pin["license"]
            if (name, version, meta.get("license")) != (
                relative.rsplit("node_modules/", 1)[1],
                pin["version"],
                declared,
            ):
                raise ValueError(f"npm metadata differs from lock: {relative}")
            spec = f"{name}@{version}"
            packages.append(
                _component(
                    name,
                    version,
                    declared,
                    purl=f"pkg:npm/{quote(name)}@{version}",
                    **{"bom-ref": relative},
                )
            )
            author = meta.get("author", "")
            if isinstance(author, dict):
                author = author.get("name", "")
            output.write(f"\n\n=== {spec} · {declared} · {author} ===\n\n".encode())
            texts = [
                file
                for file in sorted(package.iterdir())
                if re.match("license|licence|copying|notice|copyright|unlicense", file.name, re.I)
                and file.is_file()
                and not file.is_symlink()
            ]
            if texts:
                for source in texts:
                    output.write(source.read_bytes() + b"\n")
                continue
            readme = package / "README.md"
            content = readme.read_bytes() if readme.is_file() else b""
            if b"Permission is hereby granted" in content and b"Copyright" in content:
                output.write(content[content.index(b"Copyright") :])
                continue
            if declared == "MIT":
                text = (ROOT / "LICENSE").read_bytes()
                output.write(text[text.index(b"Permission is hereby granted") :])
                review.append(f"{spec} · MIT declared, author from package.json, no separate text")
            elif declared == "CC0-1.0":
                output.write((folder / "CC0-1.0.txt").read_bytes())
            elif declared == "BSD" and name == "vec3":
                issue = f"{spec} · BSD variant and text missing. Confirm before redistribution."
                review.append(issue)
                output.write(issue.encode())
            else:
                raise ValueError(f"Review missing npm license: {spec}")
    (folder / "REVIEW.txt").write_text("\n".join(review) + "\n", "utf-8")
    return packages


# A relocated Conda build may no longer have its package cache. Only fetch texts
# for the actual matching packages, never guess an equivalent release.
NATIVE_LICENSES = {
    ("liblzma", "5.8.5"): (
        "tukaani-project/xz/v5.8.5/COPYING.0BSD",
        "0b01625d853911cd0e2e088dcfb743261034a091bb379246cb25a14cc4c74bf1",
    ),
    ("libzlib", "1.3.2"): (
        "madler/zlib/v1.3.2/LICENSE",
        "e32ff4e00d9d94930537635291da39e7e612703334bf6fde8c7f1686fe8a45a2",
    ),
    ("libexpat", "2.11.0"): (
        "libexpat/libexpat/R_2_11_0/expat/COPYING",
        "31b15de82aa19a845156169a17a5488bf597e561b2c318d159ed583139b25e87",
    ),
    ("openssl", "3.6.5"): (
        "openssl/openssl/openssl-3.6.5/LICENSE.txt",
        "7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a",
    ),
    ("libffi", "3.7.0"): (
        "libffi/libffi/v3.7.0/LICENSE",
        "17b64dc60f3b6897a60f971e288b973f655c2edcdf08b25f3c3dd5549857881c",
    ),
    ("bzip2", "1.0.8"): (
        "libarchive/bzip2/bzip2-1.0.8/LICENSE",
        "c6dbbf828498be844a89eaa3b84adbab3199e342eb5cb2ed2f0d4ba7ec0f38a3",
    ),
}


def _native_notices(root: Path, folder: Path) -> list[dict]:
    """Identify libraries supplied by a Conda-based build host, if present."""
    base = Path(sys.base_prefix)
    binaries = root.parent / "Frameworks" if root.name == "Resources" else root
    result = []
    for path in sorted((base / "conda-meta").glob("*.json")):
        package = json.loads(path.read_bytes())
        if not any(
            entry.endswith((".dylib", ".dll")) and (binaries / Path(entry).name).is_file()
            for entry in package.get("files", [])
        ):
            continue
        name, version = package["name"], package["version"]
        if name in {"python", "libpython"}:
            continue
        if name == "readline":
            raise ValueError("Exclude the unused console module readline from the GUI build")
        build = f"{name}-{version}-{package['build']}"
        caches = [base.parent.parent / "pkgs" / build, base / "pkgs" / build]
        if source := package.get("link", {}).get("source"):
            caches.append(Path(source))
        texts = []
        for cache in caches:
            texts = [f for f in (cache / "info/licenses").rglob("*") if f.is_file()]
            if texts:
                break
        if not texts and (name, version) in NATIVE_LICENSES:
            remote, digest = NATIVE_LICENSES[name, version]
            target = CACHE / "licenses" / f"{name}-{version}.txt"
            texts = [_fetch(f"https://raw.githubusercontent.com/{remote}", target, digest)]
        if not texts:
            raise ValueError(f"Restore the build package cache for license files of {build}")
        (folder / f"native-{name}.txt").write_bytes(
            b"\n\n".join(f.read_bytes() for f in sorted(texts))
        )
        result.append(_component(name, version, package["license"]))
    return result


def _runtime_components(root: Path) -> list[dict]:
    notices = root / "licenses"
    for name in ("node.txt", "llama.txt", "fabric-api.txt"):
        if not (notices / name).read_bytes().strip():
            raise ValueError(f"Missing staged license text: {name}")
    tag = json.loads((root / "runtime-manifest.json").read_bytes())["tag"]
    result = [
        _component("Node.js", NODE_VERSION, "MIT and bundled notices", "application"),
        _component("llama.cpp", tag, "MIT", "application"),
    ]
    libs = root / "client-mod/build/libs"
    for pattern, expected in (
        ("minecompanion-client-*.jar", "minecompanion_client"),
        (f"fabric-api-{FABRIC_VERSION}.jar", "fabric-api"),
    ):
        (jar,) = libs.glob(pattern)
        with ZipFile(jar) as files:
            metadata = json.loads(files.read("fabric.mod.json"))
        if metadata["id"] != expected:
            raise ValueError(f"Unexpected Mod: {jar.name}")
        result.append(
            _component(
                expected,
                metadata["version"],
                metadata["license"],
                hashes=[
                    {"alg": "SHA-256", "content": hashlib.sha256(jar.read_bytes()).hexdigest()}
                ],
            )
        )
    model = json.loads((root / "models/manifest.json").read_bytes())
    result.append(
        _component(
            model["repo"],
            model["revision"],
            model["license"],
            "machine-learning-model",
            scope="optional",
            hashes=[{"alg": "SHA-256", "content": model["sha256"]}],
            description=f"Separate download only: {model['filename']}",
        )
    )
    return result


def _llama_notices(folder: Path) -> None:
    """Include the vendors' actual text omitted from upstream binary bundles."""
    tag = json.loads((folder.parent / "runtime-manifest.json").read_bytes())["tag"]
    if tag != "b13065":
        raise ValueError("Review the third-party licenses in the new llama.cpp release")
    source = _fetch(
        "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/"
        "5bc3f57a4c96b5dc1e3537404643a969db190c2e",
        CACHE / "licenses" / f"llama-{tag}.tar.gz",
        "05f2e487780e4b02027eabe80ab4bb834ed482c989555ddfaf072868a83a96e5",
    )
    with (
        tarfile.open(source, "r|gz") as files,
        (folder / "llama-vendors.txt").open("wb") as output,
    ):
        for file in files:
            if file.isfile() and file.name.rsplit("/", 1)[-1].startswith("LICENSE"):
                output.write(f"\n\n=== {file.name} ===\n\n".encode())
                with files.extractfile(file) as stream:
                    shutil.copyfileobj(stream, output)


def generate(root: Path) -> None:
    """Run on the staged app before signing, with the exact build interpreter."""
    folder = root / "licenses"
    folder.mkdir(exist_ok=True)
    for file in ("LICENSE", "docs/THIRD_PARTY_NOTICES.md", "docs/DISTRIBUTION_LICENSES.md"):
        shutil.copyfile(ROOT / file, folder / Path(file).name)
    _qt_notices(folder)
    _llama_notices(folder)
    components = (
        _python_notices(folder)
        + _npm_notices(root / "bridge", folder)
        + _runtime_components(root)
        + _native_notices(root, folder)
    )
    project = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]
    product = _component("MineCompanion", project["version"], "MIT", "application")
    bom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {"component": product},
        "components": components,
    }
    (root / "sbom.json").write_text(json.dumps(bom, indent=2) + "\n", "utf-8")
    rows = ["Name\tVersion\tLicense\tScope"]
    for entry in (product, *components):
        license_name = entry["licenses"][0]["license"]["name"]
        rows.append(
            f"{entry['name']}\t{entry['version']}\t{license_name}\t{entry.get('scope', 'required')}"
        )
    (folder / "inventory.tsv").write_text("\n".join(rows) + "\n", "utf-8")
