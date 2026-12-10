"""Run one repeatable benchmark against an existing vanilla Minecraft test world."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from companion.agent import Agent
from companion.config import load_settings
from companion.controller import wait_game
from companion.memory import Memory
from companion.processes import bridge, model_provider
from companion.scheduler import TaskScheduler
from companion.schemas import State
from companion.skills.catalog import create_registry

_AXES = "xyz"


def cell(state: State) -> tuple[int, ...] | None:
    if state.position is None:
        return None
    return tuple(math.floor(state.position[axis]) for axis in _AXES)


def inventory(state: State) -> dict[str, int]:
    counts: dict[str, int] = {}
    for stack in state.inventory:
        name = stack["name"]
        counts[name] = counts.get(name, 0) + stack["count"]
    return counts


async def run(args: argparse.Namespace) -> dict[str, Any]:
    config = load_settings(
        "full",
        args.config,
        {
            "provider": "local",
            "game": {
                "host": "127.0.0.1",
                "port": args.port,
                "auth": "offline",
                "bot_username": args.bot,
                "owner_username": args.owner,
            },
        },
    )
    async with AsyncExitStack() as stack:
        model = await stack.enter_async_context(model_provider(config)) if args.goal else None
        game = await stack.enter_async_context(bridge(config.game, config.model.api_key_env))
        await wait_game(game, 30)
        before = await game.state()
        if args.start and cell(before) != tuple(args.start):
            raise ValueError(f"fixture starting cell differs from request: {cell(before)}")
        if args.require_empty and before.inventory:
            raise ValueError("fixture inventory must be empty")
        scheduler = TaskScheduler(game)
        start_time = time.monotonic()
        metrics: dict[str, Any] = {
            "model_calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "recoveries": 0,
        }
        try:
            if args.destination:
                target = dict(zip(_AXES, args.destination, strict=True))
                result = await scheduler.start("navigate_to", target, 30, scheduler.generation)
                status = result.status
                diagnostics: Any = result.model_dump()
            else:
                if model is None:
                    raise RuntimeError("local model was not loaded")
                agent = Agent(
                    game,
                    model,
                    create_registry(),
                    scheduler,
                    Memory(None),
                    args.owner,
                    max_steps=config.agent.max_steps,
                    context_max_chars=config.agent.context_max_chars,
                )
                await agent.react(args.owner, args.goal, True, scheduler.generation)
                plan = agent.last_plan
                if plan is None:
                    raise RuntimeError("no plan completed")
                status = plan.termination
                metrics = {
                    "model_calls": plan.model_calls,
                    "prompt_tokens": plan.prompt_tokens,
                    "completion_tokens": plan.completion_tokens,
                    "recoveries": plan.replan_count,
                }
                diagnostics = [step.summary() for step in plan.steps]
            after = await game.state()
            end_time = time.monotonic()
        finally:
            await scheduler.close()

    old, new = inventory(before), inventory(after)
    delta = {name: new.get(name, 0) - old.get(name, 0) for name in sorted(old.keys() | new.keys())}
    success = status in {"succeeded", "completed"} and after.connected
    if args.destination:
        success = success and cell(after) == tuple(args.destination)
    if args.expect_item:
        name, count = args.expect_item
        success = success and new.get(name, 0) >= int(count)
    return {
        "scenario": args.scenario,
        "version": before.version,
        "status": status,
        "success": success,
        "seconds": round(end_time - start_time, 3),
        "start": cell(before),
        "end": cell(after),
        "health_before": before.health,
        "health_after": after.health,
        "food_before": before.food,
        "food_after": after.food,
        "inventory_delta": {name: change for name, change in delta.items() if change},
        "player_interventions": 0,
        "diagnostics": diagnostics,
        **metrics,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--bot", required=True, help="dedicated test persona")
    parser.add_argument("--owner", default="BenchOwner")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--start", nargs=3, type=int)
    parser.add_argument("--require-empty", action="store_true")
    parser.add_argument("--expect-item", nargs=2, metavar=("ID", "COUNT"))
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--destination", nargs=3, type=int)
    action.add_argument("--goal")
    args = parser.parse_args()
    if args.bot.casefold() == args.owner.casefold():
        parser.error("the owner and the benchmark bot must have different identities")
    result = asyncio.run(run(args))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
