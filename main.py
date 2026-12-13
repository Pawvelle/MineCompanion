"""Start the MineCompanion agent, a game connection probe, or a deterministic demo."""

import argparse
import asyncio
import json
import logging
import os
import secrets
import signal
import sys
from contextlib import AsyncExitStack, contextmanager
from pathlib import Path

from dotenv import load_dotenv

from companion.agent import Agent
from companion.client import GameError
from companion.client_discovery import active_client_pointer
from companion.config import ROOT, Settings, load_settings
from companion.controller import ApplicationController, wait_game
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.models import ModelError
from companion.processes import bridge
from companion.scheduler import TaskScheduler
from companion.schemas import Decision
from companion.skills.basic import basic_registry


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("play", "mock"), default="play")
    parser.add_argument("--edition", choices=("full", "lite"), default="full")
    parser.add_argument(
        "--provider",
        choices=("local", "api", "openai", "anthropic", "gemini", "deepseek", "openai_compatible"),
    )
    parser.add_argument("--config", type=Path)
    parser.add_argument("--llama-server")
    parser.add_argument("--model")
    parser.add_argument("--base-url", dest="base_url")
    parser.add_argument(
        "--cognitive-mode", choices=("lightweight", "advanced"), dest="cognitive_mode"
    )
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--version")
    parser.add_argument("--auth", choices=("microsoft", "offline"))
    parser.add_argument("--bot-username")
    parser.add_argument("--owner", dest="owner_username")
    parser.add_argument("--client-port", type=int, help="启用本地客户端接口，0 为自动分配端口")
    parser.add_argument("--no-native-chat", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--connect-timeout", type=float, default=180)
    return parser.parse_args()


def settings(args: argparse.Namespace) -> Settings:
    game = {
        key: getattr(args, key)
        for key in (
            "host",
            "port",
            "version",
            "auth",
            "bot_username",
            "owner_username",
        )
        if getattr(args, key) is not None
    }
    overrides: dict = {"game": game}
    agent_override: dict = {}
    if getattr(args, "no_native_chat", False):
        agent_override["native_chat"] = False
    if getattr(args, "cognitive_mode", None):
        agent_override["cognitive_mode"] = args.cognitive_mode
    if agent_override:
        overrides["agent"] = agent_override
    if args.provider:
        overrides["provider"] = args.provider
    model_override: dict = {}
    if args.llama_server:
        model_override["llama_server"] = args.llama_server
    if getattr(args, "model", None):
        model_override["model"] = args.model
    if getattr(args, "base_url", None):
        model_override["base_url"] = args.base_url
    if model_override:
        overrides["model"] = model_override
    config = load_settings(args.edition, args.config, overrides)
    if args.mode == "play":
        if config.game.port is None:
            if not sys.stdin.isatty():
                raise ValueError("需要 --port 指定 Minecraft LAN 端口")
            game["port"] = int(input("Minecraft LAN 端口 > "))
        if not args.probe and not config.game.owner_username:
            if not sys.stdin.isatty():
                raise ValueError("需要 --owner 指定授权玩家用户名")
            game["owner_username"] = input("授权玩家的 Minecraft 用户名 > ").strip()
        config = load_settings(args.edition, args.config, overrides)
        if not args.probe and not config.game.owner_username:
            raise ValueError("授权玩家用户名不能为空")
        if config.game.bot_username == config.game.owner_username:
            raise ValueError("机器人和授权玩家必须使用独立身份")
    return config


async def mock_demo() -> None:
    game = MockBridge()
    model = MockModel(
        [
            Decision(reply="你好，我是 MineCompanion。", tool=None, arguments={}),
            Decision(reply="", tool="follow", arguments={"player": "Steve"}),
            Decision(reply="", tool="get_state", arguments={}),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    try:
        for line in ("你好，你是谁？", "过来陪我走走。", "你现在在哪里？", "先别跟了。"):
            await agent.handle("Steve", line, scheduler.generation)
            print(f"Steve > {line}\nMineCompanion > {game.replies[-1]}")
    finally:
        await scheduler.close()


@contextmanager
def client_credentials(port: int, token: str, session: str):
    directory = ROOT / ".local"
    directory.mkdir(exist_ok=True)
    path = directory / f"client-v1-{port}.json"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as ready:
            json.dump(
                {
                    "host": "127.0.0.1",
                    "port": port,
                    "token": token,
                    "session": session,
                    "pid": os.getpid(),
                },
                ready,
            )
        yield path
    finally:
        path.unlink(missing_ok=True)


async def play(config: Settings, args: argparse.Namespace) -> None:
    if args.probe:
        async with bridge(config.game, config.model.api_key_env) as game:
            await wait_game(game, args.connect_timeout)
            state = await game.state()
            probe = {
                "state": state.model_dump(),
                "capabilities": await game.request("GET", "/capabilities"),
            }
            print(json.dumps(probe, ensure_ascii=False, indent=2))
        return
    controller = ApplicationController()
    try:
        async with AsyncExitStack() as exits:
            client_port = getattr(args, "client_port", None)
            if client_port is not None:
                if not 0 <= client_port <= 65535:
                    raise ValueError("客户端端口必须在 0 到 65535 之间。")
                from companion.client_api import serve_client

                token = secrets.token_urlsafe(32)
                port = await exits.enter_async_context(serve_client(controller, token, client_port))
                credentials = exits.enter_context(
                    client_credentials(port, token, controller.events.session)
                )
                exits.enter_context(
                    active_client_pointer(
                        port=port,
                        token=token,
                        session=controller.events.session,
                        bot_username=config.game.bot_username,
                        owner_username=config.game.owner_username,
                        provider=config.provider,
                        model=config.model.model or "",
                    )
                )
                print(f"客户端接口已启动，凭据文件 {credentials}", flush=True)
            await controller.start(config, connect_timeout=args.connect_timeout)
            status = await controller.wait_until_ready()
            if status.lifecycle == "running" and status.game:
                print(f"已连接 Minecraft {status.game.version}，按 Ctrl+C 退出。", flush=True)
                status = await controller.wait()
            if status.error:
                raise ValueError(status.error)
    finally:
        await controller.stop_agent()


def main() -> int:
    args = arguments()
    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        if args.mode == "mock":
            asyncio.run(mock_demo())
        else:
            previous = signal.signal(signal.SIGTERM, signal.default_int_handler)
            try:
                asyncio.run(play(settings(args), args))
            finally:
                signal.signal(signal.SIGTERM, previous)
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, GameError, ModelError, TimeoutError) as exc:
        print(f"启动或运行失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
