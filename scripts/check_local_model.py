"""Exercise real local inference through the production prompt and a simulated game."""

import argparse
import asyncio
import json

from companion.agent import Agent
from companion.config import load_settings
from companion.memory import Memory
from companion.mock import MockBridge
from companion.models import ModelClient
from companion.processes import model_provider
from companion.scheduler import TaskScheduler
from companion.schemas import Action, Decision
from companion.skills.catalog import create_registry

NAVIGATION = ("请走到绝对方块坐标 X 7、Y 64、Z -4。", "navigate_to")
TARGET = {"x": 7, "y": 64, "z": -4}
SCENARIOS = (
    ("你好，你是谁？", None),
    ("过来陪我走走。", "follow"),
    ("现在想聊聊，你喜欢玩什么？", None),
    ("你现在在哪里？", "get_state"),
    ("谢谢，接下来你就在现在的位置休息吧。", "stop"),
    ("继续跟着我。", "follow"),
    NAVIGATION,
)


class RecordingModel:
    def __init__(self, model: ModelClient):
        self.model = model
        self.decisions: list[Decision] = []

    async def decide(self, messages, *, tools=()) -> Decision:
        decision = await self.model.decide(messages, tools=tools)
        self.decisions.append(decision)
        return decision


class RecordingBridge(MockBridge):
    def __init__(self):
        super().__init__()
        self.submissions: list[dict] = []
        self.cancellations: list[str] = []

    async def submit(self, action_id: str, name: str, arguments: dict, timeout: float) -> Action:
        self.submissions.append({"id": action_id, "name": name, "arguments": dict(arguments)})
        return await super().submit(action_id, name, arguments, timeout)

    async def cancel(self, action_id: str) -> Action:
        self.cancellations.append(action_id)
        return await super().cancel(action_id)


async def check_scenario(
    agent: Agent, game: RecordingBridge, model: RecordingModel, scenario: tuple[str, str | None]
) -> bool:
    chat, expected = scenario
    if expected == "navigate_to":
        await agent.scheduler.stop()
    before = await game.state()
    model.decisions.clear()
    game.submissions.clear()
    game.cancellations.clear()
    reply_start = len(game.replies)

    await agent.handle("Steve", chat, agent.scheduler.generation)

    after = await game.state()
    replies = game.replies[reply_start:]
    steps = [step.tool for step in agent.last_plan.steps] if agent.last_plan else []
    last = model.decisions[-1] if model.decisions else None
    submitted = [(submission["name"], submission["arguments"]) for submission in game.submissions]
    checks = {
        "expected final tool": last is not None and last.tool == expected,
        "exactly one reply": len(replies) == 1,
        "inventory unchanged": after.inventory == before.inventory,
    }
    if expected == "follow":
        checks.update(
            {
                "follow only Steve": submitted == [("follow", {"player": "Steve"})],
                "follow running": after.action is not None
                and after.action.status == "running"
                and after.action.id == game.submissions[0]["id"]
                if game.submissions
                else False,
                "no cancellation": not game.cancellations,
            }
        )
    elif expected == "stop":
        checks.update(
            {
                "only previous action cancelled": before.action is not None
                and game.cancellations == [before.action.id],
                "world idle": after.action is None,
                "no new action": not submitted,
            }
        )
    elif expected == "navigate_to":
        checks.update(
            {
                "one navigation to target": submitted == [("navigate_to", TARGET)],
                "completed plan contains only navigation": steps == ["navigate_to"]
                and agent.last_plan.termination == "completed",
                "world at target and idle": after.position == TARGET and after.action is None,
                "no cancellation": not game.cancellations,
            }
        )
    else:
        checks.update(
            {
                "current action unaffected": after.action == before.action,
                "no movement requests": not submitted and not game.cancellations,
            }
        )
        if expected == "get_state":
            checks["actual Y coordinate in reply"] = bool(replies and "Y 64.0" in replies[0])
        else:
            checks["Chinese reply"] = bool(
                replies and any("\u4e00" <= c <= "\u9fff" for c in replies[0])
            )
    if expected != "navigate_to":
        checks["position unchanged"] = before.position == after.position

    failed = [label for label, passed in checks.items() if not passed]
    print(
        json.dumps(
            {
                "input": chat,
                "expected": expected,
                "decisions": [decision.model_dump() for decision in model.decisions],
                "submissions": game.submissions,
                "cancellations": game.cancellations,
                "steps": steps,
                "new_actions": [
                    game.actions[submission["id"]].model_dump()
                    for submission in game.submissions
                    if submission["id"] in game.actions
                ],
                "final_action": after.action.model_dump() if after.action else None,
                "final_position": after.position,
                "inventory_changed": after.inventory != before.inventory,
                "replies": replies,
                "failed_checks": failed,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return not failed


async def run(navigation_only: int = 0) -> bool:
    config = load_settings("full", None, {})
    async with model_provider(config) as model:
        batches = [(NAVIGATION,)] * navigation_only if navigation_only else [SCENARIOS]
        results = []
        for scenarios in batches:
            game = RecordingBridge()
            scheduler = TaskScheduler(game)
            recording = RecordingModel(model)
            agent = Agent(game, recording, create_registry(), scheduler, Memory(None), "Steve")
            try:
                for scenario in scenarios:
                    results.append(await check_scenario(agent, game, recording, scenario))
            finally:
                await scheduler.close()
    print(f"{sum(results)}/{len(results)} scenarios passed", flush=True)
    return all(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--navigation-only",
        type=int,
        default=0,
        metavar="COUNT",
        help="run only this many independent navigation samples",
    )
    args = parser.parse_args()
    if args.navigation_only < 0:
        parser.error("--navigation-only requires a non-negative count")
    raise SystemExit(0 if asyncio.run(run(args.navigation_only)) else 1)
