"""Check the relocatable arm64 bundle before signing. Never load or run its code."""

import os
import plistlib
import struct
from pathlib import Path

# Mach-O constants from Apple's mach-o/loader.h and mach/machine.h.
MAGIC = bytes.fromhex("cffaedfe")
ARM64 = 0x0100000C
MACOS_15 = 15 << 16
LOAD_DYLIB = {0x0C, 0x80000018, 0x8000001F, 0x20, 0x80000023, 0x0E}
ID_DYLIB = 0x0D
RPATH = 0x8000001C
COCOA = "Frameworks/PySide6/Qt/plugins/platforms/libqcocoa.dylib"
EXECUTABLES = (
    "MacOS/MineCompanion",
    "Frameworks/runtime/node",
    "Frameworks/runtime/llama/llama-server",
)


def _image(path: Path) -> tuple[int, int, list[str], list[str]] | None:
    """Parse the header and bounded load-command region of a thin arm64 image."""
    with path.open("rb") as stream:
        magic = stream.read(4)
        if magic != MAGIC:
            if path.suffix in {".dylib", ".so", ".node"} or magic.hex() in {
                "feedface",
                "cefaedfe",
                "feedfacf",
                "cafebabe",
                "cafebabf",
                "bebafeca",
                "bfbafeca",
            }:
                raise ValueError(f"Expected thin arm64 Mach-O: {path}")
            return None
        header = stream.read(28)
        if len(header) != 28:
            raise ValueError(f"Truncated Mach-O header: {path}")
        cpu, _, kind, count, size, _, _ = struct.unpack("<7I", header)
        if cpu != ARM64 or kind not in {2, 6, 8}:
            raise ValueError(f"Expected arm64 executable, dylib or bundle: {path}")
        if not count or count > 4096 or size > 4 * 1024**2:
            raise ValueError(f"Invalid Mach-O header: {path}")
        commands = stream.read(size)
    rpaths, loads = [], []
    offset = minimum = 0
    for _ in range(count):
        if offset + 8 > len(commands):
            raise ValueError(f"Truncated load command: {path}")
        cmd, length = struct.unpack_from("<II", commands, offset)
        if length < 8 or length % 8 or offset + length > len(commands):
            raise ValueError(f"Invalid load command: {path}")
        entry = commands[offset : offset + length]
        offset += length
        if cmd == 0x32:  # LC_BUILD_VERSION
            if length < 24 or struct.unpack_from("<I", entry, 8)[0] != 1:
                raise ValueError(f"Expected macOS platform: {path}")
            minimum = max(minimum, struct.unpack_from("<I", entry, 12)[0])
        elif cmd == 0x24 and length >= 16:  # LC_VERSION_MIN_MACOSX
            minimum = max(minimum, struct.unpack_from("<I", entry, 8)[0])
        elif cmd in LOAD_DYLIB or cmd in {RPATH, ID_DYLIB}:
            if length < 16:
                raise ValueError(f"Missing load path: {path}")
            start = struct.unpack_from("<I", entry, 8)[0]
            name, end, _ = entry[start:].partition(b"\0")
            if start < 12 or not end or not name:
                raise ValueError(f"Invalid load path: {path}")
            value = name.decode("utf-8")
            if cmd == ID_DYLIB:
                if not value.startswith("@rpath/") or ".." in Path(value).parts:
                    raise ValueError(f"Unexpected install name in {path}: {value}")
            elif cmd == RPATH:
                rpaths.append(value)
            else:
                loads.append(value)
        elif cmd == 0x27:  # LC_DYLD_ENVIRONMENT
            raise ValueError(f"Unexpected dyld environment: {path}")
    if offset != size or not minimum:
        raise ValueError(f"Missing or malformed deployment target: {path}")
    return kind, minimum, rpaths, loads


def _expand(name: str, image: Path, executable: Path, contents: Path) -> Path:
    token, _, suffix = name.partition("/")
    origins = {"@loader_path": image.parent, "@executable_path": executable.parent}
    if token in origins:
        resolved = (origins[token] / suffix).resolve()
        if resolved.is_relative_to(contents):
            return resolved
    raise ValueError(f"External or unanchored load path in {image}: {name}")


def audit_macos(app: Path) -> None:
    """Require every non-system dependency to resolve to a checked in-bundle file."""
    app = app.resolve(strict=True)
    contents = app / "Contents"
    images = {}
    for path in app.rglob("*"):
        if path.is_symlink():
            if path.readlink().is_absolute() or not path.resolve(strict=True).is_relative_to(app):
                raise ValueError(f"External or absolute symlink: {path}")
        elif path.is_file() and (image := _image(path)):
            images[path] = image

    plist = plistlib.loads((contents / "Info.plist").read_bytes())
    if plist.get("CFBundleExecutable") != "MineCompanion":
        raise ValueError("Unexpected bundle executable")
    for relative in EXECUTABLES:
        binary = contents / relative
        if binary not in images or images[binary][0] != 2 or not os.access(binary, os.X_OK):
            raise ValueError(f"Missing native executable: {relative}")
    if contents / COCOA not in images or images[contents / COCOA][0] not in {6, 8}:
        raise ValueError("Missing Qt Cocoa platform plugin")
    for path, (kind, minimum, rpaths, loads) in images.items():
        if minimum > MACOS_15:
            raise ValueError(f"Requires newer than macOS 15.0: {path}")
        executable = path if kind == 2 else contents / EXECUTABLES[0]
        directories = [_expand(name, path, executable, contents) for name in rpaths]
        for name in loads:
            # System libraries are often provided through the shared dyld cache.
            if name.startswith(("/usr/lib/", "/System/Library/")) and ".." not in Path(name).parts:
                continue
            if name.startswith("@rpath/"):
                suffix = name.removeprefix("@rpath/")
                candidates = [(directory / suffix).resolve() for directory in directories]
            else:
                candidates = [_expand(name, path, executable, contents)]
            if not any(candidate in images for candidate in candidates):
                raise ValueError(f"Unresolved dependency in {path}: {name}")
    if plist.get("LSMinimumSystemVersion") != "15.0":
        raise ValueError("LSMinimumSystemVersion must be 15.0 for the pinned PySide6 bindings")
