"""Cross-platform synthetic checks and Windows-only live OS integration tests."""

import asyncio
import ctypes
import hashlib
import os
import sys
import uuid
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from companion import processes, windows
from desktop import secrets
from scripts import windows_runtime as runtime

native = pytest.mark.skipif(sys.platform != "win32", reason="requires native Windows")


def test_win64_abi_sizes():
    assert ctypes.sizeof(windows._Thread) == 28
    assert ctypes.sizeof(windows._Limits) == 64
    assert ctypes.sizeof(windows._ExtendedLimits) == 144


async def test_mock_windows_child_launch(monkeypatch):
    events = []
    mock = SimpleNamespace(pid=127, returncode=0)

    async def create(*args, **kwargs):
        assert kwargs["creationflags"] == windows.CREATE_NO_WINDOW | windows.CREATE_SUSPENDED
        assert kwargs["stdout"] == asyncio.subprocess.PIPE
        assert kwargs["stdin"] == kwargs["stderr"] == asyncio.subprocess.DEVNULL
        return mock

    @contextmanager
    def job(pid):
        assert pid == mock.pid
        try:
            events.append("assigned")
            yield
        finally:
            events.append("closed")

    monkeypatch.setattr(processes, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(processes.asyncio, "create_subprocess_exec", create)
    monkeypatch.setattr(processes, "owned_job", job)
    with pytest.raises(TimeoutError):
        async with processes.managed_process("mock.exe", stdout=asyncio.subprocess.PIPE):
            assert events == ["assigned"]
            raise TimeoutError()
    assert events == ["assigned", "closed"]


def test_mock_windows_frozen_environment(monkeypatch):
    monkeypatch.setattr(processes, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(processes, "frozen", lambda: True)
    monkeypatch.setenv("SYSTEMROOT", "W")
    monkeypatch.setenv("PATH", "unexpected")
    monkeypatch.setenv("CUSTOM_KEY", "mock secret")
    monkeypatch.setenv("NODE_OPTIONS", "--inspect")
    env = processes.child_env("custom_key")
    assert env["PATH"].endswith("System32") and "unexpected" not in env["PATH"]
    assert "CUSTOM_KEY" not in env and "NODE_OPTIONS" not in env


@pytest.mark.parametrize("architecture,code", [("AMD64", 0x8664), ("ARM64", 0xAA64)])
def test_mock_crt_staging_replaces_host_copies(tmp_path, monkeypatch, architecture, code):
    target = f"Windows-{architecture}"
    internal = tmp_path / "中文 目录/_internal"
    engine = internal / "runtime/llama"
    engine.mkdir(parents=True)
    source = tmp_path / "mock-wheel"
    source.mkdir()
    data = b"MZ".ljust(60, b"\0") + b"@\0\0\0PE\0\0" + code.to_bytes(2, "little")
    pins = {name: hashlib.sha256(data).hexdigest() for name in runtime.CRT[target]}
    monkeypatch.setitem(runtime.CRT, target, pins)
    for name in pins:
        (source / name).write_bytes(data)
    (source / "vccorlib140.dll").write_bytes(b"unsupported")
    (internal / "msvcp140.dll").write_bytes(b"host copy")
    runtime._stage_crt(internal, target, source)
    assert set(p.name for p in internal.glob("*.dll")) == set(pins)
    assert (internal / "msvcp140.dll").read_bytes() == data
    assert (engine / "vcruntime140.dll").read_bytes() == data
    assert (engine / "vcruntime140_1.dll").exists() == (architecture == "AMD64")
    for name in ("qt6core.dll", "qt6gui.dll", "qt6widgets.dll", "qt6svg.dll", "qwindows.dll"):
        (internal / name).write_bytes(data)
    (engine / "llama-server.exe").write_bytes(data)
    (internal / "runtime/node.exe").write_bytes(data)
    (internal.parent / "MineCompanion.exe").write_bytes(data)
    monkeypatch.setattr(
        runtime,
        "_imports",
        lambda path: {"msvcp140.dll"} if path.name == "llama-server.exe" else set(),
    )
    runtime._audit(internal.parent, target)
    (engine / "msvcp140.dll").unlink()
    with pytest.raises(ValueError, match="Missing app-local"):
        runtime._audit(internal.parent, target)
    (source / "msvcp140.dll").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="Unverified"):
        runtime._stage_crt(internal, target, source)


@native
async def test_real_windows_job_owns_descendants():
    assert windows.pid_alive(os.getpid())
    assert not windows.pid_alive(2**32 + os.getpid())
    script = """
import ctypes, subprocess, sys, time
assert not ctypes.windll.kernel32.GetConsoleWindow()
proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(45)"])
print(proc.pid, flush=True)
time.sleep(45)
"""
    async with asyncio.timeout(20):
        async with processes.managed_process(
            sys.executable, "-c", script, stdout=asyncio.subprocess.PIPE
        ) as parent:
            child = int(await parent.stdout.readline())
            assert windows.pid_alive(parent.pid) and windows.pid_alive(child)
        while windows.pid_alive(child):
            await asyncio.sleep(0.05)
        assert not windows.pid_alive(parent.pid)


@native
async def test_real_windows_crash_closes_job():
    script = """
import asyncio, os, sys
from companion.processes import managed_process
async def crash():
    async with managed_process(sys.executable, "-c", "import time; time.sleep(45)") as child:
        print(child.pid, flush=True)
        os._exit(7)
asyncio.run(crash())
"""
    async with asyncio.timeout(20):
        parent = await asyncio.create_subprocess_exec(
            sys.executable, "-c", script, stdout=asyncio.subprocess.PIPE
        )
        child = int(await parent.stdout.readline())
        assert await parent.wait() == 7
        while windows.pid_alive(child):
            await asyncio.sleep(0.05)


@native
def test_real_windows_test_credential_roundtrip(monkeypatch):
    # Never inspect or overwrite a user's actual service entry.
    monkeypatch.delenv("MINECOMPANION_NO_KEYRING", raising=False)
    monkeypatch.setattr(secrets, "SERVICE_NAME", f"MineCompanion-test-{uuid.uuid4().hex}")
    with secrets.temporary_memory_secrets():
        try:
            assert secrets.store_api_key("fixture", "test-only")
            assert not secrets._MEMORY_FALLBACK
            assert secrets.load_api_key("fixture") == "test-only"
        finally:
            secrets.delete_api_key("fixture")
        assert not secrets.load_api_key("fixture")


@native
def test_real_windows_crt_from_pinned_wheel(tmp_path):
    from importlib.metadata import distribution

    root = tmp_path / "内部 组件"
    (root / "runtime/llama").mkdir(parents=True)
    target = f"Windows-{runtime.platform.machine()}"
    runtime._stage_crt(root, target, distribution("shiboken6").locate_file("shiboken6"))
    for binary in root.glob("*.dll"):
        runtime._verify_machine(binary, target)
