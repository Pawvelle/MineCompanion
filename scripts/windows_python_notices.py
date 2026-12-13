"""Reconcile CPython's Windows installer SPDX with the frozen native modules."""

import json
import platform
import sys
from pathlib import Path

VERSION = "3.13.17"
SPDX = {
    "amd64": "bf9155bdb18592b967382b9698a520cbe8e02853de9de04e9851f5abd1154593",
    "arm64": "2b9f6d4eefd11a58808f738d06e9e8e80d13609a30a7b1eb3fc1028900643170",
}
RAW = "https://raw.githubusercontent.com/"
MODULES = f"python/cpython/v{VERSION}/Modules/"
DEPS = "python/cpython-source-deps/"
ACKNOWLEDGEMENTS = "952ac05720d7f1dcb63589b35eb0931b1442eb250230a4ad31198eddf0ad6abc"

# PCbuild/pythoncore.vcxproj links the first three into python313.dll.
# PCbuild/python.props selects external mpdecimal 4.0.0 over vendored 2.5.1.
LIBRARIES = {
    "zlib": ("1.3.1", "Zlib", "python313.dll"),
    "hacl-star": ("bb3d0dc8d9d15a5cd51094d5b69e70aa09005ff0", "MIT", "python313.dll"),
    "libb2": ("0.98.1", "CC0-1.0", "python313.dll"),
    "openssl": ("3.5.9", "Apache-2.0", "_ssl.pyd"),
    "expat": ("2.8.5", "MIT", "pyexpat.pyd"),
    "mpdecimal": ("4.0.0", "BSD-2-Clause", "_decimal.pyd"),
    "libffi": ("3.4.4", "MIT", "libffi-8.dll"),
    "bzip2": ("1.0.8", "bzip2 1.0.8 license", "_bz2.pyd"),
    "sqlite": ("3.50.4.0", "Public domain", "sqlite3.dll"),
    "xz": ("5.2.5", "Public domain (liblzma only)", "_lzma.pyd"),
}
TEXTS = {
    "zlib": (
        (
            DEPS + "zlib-1.3.1/LICENSE",
            "845efc77857d485d91fb3e0b884aaa929368c717ae8186b66fe1ed2495753243",
        ),
    ),
    "hacl-star": (
        (
            MODULES + "_hacl/Hacl_Hash_SHA2.c",
            "30638efb75c8b185bb09c3df6977e3f3c5d21a1e696218cf7ade6bc4d5201b31",
        ),
    ),
    "libb2": (
        (
            MODULES + "_blake2/impl/blake2.h",
            "2f6c9d0ecf70be474f2853b52394993625a32960e0a64eae147ef97a3a5c1460",
        ),
        (
            "BLAKE2/libb2/v0.98.1/COPYING",
            "6a1ee543e5282cd9061881edf462e6fdab181f328da71fc2c9a6950a80e94d01",
        ),
    ),
    "openssl": (
        (
            DEPS + "openssl-3.5.9/AUTHORS.md",
            "b9f638dfc06b59c2d3b808186c3b30f713805a5db390f5b77b1703ac58acb83e",
        ),
        (
            DEPS + "openssl-3.5.9/LICENSE.txt",
            "7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a",
        ),
    ),
    "expat": (
        (
            MODULES + "expat/COPYING",
            "31b15de82aa19a845156169a17a5488bf597e561b2c318d159ed583139b25e87",
        ),
    ),
    "mpdecimal": (
        (
            DEPS + "mpdecimal-4.0.0/COPYRIGHT.txt",
            "2713324211652ce4a60e6e21e54f9dc3004299e591b0933a352f1a89c5fb53c2",
        ),
    ),
    "libffi": (
        (
            DEPS + "libffi-3.4.4/LICENSE",
            "2c9c2acb9743e6b007b91350475308aee44691d96aa20eacef8e199988c8c388",
        ),
    ),
    "bzip2": (
        (
            DEPS + "bzip2-1.0.8/LICENSE",
            "c6dbbf828498be844a89eaa3b84adbab3199e342eb5cb2ed2f0d4ba7ec0f38a3",
        ),
    ),
    "sqlite": (
        (
            DEPS + "sqlite-3.50.4.0/sqlite3.h",
            "abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea",
        ),
    ),
    "xz": (
        (
            DEPS + "xz-5.2.5/COPYING",
            "bcb02973ef6e87ea73d331b3a80df7748407f17efdb784b61b47e0e610d3bb5c",
        ),
    ),
}


def _check_payload(root: Path, arch: str) -> set[str]:
    suffix = "-arm64" if arch == "arm64" else ""
    required = {"python313.dll", "_ssl.pyd", f"libcrypto-3{suffix}.dll", f"libssl-3{suffix}.dll"}
    binaries = {p.name.lower(): p for p in root.rglob("*") if p.suffix.lower() in {".dll", ".pyd"}}
    if missing := required - binaries.keys():
        raise ValueError(f"Missing CPython files: {sorted(missing)}")
    if "_tkinter.pyd" in binaries:
        raise ValueError("Unexpected Tcl/Tk in frozen Python")
    base = Path(sys.base_prefix)
    used = required | {file for _, _, file in LIBRARIES.values() if file in binaries}
    for name in sorted(used):
        path = binaries[name]
        source = base / name
        if not source.is_file():
            source = base / "DLLs" / name
        if not source.is_file() or source.read_bytes() != path.read_bytes():
            raise ValueError(f"Unexpected build interpreter binary: {name}")
    return used


def generate(root: Path) -> list[dict]:
    """Write notices for CPython components found in the Windows onedir payload."""
    from scripts.notices import CACHE, _component, _fetch

    arch = platform.machine().lower()
    if platform.python_version() != VERSION or arch not in SPDX:
        raise ValueError("Review Windows CPython version and architecture")
    used = _check_payload(root, arch)
    cache = CACHE / "windows-python"
    filename = f"python-{VERSION}-{arch}.exe.spdx.json"
    url = f"https://www.python.org/ftp/python/{VERSION}/{filename}"
    manifest = json.loads(_fetch(url, cache / filename, SPDX[arch]).read_bytes())
    packages = {(p["name"], p["versionInfo"]): p for p in manifest["packages"]}
    sections = [f"Windows CPython {VERSION} ({arch})\n{url}\nSee python.txt for CPython terms."]
    # The installer SPDX omits acknowledgements for incorporated code such as
    # Mersenne Twister, SipHash, dtoa, asyncio and the Unicode database.
    doc = f"{RAW}python/cpython/v{VERSION}/Doc/license.rst"
    text = _fetch(doc, cache / ACKNOWLEDGEMENTS, ACKNOWLEDGEMENTS).read_text("utf-8")
    sections.append(
        "CPython acknowledgements also cover optional modules and tests.\n"
        f"{doc}\n\n" + text[text.index("Licenses and Acknowledgements for Incorporated Software") :]
    )
    components = []
    for name, (version, license_name, file) in LIBRARIES.items():
        if file not in used:
            continue
        if (name, version) not in packages:
            raise ValueError(f"Absent from CPython SPDX: {name} {version}")
        source = packages[name, version]["downloadLocation"]
        sections.append(f"{name} {version} ({file})\n{license_name}\n{source}")
        for path, digest in TEXTS[name]:
            text = _fetch(RAW + path, cache / digest, digest).read_text("utf-8")
            if path.endswith((".c", ".h")):
                text = text[: text.index("*/") + 2]
            sections.append(f"{RAW}{path}\n{text.rstrip()}")
        components.append(
            _component(
                name,
                version,
                license_name,
                description=f"Windows CPython dependency used by {file}",
                externalReferences=[{"type": "distribution", "url": source}],
            )
        )
    folder = root / "licenses"
    folder.mkdir(exist_ok=True)
    (folder / "windows-python.txt").write_text("\n\n".join(sections) + "\n", "utf-8")
    return components
