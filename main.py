"""Start the MineCompanion agent, a game connection probe, or a deterministic demo."""

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from companion.agent import Agent
from companion.client import GameError, HTTPGameClient
from companion.config import ROOT, Settings, load_settings
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.models import ModelError
from companion.processes import bridge, model_provider
from companion.scheduler import TaskScheduler
from companion.schemas import Decision
from companion.skills.basic import basic_registry


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("play", "mock"), default="play")
    parser.add_argument("--edition", choices=("full", "lite"), default="full")
    parser.add_argument("--provider", choices=("local", "api"))
    parser.add_argument("--config", type=Path)
    parser.add_argument("--llama-server")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--version")
    parser.add_argument("--auth", choices=("microsoft", "offline"))
    parser.add_argument("--bot-username")
    parser.add_argument("--owner", dest="owner_username")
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
    overrides = {"game": game}
    if args.provider:
        overrides["provider"] = args.provider
    if args.llama_server:
        overrides["model"] = {"llama_server": args.llama_server}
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


async def wait_game(game: HTTPGameClient, timeout: float) -> None:
    last_error = None
    try:
        async with asyncio.timeout(timeout):
            while True:
                health = await game.request("GET", "/health")
                if health["connected"]:
                    return
                last_error = health.get("error")
                await asyncio.sleep(0.5)
    except TimeoutError as exc:
        suffix = f"（{last_error}）" if last_error else ""
        raise ValueError(f"等待 Minecraft 登录或生成超时{suffix}，请核对 LAN 配置及认证") from exc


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
    async with (
        model_provider(config) as model,
        bridge(config.game, config.model.api_key_env) as game,
    ):
        await wait_game(game, args.connect_timeout)
        print(f"已连接 Minecraft {(await game.state()).version}，按 Ctrl+C 退出。", flush=True)
        agent = Agent(
            game,
            model,
            basic_registry(),
            TaskScheduler(game),
            Memory(ROOT / config.memory_path),
            config.game.owner_username,
        )
        await agent.run()


def main() -> int:
    args = arguments()
    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        if args.mode == "mock":
            asyncio.run(mock_demo())
        else:
            asyncio.run(play(settings(args), args))
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, GameError, ModelError, TimeoutError) as exc:
        print(f"启动或运行失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
