"""Audit native Windows payloads. Let Microsoft supply the external release CRT."""

import hashlib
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
CRT_PATTERN = re.compile(
    r"(?:msvcp|msvcr|vcruntime|concrt|vccorlib|vcamp|vcomp|vccor|vcruntime_threads)"
    r"\d[\w.-]*\.dll",
    re.IGNORECASE,
)
EXCLUDED = re.compile(
    r"(?:(?:msvcrt[d]?|ucrtbase[d]?|api-ms-win-crt-[\w.-]+|opengl32sw)\.dll"
    r"|vc[_-]?redist[\w.-]*\.(?:exe|msi))",
    re.IGNORECASE,
)
# Direct targets of Microsoft's https://aka.ms/vc14/vc_redist.{x64,arm64}.exe.
# Record complete unmodified installer hashes, never ship or extract the installers.
REDIST_VERSION = "14.52.37025.0"
REDIST_HASHES = {
    "x64": "7aca0477c32519e54d888102ecf02495c8c05f83d61858a73bf75958ddc29835",
    "arm64": "d7396db95be3a5f0bc93e02bd915c856081dd5fed9f231a7065f26c57f60adac",
}


def redist_url(arch: str) -> str:
    return (
        "https://download.visualstudio.microsoft.com/download/pr/"
        f"abe25094-a33b-4d5d-8ada-f9e2e1bdd7a0/{REDIST_HASHES[arch].upper()}/VC_redist.{arch}.exe"
    )


def redist_component() -> dict:
    arch = {"AMD64": "x64", "ARM64": "arm64"}[platform.machine().upper()]
    return {
        "type": "application",
        "name": f"Microsoft Visual C++ Redistributable ({arch})",
        "version": REDIST_VERSION,
        "description": (
            "External prerequisite. This is the direct Microsoft download for missing "
            "runtimes. A compatible system installation can be reused."
        ),
        "hashes": [{"alg": "SHA-256", "content": REDIST_HASHES[arch]}],
        "externalReferences": [{"type": "distribution", "url": redist_url(arch)}],
        "licenses": [{"license": {"name": "Microsoft Visual C++ Redistributable terms"}}],
    }


def _verify_wheel(target: str, source: Path) -> None:
    # Detect changes to the dependency baseline even though no CRT is copied.
    for name, digest in CRT[target].items():
        path = source / name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unverified {target} CRT: {name}")
        _verify_machine(path, target)


def _excluded(path: Path) -> bool:
    return bool(CRT_PATTERN.fullmatch(path.name) or EXCLUDED.fullmatch(path.name))


def reject_bundled_crt(app: Path) -> None:
    for path in app.rglob("*"):
        if _excluded(path):
            raise ValueError(f"Forbidden app-local runtime or optional renderer: {path}")


def _remove_collected(app: Path) -> None:
    if app.is_symlink() or app.is_junction() or not (app / "_internal").is_dir():
        raise ValueError("Expected an ordinary onedir staging directory")
    for path in app.rglob("*"):
        if not _excluded(path):
            continue
        if (
            path.is_symlink()
            or not path.is_file()
            or not path.resolve().is_relative_to(app.resolve())
        ):
            raise ValueError(f"Unsafe CRT target: {path}")
        path.unlink()
    reject_bundled_crt(app)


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
    reject_bundled_crt(app)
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
        for dependency in _imports(binary):
            if not CRT_PATTERN.fullmatch(dependency):
                continue
            if binary.parent == app:
                raise ValueError(f"Bootloader requires unexpected CRT: {dependency}")
            if dependency not in CRT[target]:
                raise ValueError(f"Unreviewed CRT import: {dependency} in {binary.name}")
    if required:
        raise ValueError(f"Missing Windows components: {sorted(required)}")


def prepare(app: Path) -> None:
    """Run on Windows after freezing and staging, before collecting notices."""
    target = f"Windows-{platform.machine().upper()}"
    package = distribution("shiboken6")
    if target not in CRT or package.version != "6.11.1":
        raise ValueError("Review Windows CRT imports and the Shiboken version")
    _verify_wheel(target, Path(package.locate_file("shiboken6")))
    _remove_collected(app)
    _audit(app, target)
