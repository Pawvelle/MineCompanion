"""Launch and clean up only the Node and llama.cpp processes owned by this run."""

import asyncio
import json
import os
import platform
import re
import secrets
import shutil
import socket
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

import httpx

from .bridge_resources import ensure_bridge
from .client import HTTPGameClient
from .config import ROOT, GameSettings, ModelSettings, Settings
from .models import LocalProvider, ModelClient
from .paths import engine_path, frozen, model_path, node_path, runtime_dir, state_dir, user_paths
from .providers import PROVIDER_KEY_ENV_VARS, async_online_model
from .windows import CREATE_NO_WINDOW, CREATE_SUSPENDED, owned_job


@asynccontextmanager
async def managed_process(*args: str, **options) -> AsyncIterator[asyncio.subprocess.Process]:
    if sys.platform == "darwin" and frozen():
        args = (str(runtime_dir() / "process-guard"), str(os.getpid()), *args)
    if sys.platform == "win32":
        options["creationflags"] = (
            options.get("creationflags", 0) | CREATE_NO_WINDOW | CREATE_SUSPENDED
        )
        for channel in ("stdin", "stdout", "stderr"):
            options.setdefault(channel, asyncio.subprocess.DEVNULL)
    process = await asyncio.create_subprocess_exec(*args, **options)
    assigned = False
    try:
        # Closing the job also releases pipes held open by descendants.
        with owned_job(process.pid) if sys.platform == "win32" else nullcontext():
            assigned = sys.platform == "win32"
            yield process
    finally:
        if process.returncode is None:
            if not assigned:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
            try:
                await asyncio.wait_for(process.wait(), 5)
            except TimeoutError:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await asyncio.wait_for(process.wait(), 3)


async def drain(
    process: asyncio.subprocess.Process, on_device_login: Callable[[str], None] | None
) -> None:
    while line := await process.stdout.readline():
        match = re.fullmatch(rb"MC_DEVICE ([A-Za-z0-9-]{6,16})", line.rstrip())
        if match and on_device_login:
            on_device_login(match[1].decode("ascii"))
        # No arbitrary Bridge output in desktop, logs or shell redirections.


@asynccontextmanager
async def bridge(
    settings: GameSettings, key_env: str, *, on_device_login: Callable[[str], None] | None = None
) -> AsyncIterator[HTTPGameClient]:
    node = node_path()
    if not node or not (ROOT / "bridge/node_modules/mineflayer").is_dir():
        raise ValueError("缺少游戏连接组件，请修复安装")
    async with managed_process(
        node, "--version", stdout=asyncio.subprocess.PIPE, env=child_env(key_env)
    ) as check:
        out, _ = await asyncio.wait_for(check.communicate(), 5)
    if not out.startswith(b"v22."):
        raise ValueError("Mineflayer Bridge 需要 Node.js 22，请修复安装")
    token = secrets.token_urlsafe(32)
    profile = state_dir() / "microsoft"
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    game = settings.model_dump()
    game["profiles_folder"] = str(profile)
    env = child_env(key_env)
    if frozen():
        from .mcdata import load_game_data

        env["MC_BRIDGE_MODULES"] = str(await asyncio.to_thread(ensure_bridge, ROOT / "bridge"))
        load_game_data.cache_clear()
    env.update({"MC_GAME": json.dumps(game), "MC_BRIDGE_TOKEN": token})
    async with managed_process(
        node,
        str(ROOT / "bridge/index.js"),
        cwd=ROOT / "bridge",
        env=env,
        stdout=asyncio.subprocess.PIPE,
    ) as proc:
        ready = await asyncio.wait_for(proc.stdout.readline(), 15)
        if not ready.startswith(b"BRIDGE_READY "):
            raise ValueError("Mineflayer Bridge 启动失败，请检查 Node 运行环境")
        port = int(ready.split()[1])
        output = asyncio.create_task(drain(proc, on_device_login))
        headers = {"Authorization": f"Bearer {token}"}
        try:
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}", headers=headers, timeout=3, trust_env=False
            ) as client:
                yield HTTPGameClient(client)
        finally:
            output.cancel()
            await asyncio.gather(output, return_exceptions=True)


def child_env(key_env: str) -> dict[str, str]:
    strip_keys = {key_env, *PROVIDER_KEY_ENV_VARS}
    if frozen():
        # Do not pass shell credentials, library overrides or developer settings
        # through to Node, llama-server or an explicitly selected external engine.
        allowed = {
            "HOME",
            "TMPDIR",
            "LANG",
            "LC_ALL",
            "LC_CTYPE",
            "TZ",
            "USER",
            "SYSTEMROOT",
            "SYSTEMDRIVE",
            "WINDIR",
            "TEMP",
            "TMP",
            "COMSPEC",
            "APPDATA",
            "LOCALAPPDATA",
            "USERPROFILE",
            "HOMEDRIVE",
            "HOMEPATH",
            "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE",
            "PROGRAMDATA",
        }
        if (
            getattr(sys, "argv", [])[1:2] == ["--smoke-test"]
            and os.environ.get("LLAMA_ARG_LOG_VERBOSITY") == "4"
        ):
            allowed.add("LLAMA_ARG_LOG_VERBOSITY")
        strip_keys.update(name for name in os.environ if name.upper() not in allowed)
    if sys.platform == "win32":
        blocked = {key.upper() for key in strip_keys}
        env = {key: value for key, value in os.environ.items() if key.upper() not in blocked}
        if frozen():
            # Helpers use absolute executable paths and app-local DLLs.
            env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32")
        return env
    return {key: value for key, value in os.environ.items() if key not in strip_keys}


def runtime_path(model: ModelSettings) -> Path:
    if model.llama_server:
        custom = Path(model.llama_server).expanduser()
        if frozen() and (not custom.is_absolute() or not custom.is_file()):
            raise ValueError("请选择有效的外部推理程序，或清空此项以使用内置引擎")
        return (ROOT / custom).resolve()
    if frozen():
        server_path = engine_path()
        if not server_path.is_file() or not os.access(server_path, os.X_OK):
            raise ValueError("内置推理引擎不可用，请修复安装")
        return server_path
    server = "llama-server.exe" if platform.system() == "Windows" else "llama-server"
    search_roots = [ROOT / "runtime"]
    if ROOT.parent.name == ".worktrees":
        search_roots.append(ROOT.parent.parent / "runtime")
    for base in search_roots:
        if base.is_dir():
            bundled = sorted(base.rglob(server))
            if bundled:
                return bundled[0]
    on_path = shutil.which(server)
    if on_path:
        return Path(on_path)
    raise ValueError("找不到 llama-server，请运行 python scripts/setup.py --local")


def _virtual_mac() -> bool:
    """Read the platform identity without depending on the sysctl executable."""
    import ctypes

    try:
        query = ctypes.CDLL(None).sysctlbyname
        query.argtypes = [
            ctypes.c_char_p,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_size_t),
            ctypes.c_void_p,
            ctypes.c_size_t,
        ]
        model = ctypes.create_string_buffer(128)
        size = ctypes.c_size_t(len(model))
        if not query(b"hw.model", model, ctypes.byref(size), None, 0):
            if model.value.startswith(b"VirtualMac"):
                return True
        guest = ctypes.c_int()
        size.value = ctypes.sizeof(guest)
        return (
            not query(b"kern.hv_vmm_present", ctypes.byref(guest), ctypes.byref(size), None, 0)
            and guest.value == 1
        )
    except (AttributeError, OSError):
        return False


def engine_options(settings: ModelSettings) -> list[str]:
    # The Apple VM graphics device does not guarantee hardware Metal compute.
    # Use the packaged CPU backend there. Physical Macs keep automatic Metal selection.
    if sys.platform == "darwin" and frozen() and not settings.llama_server and _virtual_mac():
        return ["--device", "none", "--gpu-layers", "0", "--no-op-offload", "--no-warmup"]
    return []


async def wait_ready(url: str, process: asyncio.subprocess.Process) -> None:
    try:
        async with asyncio.timeout(120), httpx.AsyncClient(timeout=2, trust_env=False) as http:
            while process.returncode is None:
                try:
                    if (await http.get(f"{url}/health")).is_success:
                        return
                except httpx.RequestError:
                    pass
                await asyncio.sleep(0.5)
    except TimeoutError as exc:
        raise ValueError("本地模型加载超时，请查看日志目录中的 llama.log") from exc
    raise ValueError("llama-server 提前退出，请查看日志目录中的 llama.log")


@asynccontextmanager
async def local_provider(settings: ModelSettings) -> AsyncIterator[ModelClient]:
    path = model_path(settings.model_path).resolve()
    if not path.is_file():
        raise ValueError("找不到本地模型。请在模型设置中下载、导入或选择在线服务。")
    from .model_store import validate_gguf

    try:
        await asyncio.to_thread(validate_gguf, path)
    except ValueError as exc:
        raise ValueError("本地模型不是兼容的 GGUF 文件，请重新选择。") from exc
    server = runtime_path(settings)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    args = [
        str(server),
        "--model",
        str(path),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--ctx-size",
        str(settings.context_length),
        "--parallel",
        "1",
        "--alias",
        "minecompanion-local",
        "--reasoning",
        "off",
        *engine_options(settings),
    ]
    logs = user_paths().logs if frozen() else state_dir()
    logs.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = secrets.token_urlsafe(32)
    env = child_env(settings.api_key_env)
    env["LLAMA_API_KEY"] = key
    headers = {"Authorization": f"Bearer {key}"}
    with (logs / "llama.log").open("wb") as log:
        async with managed_process(
            *args, cwd=server.parent, stdout=log, stderr=log, env=env
        ) as process:
            await wait_ready(url, process)
            async with httpx.AsyncClient(
                base_url=f"{url}/v1/", headers=headers, trust_env=False
            ) as http:
                yield LocalProvider(http, **inference_settings(settings))


def inference_settings(settings: ModelSettings) -> dict:
    return settings.model_dump(include={"temperature", "max_tokens", "timeout"})


@asynccontextmanager
async def model_provider(config: Settings) -> AsyncIterator[ModelClient]:
    settings = config.model
    if config.provider == "local":
        async with local_provider(settings) as model:
            yield model
        return
    async with async_online_model(config) as model:
        yield model
