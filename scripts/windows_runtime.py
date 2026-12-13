"""Verify the Windows onedir build and stage only audited, app-local release CRT files."""

import hashlib
import json
import platform
import re
from importlib.metadata import distribution
from pathlib import Path

from scripts.stage_runtime import _verify_machine

# Unmodified MSVC DLLs in the official shiboken6 6.11.1 cp310-abi3 wheels.
# Never search %PATH% or copy files from System32. In particular, the ARM64
# wheel also contains an unused 32-bit vccorlib140.dll.
CRT = {
    "Windows-ARM64": {
        "msvcp140.dll": "b0d3d681980def2663b60c6faf706fc578fc2696f69f261c1e096fa099e72589",
        "msvcp140_1.dll": "0532e8d775994c3cb4f6c52085300e252071a93375472962cc4001dc7143e771",
        "msvcp140_2.dll": "913a0830c9e6803494bd8848f3b4a2aed02321d693b1916d9dc928454f6f3848",
        "vcruntime140.dll": "518998dd6fbb0abd1e7e7cec8e97ccdb2a8fc386616b5bb30de89cd072a9cecb",
    },
    "Windows-AMD64": {
        "msvcp140.dll": "005f2324c7ff79bbe9a44992b0708abb4c871bd24bcc7a34aca5eab4439c1f4a",
        "msvcp140_1.dll": "d878d7cb27187247a3ce1adfdf1f9b7b703e4429bc55f3e95284a43e80c10151",
        "msvcp140_2.dll": "c0ab58670a2cebaad8e7ef1f57d8f684a43bdf1c39d20a032088425905802655",
        "vcruntime140.dll": "8d9c679c825c5fff298d66c41af30f35c289fc101868dfc9635547bada0daba6",
        "vcruntime140_1.dll": "e4d7ea5f4f4ff6d0c208e693853617cdef0ad71cfe5dd5c3ae16c8a6b64c18ea",
    },
}
CRT_PATTERN = re.compile(r"(msvcp|vcruntime|concrt|vccorlib|vcamp|vcomp)\d.*\.dll")
CRT_VERSION = {"Windows-AMD64": "14.44.35211.0", "Windows-ARM64": "14.41.34120.0"}


def _stage_crt(internal: Path, target: str, source: Path) -> None:
    engine = internal / "runtime/llama"
    for name, digest in CRT[target].items():
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unverified {target} CRT: {name}")
        # PyInstaller can collect a host DLL under a different case or subdirectory.
        # Synchronize every copy so load order cannot select the wrong revision.
        targets = {internal / name, *internal.rglob(name)}
        if name not in {"msvcp140_1.dll", "msvcp140_2.dll"}:
            targets.add(engine / name)
        for path in targets:
            if path.is_symlink() or not path.resolve().is_relative_to(internal.resolve()):
                raise ValueError(f"Unsafe CRT target: {path}")
            path.write_bytes(data)


def _imports(path: Path) -> set[str]:
    import pefile

    with pefile.PE(str(path), fast_load=True) as image:
        image.parse_data_directories(
            directories=[
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
            ]
        )
        return {
            entry.dll.decode("ascii").lower()
            for key in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT")
            for entry in getattr(image, key, ())
        }


def _audit(app: Path, target: str) -> None:
    internal = app / "_internal"
    required = {
        "minecompanion.exe",
        "qwindows.dll",
        "qt6widgets.dll",
        "qt6core.dll",
        "qt6gui.dll",
        "qt6svg.dll",
        "node.exe",
        "llama-server.exe",
    }
    for binary in app.rglob("*"):
        if binary.suffix.lower() not in {".exe", ".dll", ".pyd", ".node"} or not binary.is_file():
            continue
        name = binary.name.lower()
        required.discard(name)
        _verify_machine(binary, target)
        if CRT_PATTERN.fullmatch(name):
            if hashlib.sha256(binary.read_bytes()).hexdigest() != CRT[target].get(name):
                raise ValueError(f"Unaudited runtime: {binary}")
        # The windowed bootloader cannot rely on _internal before Python loads.
        # The Node and llama helpers are separate processes with their own search roots.
        location = binary.parent if binary.is_relative_to(internal / "runtime") else internal
        if binary.parent == app:
            location = app
        for dependency in _imports(binary):
            if CRT_PATTERN.fullmatch(dependency) and not (location / dependency).is_file():
                raise ValueError(f"Missing app-local {dependency} for {binary}")
    if required:
        raise ValueError(f"Missing Windows components: {sorted(required)}")


def prepare(app: Path) -> None:
    """Called on Windows after PyInstaller, resource staging and SBOM generation."""
    target = f"{platform.system()}-{platform.machine()}"
    package = distribution("shiboken6")
    if target not in CRT or package.version != "6.11.1":
        raise ValueError("Review the Windows CRT pins for the target and Shiboken version")
    internal = app / "_internal"
    _stage_crt(internal, target, Path(package.locate_file("shiboken6")))
    _audit(app, target)
    sbom = internal / "sbom.json"
    data = json.loads(sbom.read_bytes())
    with (internal / "licenses/inventory.tsv").open("a", encoding="utf-8") as inventory:
        for name, digest in CRT[target].items():
            version = CRT_VERSION[target]
            license_name = "Microsoft Visual Studio redistribution terms"
            inventory.write(f"{name}\t{version}\t{license_name}\trequired\n")
            data["components"].append(
                {
                    "type": "library",
                    "name": name,
                    "version": version,
                    "hashes": [{"alg": "SHA-256", "content": digest}],
                    "licenses": [{"license": {"name": license_name}}],
                }
            )
    sbom.write_text(json.dumps(data, indent=2) + "\n", "utf-8")
