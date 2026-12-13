"""Generate notices and a CycloneDX inventory from the staged, native distribution."""

import base64
import hashlib
import io
import json
import os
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

from companion.bridge_resources import EXTERNAL
from scripts.stage_runtime import FABRIC_VERSION, NODE_VERSION, _fetch

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "build/distribution/downloads"
QT_VERSION = "6.11.1"
QT_ARCHIVES = {
    "qtbase": "d9594a31228aa23ad6b531719a29b45f0f3989fe6c136d45767ea179f233c1ac",
    "qtsvg": "7f3cf02f4824bf03c2c5859ea6db173bf1482a1daf24e6cdf7bc78cfa26a8a94",
    "qtimageformats": "b2bf6c6845ac175ed7f819145483ba4676f617aaa6a5012c8efee63c8bbac413",
    "qttranslations": "37c02c81206594c7bb4edca85ac93e8e55a9836b70c960fde6cb0f8623ec5677",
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
                    or entry.name.endswith("/translations/README")
                ):
                    continue
                with files.extractfile(entry) as source:
                    text = source.read()
                if name == "bufferprocs_py37.h":
                    text = text.split(b"*/", 1)[0] + b"*/\n"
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


def _qt_inventory(root: Path) -> list[str]:
    """List actual Qt modules and plugins, including platform-specific extras."""
    framework = root.parent / "Frameworks" if root.name == "Resources" else root
    files = set()
    review = []
    for location in {framework, root}:
        for entry in (location / "PySide6").rglob("*"):
            if entry.is_symlink() or entry.suffix.lower() not in {
                ".dll",
                ".framework",
                ".pyd",
                ".so",
                ".dylib",
                ".qm",
            }:
                continue
            relative = entry.relative_to(location).as_posix()
            files.add(relative)
            if entry.suffix in {".dll", ".framework"} and entry.name.startswith("Qt"):
                if not re.fullmatch(
                    r"Qt6?(?:Core|Gui|DBus|Network|Widgets|Svg|SvgWidgets|OpenGL|OpenGLWidgets)",
                    entry.stem,
                ):
                    review.append(f"Qt · Check corresponding source for {relative}")
            elif (
                entry.suffix == ".dll"
                and not entry.name.lower().startswith("q")
                and entry.name.lower() != "pyside6.abi3.dll"
            ):
                review.append(f"Qt · Check additional native library {relative}")
    (root / "licenses/qt-deployed.txt").write_text(
        "\n".join(sorted(files)) + "\n", encoding="utf-8"
    )
    return review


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


# These releases omit a separate license file. Registry gitHead and dist.integrity
# were checked against each upstream package.json and the pinned npm archive.
# The author field is a credit, not a claim of exclusive copyright ownership.
NPM_CREDITS = {
    "minecraft-data@3.119.0": (
        "PrismarineJS/node-minecraft-data",
        "1cdd2d17afbb3f03d97767611a22edb2c1ee6ff6",
        "Romain Beaumont",
    ),
    "mojangson@2.1.0": (
        "PrismarineJS/node-mojangson",
        "626a05fc0b28d10a6d607fc82e59dbc41c352d7b",
        "Romain Beaumont",
    ),
    "prismarine-biome@1.4.0": (
        "PrismarineJS/prismarine-biome",
        "57051697f91356c840f961e1bc650b4ff976576e",
        "Romain Beaumont",
    ),
    "prismarine-block@1.23.0": (
        "PrismarineJS/prismarine-block",
        "c52fba46b794429d89806bd63bb0e9de1be8f981",
        "Romain Beaumont",
    ),
    "prismarine-entity@2.6.0": (
        "PrismarineJS/prismarine-entity",
        "4f2678f704d3aaa46c1ee8045a1e92d9b48dd937",
        "Romain Beaumont",
    ),
    "prismarine-item@1.18.0": (
        "PrismarineJS/prismarine-item",
        "e734157ec9153b1f4ca5d921c9ddaa2bc8ca880b",
        "Romain Beaumont",
    ),
    "prismarine-nbt@2.8.0": (
        "prismarinejs/prismarine-nbt",
        "38e111a950f32eead3df481feadeece0cf097297",
        "roblabla",
    ),
    "vec3@0.2.0": (
        "PrismarineJS/node-vec3",
        "3d6b2dc99b78b7c6280ff13f8067bb2ccda7c4e2",
        "Andrew Kelley",
    ),
    "prismarine-recipe@1.5.0": (
        "PrismarineJS/prismarine-recipe",
        "3ef96a62b21dcf899a0c5ac28ccd430db1b494d3",
        "Romain Beaumont",
    ),
    "prismarine-windows@2.10.0": (
        "PrismarineJS/prismarine-windows",
        "173c4dbdc39622b3fbfab768277d173b81f704e6",
        "Romain Beaumont",
    ),
    "prismarine-world@3.7.0": (
        "PrismarineJS/prismarine-world",
        "66d4a32515a767bfeb2867d77ae348776467d904",
        "Will Franzen",
    ),
    "protodef-validator@1.5.0": (
        "ProtoDef-io/node-protodef-validator",
        "57d83e7230969a50a01dcba8ed72e3f9a9e3d39e",
        "Romain Beaumont",
    ),
    "tr46@0.0.3": (
        "Sebmaster/tr46.js",
        "a8009f9ce80ff5dbe71dd71e203afe4e4c878d28",
        "Sebastian Mayr",
    ),
    "uint4@0.1.2": (
        "wtfaremyinitials/uint4",
        "da875014f02b854bbea27163c3c08a26724dd8b0",
        "Will Franzen",
    ),
    "vec3@0.1.10": (
        "PrismarineJS/node-vec3",
        "0e571deb0d892d0ddc9f4612ec937ae113c343be",
        "Andrew Kelley",
    ),
}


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
            if integrity := pin.get("integrity"):
                algorithm, digest = integrity.split("-", 1)
                value = base64.b64decode(digest, validate=True)
                if algorithm != "sha512" or len(value) != 64:
                    raise ValueError(f"Unexpected npm integrity: {relative}")
                packages[-1]["hashes"] = [{"alg": "SHA-512", "content": value.hex()}]
                packages[-1]["externalReferences"] = [
                    {"type": "distribution", "url": pin["resolved"]}
                ]
            output.write(f"\n\n=== {spec} · {declared} ===\n".encode())
            if spec in NPM_CREDITS:
                repository, commit, author = NPM_CREDITS[spec]
                url = f"https://github.com/{repository}/blob/{commit}/package.json"
                packages[-1]["authors"] = [{"name": author}]
                packages[-1].setdefault("externalReferences", []).insert(
                    0, {"type": "vcs", "url": url}
                )
                output.write(f"Published author · {author}\n{url}\n\n".encode())
            else:
                author = meta.get("author", "")
                if isinstance(author, dict):
                    author = author.get("name", "")
                if author:
                    output.write(f"Published author · {author.split(' <')[0]}\n\n".encode())
            if relative in EXTERNAL and declared in ("BSD", "MIT"):
                packages[-1].update(
                    scope="required",
                    description="Direct first-use download from npm. See BRIDGE_LICENSES.md.",
                    properties=[{"name": "minecompanion:delivery", "value": "user-download"}],
                )
                if name == "minecraft-data":
                    packages[-1]["licenses"][0]["license"]["name"] = "MIT (wrapper), mixed data"
                output.write(b"External download only. See BRIDGE_LICENSES.md for terms.\n")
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
                if spec not in NPM_CREDITS:
                    review.append(f"{spec} · MIT declared. Review the new release's attribution.")
                if spec == "minecraft-data@3.119.0":
                    review.append(f"{spec} · External. MIT wrapper only. See BRIDGE_LICENSES.md.")
            elif declared == "CC0-1.0":
                output.write((folder / "CC0-1.0.txt").read_bytes())
            elif declared == "BSD" and name == "vec3":
                issue = f"{spec} · External. BSD variant unspecified. See BRIDGE_LICENSES.md."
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
            if expected == "fabric-api":
                for nested in metadata.get("jars", []):
                    raw = files.read(nested["file"])
                    with ZipFile(io.BytesIO(raw)) as component:
                        module = json.loads(component.read("fabric.mod.json"))
                        if module["license"] != "Apache-2.0" or not any(
                            name.startswith("LICENSE") for name in component.namelist()
                        ):
                            raise ValueError(f"Review Fabric module notices: {module['id']}")
                    result.append(
                        _component(
                            module["id"],
                            module["version"],
                            module["license"],
                            hashes=[{"alg": "SHA-256", "content": hashlib.sha256(raw).hexdigest()}],
                            description=f"Nested in {jar.name} at {nested['file']}",
                        )
                    )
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


# Inclusive, 1-based ranges of license comments in the hash-pinned b13065 tree.
# These authors do not all have a separate vendor LICENSE file.
LLAMA_COMMENTS = {
    "common/base64.hpp": (2, 25),
    "ggml/src/ggml-cpu/llamafile/sgemm.cpp": (1, 21),
    "vendor/cpp-httplib/httplib.h": (4, 5),
    "vendor/hash/xxhash/xxhash.c": (1, 28),
    "vendor/hash/sha1/sha1.c": (2, 4),
    "vendor/hash/sha256/sha256.c": (1, 3),
    "vendor/miniaudio/miniaudio.h": (96906, 96948),
    "vendor/sheredom/subprocess.h": (7, 30),
    "vendor/stb/stb_image.h": (7776, 7810),
}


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
    found = set()
    with (
        tarfile.open(source, "r|gz") as files,
        (folder / "llama-vendors.txt").open("wb") as output,
    ):
        for file in files:
            if not file.isfile():
                continue
            path = file.name.partition("/")[2]
            if path in LLAMA_COMMENTS:
                start, end = LLAMA_COMMENTS[path]
                data = b"".join(files.extractfile(file).readlines()[start - 1 : end])
                found.add(path)
            elif path in {
                "vendor/nlohmann/json.hpp",
                "ggml/src/ggml-cpu/ops.cpp",
                "ggml/src/ggml-metal/kernels/rope.metal",
            }:
                lines = files.extractfile(file).readlines()
                data = b"".join(
                    dict.fromkeys(
                        line
                        for line in lines
                        if line.startswith((b"// SPDX-", b"// MIT licensed. Copyright"))
                    )
                )
            elif (
                (path == "LICENSE" or path.startswith(("vendor/", "licenses/")))
                and not path.endswith(".cmake")
                and re.match(r"licen[cs]e|notice|copying", Path(path).name, re.I)
            ):
                data = files.extractfile(file).read()
            else:
                continue
            output.write(f"\n\n=== {file.name} ===\n\n".encode() + data)
    if found != LLAMA_COMMENTS.keys():
        raise ValueError("Missing embedded llama.cpp license comments")


def _portable_notices(folder: Path) -> None:
    """Read a verified python-build-standalone archive's notices at build time only."""
    if not (setting := os.getenv("MC_PYTHON_LICENSES")):
        return
    source = Path(setting)
    if not source.is_absolute() or not source.is_dir():
        raise ValueError("MC_PYTHON_LICENSES must be an absolute directory")
    metadata = json.loads((source / "PYTHON.json").read_bytes())
    if metadata["python_version"] != platform.python_version():
        raise ValueError("Portable Python notices do not match the build interpreter")
    texts = {}
    for file in sorted(source.glob("LICENSE.*.txt")):
        if file.is_symlink() or not re.fullmatch(r"LICENSE\.[\w+-]+\.txt", file.name):
            raise ValueError("Unexpected portable Python license file")
        texts[file.name] = file.read_bytes()
    required = {"LICENSE.cpython.txt"}
    rows = ["Built-in module\tStatic library\tAssociated module notices"]
    for module, variants in sorted(metadata["build_info"]["extensions"].items()):
        if module not in sys.builtin_module_names:
            continue
        for variant in variants:
            names = sorted(Path(p).name for p in variant.get("license_paths", []))
            for link in variant.get("links", []):
                if static := link.get("path_static"):
                    required.update(names)
                    rows.append(f"{module}\t{Path(static).name}\t{', '.join(names)}")
    if not required.issubset(texts) or not all(texts.values()):
        raise ValueError("Incomplete portable Python license texts")
    with (folder / "portable-python.txt").open("wb") as output:
        for name, text in texts.items():
            output.write(f"\n\n=== {name} ===\n\n".encode() + text)
    (folder / "cpython-static.tsv").write_text("\n".join(rows) + "\n", "utf-8")


def generate(root: Path) -> None:
    """Run on the staged app before signing, with the exact build interpreter."""
    folder = root / "licenses"
    folder.mkdir(exist_ok=True)
    for file in ("LICENSE", "docs/THIRD_PARTY_NOTICES.md", "docs/DISTRIBUTION_LICENSES.md"):
        shutil.copyfile(ROOT / file, folder / Path(file).name)
    for document in ("BRIDGE_LICENSES.md", "ENGINE_LICENSES.md", "WINDOWS_LICENSES.md"):
        shutil.copyfile(ROOT / "docs" / document, folder / document)
    _qt_notices(folder)
    _llama_notices(folder)
    _portable_notices(folder)
    components = (
        _python_notices(folder)
        + _npm_notices(root / "bridge", folder)
        + _runtime_components(root)
        + _native_notices(root, folder)
    )
    with (folder / "REVIEW.txt").open("a", encoding="utf-8") as review:
        for issue in _qt_inventory(root):
            review.write(issue + "\n")
        review.write("llama.cpp · Source build without web assets. See ENGINE_LICENSES.md.\n")
        if sys.platform == "win32":
            from scripts.windows_python_notices import generate as windows_python
            from scripts.windows_runtime import redist_component

            components.extend(windows_python(root))
            components.append(redist_component())
            review.write("Microsoft VC++ · System prerequisite. See WINDOWS_LICENSES.md.\n")
        elif not (folder / "portable-python.txt").exists():
            review.write("CPython · Check interpreter library notices before distribution.\n")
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
