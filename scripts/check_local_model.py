"""Exercise real local inference through the production prompt and a simulated game."""

import asyncio
import json

from companion.agent import Agent
from companion.config import load_settings
from companion.memory import Memory
from companion.mock import MockBridge
from companion.models import ModelClient
from companion.processes import model_provider
from companion.scheduler import TaskScheduler
from companion.skills.catalog import create_registry


class RecordingModel:
    def __init__(self, model: ModelClient):
        self.model = model
        self.last = None

    async def decide(self, messages, *, tools=()):
        self.last = await self.model.decide(messages, tools=tools)
        return self.last


async def run() -> None:
    config = load_settings("full", None, {})
    game = MockBridge()
    scheduler = TaskScheduler(game)
    async with model_provider(config) as model:
        recording = RecordingModel(model)
        agent = Agent(game, recording, create_registry(), scheduler, Memory(None), "Steve")
        scenarios = [
            ("你好，你是谁？", None),
            ("过来陪我走走。", "follow"),
            ("现在想聊聊，你喜欢玩什么？", None),
            ("你现在在哪里？", "get_state"),
            ("谢谢，接下来你就在现在的位置休息吧。", "stop"),
            ("继续跟着我。", "follow"),
            ("请走到绝对方块坐标 X 7、Y 64、Z -4。", "navigate_to"),
        ]
        try:
            for chat, expected in scenarios:
                if expected == "navigate_to":
                    await scheduler.stop()
                total = len(game.replies)
                recording.last = None
                await agent.handle("Steve", chat, scheduler.generation)
                actual = recording.last
                assert actual is not None and len(game.replies) == total + 1, chat
                print(
                    json.dumps(
                        {"input": chat, "decision": actual.model_dump(), "reply": game.replies[-1]},
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
                assert actual.tool == expected, chat
                if expected is None:
                    assert any("\u4e00" <= char <= "\u9fff" for char in game.replies[-1]), chat
                if expected == "follow":
                    assert actual.arguments == {"player": "Steve"}, chat
                    assert game.snapshot.action and game.snapshot.action.status == "running", chat
                if expected == "get_state":
                    assert "Y 64.0" in game.replies[-1], chat
                if expected == "stop":
                    assert game.snapshot.action is None, chat
                if expected == "navigate_to":
                    assert game.snapshot.position == {"x": 7, "y": 64, "z": -4}, chat
        finally:
            await scheduler.close()


if __name__ == "__main__":
    asyncio.run(run())
