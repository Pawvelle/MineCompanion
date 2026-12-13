"""Synthetic Mach-O commands, runnable on non-Apple build hosts too."""

import os
import plistlib
import struct

import pytest

from scripts.macos_audit import ARM64, COCOA, EXECUTABLES, MACOS_15, audit_macos


def _name(cmd, name):
    offset = 12 if cmd == 0x8000001C else 24
    data = name.encode() + b"\0"
    size = (offset + len(data) + 7) & ~7
    entry = struct.pack("<III", cmd, size, offset).ljust(offset, b"\0") + data
    return entry.ljust(size, b"\0")


def _write(path, *commands, kind=6, cpu=ARM64, minimum=MACOS_15, platform=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = struct.pack("<6I", 0x32, 24, platform, minimum, 0, 0) + b"".join(commands)
    path.write_bytes(
        struct.pack("<8I", 0xFEEDFACF, cpu, 0, kind, len(commands) + 1, len(payload), 0, 0)
        + payload
    )
    path.chmod(0o755)


@pytest.fixture
def app(tmp_path):
    root = tmp_path / "测试 软件.app"
    contents = root / "Contents"
    for binary in EXECUTABLES:
        _write(contents / binary, _name(0xC, "/usr/lib/libSystem.B.dylib"), kind=2)
    _write(contents / "Frameworks/QtCore", _name(0xD, "@rpath/QtCore"))
    _write(
        contents / COCOA,
        _name(0x8000001C, "@loader_path/../../../.."),
        _name(0xC, "@rpath/QtCore"),
        _name(0x80000018, "/System/Library/Frameworks/AppKit.framework/AppKit"),
        kind=8,
    )
    (contents / "Info.plist").write_bytes(
        plistlib.dumps({"CFBundleExecutable": "MineCompanion", "LSMinimumSystemVersion": "15.0"})
    )
    return root


def test_nested_dependencies_follow_in_bundle_paths(app):
    audit_macos(app)
    (app / "Contents/Frameworks/QtCore").unlink()
    with pytest.raises(ValueError, match="Unresolved dependency"):
        audit_macos(app)


@pytest.mark.parametrize(
    "bad",
    [
        _name(0xC, "/opt/homebrew/lib/libtest.dylib"),
        _name(0x80000018, "/usr/lib/../../Users/example/libtest.dylib"),
        _name(0x8000001C, "/opt/conda/lib"),
        _name(0x8000001C, "@loader_path/../../.."),
        _name(0xD, "/Users/example/runtime/libtest.dylib"),
        _name(0xC, "libtest.dylib"),
        struct.pack("<2I", 0xC, 0),
    ],
)
def test_reject_external_or_malformed_load_commands(app, bad):
    _write(app / "Contents/Frameworks/vendor", bad)
    with pytest.raises(ValueError):
        audit_macos(app)


@pytest.mark.parametrize(
    "kwargs", [{"cpu": 0x01000007}, {"minimum": MACOS_15 + 1}, {"platform": 2}]
)
def test_wrong_cpu_deployment_target_or_platform(app, kwargs):
    _write(app / "Contents/Resources/nested/plugin.node", **kwargs)
    with pytest.raises(ValueError):
        audit_macos(app)


def test_requires_qt_platform_and_matching_plist(app):
    info = app / "Contents/Info.plist"
    plist = plistlib.loads(info.read_bytes())
    plist["LSMinimumSystemVersion"] = "14.0"
    info.write_bytes(plistlib.dumps(plist))
    with pytest.raises(ValueError, match="LSMinimumSystemVersion"):
        audit_macos(app)
    (app / "Contents" / COCOA).unlink()
    with pytest.raises(ValueError, match="Qt Cocoa"):
        audit_macos(app)


@pytest.mark.skipif(os.name == "nt", reason="Creating links may require additional privileges")
def test_reject_external_link_even_in_data(app):
    target = app.parent / "private"
    target.touch()
    (app / "Contents/Resources").symlink_to("../../private")
    with pytest.raises(ValueError, match="symlink"):
        audit_macos(app)
