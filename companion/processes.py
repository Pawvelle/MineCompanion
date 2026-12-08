"""Launch and clean up only the Node and llama.cpp processes owned by this run."""

import asyncio
import json
import os
import platform
import secrets
import shutil
import socket
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from .client import HTTPGameClient
from .config import ROOT, GameSettings, ModelSettings, Settings, api_key
from .models import APIProvider, LocalProvider, ModelClient


@asynccontextmanager
async def managed_process(*args: str, **options) -> AsyncIterator[asyncio.subprocess.Process]:
    process = await asyncio.create_subprocess_exec(*args, **options)
    try:
        yield process
    finally:
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), 5)
            except TimeoutError:
                process.kill()
                await process.wait()


async def drain(
    process: asyncio.subprocess.Process, on_device_login: Callable[[], None] | None
) -> None:
    while line := await process.stdout.readline():
        # Mineflayer's Microsoft device-flow instructions appear on the user's console.
        message = line.decode(errors="replace").rstrip()
        if on_device_login and "microsoft.com/link" in message.lower():
            on_device_login()
        print(message, file=sys.stderr, flush=True)


@asynccontextmanager
async def bridge(
    settings: GameSettings, key_env: str, *, on_device_login: Callable[[], None] | None = None
) -> AsyncIterator[HTTPGameClient]:
    node = shutil.which("node")
    if not node or not (ROOT / "bridge/node_modules/mineflayer").is_dir():
        raise ValueError("请激活 Conda 环境并运行 python scripts/setup.py")
    check = await asyncio.create_subprocess_exec(
        node,
        "--version",
        stdout=asyncio.subprocess.PIPE,
    )
    out, _ = await check.communicate()
    if not out.startswith(b"v22."):
        raise ValueError("Mineflayer Bridge 需要 Node.js 22，请激活 minecompanion 环境")
    token = secrets.token_urlsafe(32)
    profile = ROOT / ".local/microsoft"
    profile.mkdir(parents=True, exist_ok=True)
    game = settings.model_dump()
    game["profiles_folder"] = str(profile)
    env = child_env(key_env)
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
    return {
        key: value
        for key, value in os.environ.items()
        if key not in {key_env, "MINECOMPANION_API_KEY"}
    }


def runtime_path(model: ModelSettings) -> Path:
    if model.llama_server:
        return (ROOT / model.llama_server).resolve()
    server = "llama-server.exe" if platform.system() == "Windows" else "llama-server"
    bundled = sorted((ROOT / "runtime").rglob(server))
    if bundled:
        return bundled[0]
    on_path = shutil.which(server)
    if on_path:
        return Path(on_path)
    raise ValueError("找不到 llama-server，请运行 python scripts/setup.py --local")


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
        raise ValueError("本地模型加载超时，请查看 .local/llama.log") from exc
    raise ValueError("llama-server 提前退出，请查看 .local/llama.log")


@asynccontextmanager
async def local_provider(settings: ModelSettings) -> AsyncIterator[ModelClient]:
    path = (ROOT / settings.model_path).resolve()
    if not path.is_file():
        raise ValueError(
            "找不到本地模型。请运行 python scripts/setup.py --local，"
            "或显式选择 --provider api 并设置 API 配置"
        )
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
    ]
    logs = ROOT / ".local"
    logs.mkdir(exist_ok=True)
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
    key = api_key(settings)
    if not (settings.base_url and settings.model and key):
        raise ValueError("在线模式需要 model.base_url、model.model 和 API Key")
    try:
        url = httpx.URL(settings.base_url)
    except httpx.InvalidURL:
        raise ValueError("model.base_url 不是有效的 API 地址") from None
    if url.scheme not in {"https", "http"} or not url.host or url.userinfo:
        raise ValueError("model.base_url 必须是 HTTP(S) API 地址")
    async with httpx.AsyncClient(
        base_url=str(url).rstrip("/") + "/", headers={"Authorization": f"Bearer {key}"}
    ) as http:
        yield APIProvider(http, settings.model, **inference_settings(settings))
