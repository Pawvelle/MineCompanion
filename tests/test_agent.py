import asyncio

import pytest
from pydantic import ValidationError

from companion.agent import Agent
from companion.client import GameError
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.registry import SkillContext, SkillRegistry
from companion.scheduler import TaskScheduler
from companion.schemas import Decision
from companion.skills.basic import basic_registry


def decision(tool=None, reply="", **arguments):
    return Decision(tool=tool, reply=reply, arguments=arguments)


def build(*decisions, delay=0):
    game = MockBridge()
    model = MockModel(decisions, delay=delay)
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    return agent, game, model, scheduler


def test_schema_rejects_missing_extra_and_wrong_types():
    for value in [
        {"reply": "hi", "tool": None},
        {"reply": "hi", "tool": None, "arguments": {}, "extra": True},
        {"reply": "hi", "tool": False, "arguments": []},
    ]:
        with pytest.raises(ValidationError):
            Decision.model_validate(value)


async def test_chat_and_memory():
    agent, game, model, _ = build(decision(reply="你好，Steve！"))
    await agent.handle("Steve", "你好", 0)
    assert game.replies == ["你好，Steve！"]
    assert agent.memory.context("Steve")[0]["text"] == "你好"
    assert '"player":"Steve"' in model.prompts[0][0]["content"]


async def test_ignores_self_and_disconnected():
    agent, game, model, _ = build()
    await agent.handle(game.snapshot.username, "hello", 0)
    game.snapshot.connected = False
    await agent.handle("Steve", "hello", 0)
    assert not model.prompts and not game.replies


def test_registry_schema_and_duplicate():
    registry = basic_registry()
    follow = next(skill for skill in registry.catalog() if skill["name"] == "follow")
    assert follow["owner_only"] and follow["parameters"]["required"] == ["player"]
    with pytest.raises(ValueError):
        registry.register(registry.skills["follow"])


@pytest.mark.parametrize(
    ("tool", "params", "text"),
    [
        ("mine_diamonds", {}, "未注册"),
        ("follow", {"player": 4}, "参数无效"),
        ("follow", {"player": "Steve", "attack": True}, "参数无效"),
        ("follow", {"player": "Nobody"}, "找不到指定玩家"),
    ],
)
async def test_failed_skills_never_use_model_claims(tool, params, text):
    agent, game, model, _ = build(decision(tool, "已经完成", **params), decision(reply="成功"))
    await agent.handle("Steve", "请跟随", 0)
    assert text in game.replies[-1]
    assert "成功" not in game.replies[-1]
    assert "实际技能结果" in model.prompts[-1][-1]["content"]


async def test_permission_check():
    agent, game, _, scheduler = build(decision("follow", player="Steve"))
    await agent.handle("Visitor", "跟着我", 0)
    assert "授权玩家" in game.replies[-1] and scheduler.active is None


async def test_follow_continues_during_chat():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision(reply="当然聊。"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        action = game.snapshot.action
        assert action.status == "running"
        await agent.handle("Steve", "聊一聊", 0)
        assert game.replies == ["已开始跟随 Steve。", "当然聊。"]
        assert game.snapshot.action.id == action.id
    finally:
        await scheduler.close()


async def test_repeat_follow_does_not_duplicate():
    agent, game, _, scheduler = build(*[decision("follow", player="Steve") for _ in range(2)])
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Steve", "继续跟我", 0)
        assert len(game.actions) == 1
        assert "正在进行" in game.replies[-1]
    finally:
        await scheduler.close()


async def test_fast_stop_invalidates_inflight_model():
    agent, game, model, scheduler = build(decision("follow", player="Steve"), delay=0.03)
    pending = asyncio.create_task(agent.handle("Steve", "跟我", 0))
    async with asyncio.timeout(5):
        while not model.prompts:
            await asyncio.sleep(0)
    await agent.handle("Steve", "先别跟了，在这里等我。", 0)
    await pending
    assert scheduler.generation == 1
    assert not game.actions and len(game.replies) == 1


async def test_stop_cancels_running_and_follow_can_resume():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision("stop"),
        decision("follow", player="Steve"),
    )
    try:
        await agent.handle("Steve", "跟我", 0)
        action_id = game.snapshot.action.id
        await agent.handle("Steve", "休息一下", 0)
        assert (await game.action(action_id)).status == "cancelled"
        await agent.handle("Steve", "继续跟着我", scheduler.generation)
        assert game.snapshot.action.id != action_id
    finally:
        await scheduler.close()


async def test_state_answer_uses_live_data():
    agent, game, _, _ = build(decision("get_state", "我在地底"))
    game.snapshot.position = {"x": 5.0, "y": 123.0, "z": -11.0}
    await agent.handle("Steve", "你在哪", 0)
    assert "Y 123.0" in game.replies[-1]
    assert "地底" not in game.replies[-1]


async def test_connection_error_returns_feedback(monkeypatch):
    agent, game, _, _ = build()

    async def failed():
        raise GameError("游戏暂时不可用")

    monkeypatch.setattr(game, "state", failed)
    await agent.handle("Steve", "你好", 0)
    assert game.replies == ["我刚才没能确认这件事，可以再试一次。"]


async def test_event_loop_cancels_follow_on_disconnect():
    agent, game, _, scheduler = build(decision("follow", player="Steve"))
    game.emit("chat", player="Steve", text="跟我")
    task = asyncio.create_task(agent.run())
    try:
        async with asyncio.timeout(2):
            while game.snapshot.action is None:
                await asyncio.sleep(0.02)
            game.emit("connection", connected=False)
            while game.snapshot.action is not None:
                await asyncio.sleep(0.02)
        assert scheduler.generation == 1
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_skill_timeout_is_bounded():
    from companion.registry import Skill
    from companion.skills.basic import NoParameters

    _, game, _, scheduler = build()

    async def slow(context, parameters):
        await asyncio.sleep(30)

    registry = SkillRegistry()
    registry.register(Skill("slow", "slow", NoParameters, slow, 0.01, False, "read-only"))
    result = await registry.run("slow", {}, SkillContext(game, scheduler, "Steve", True, 0))
    assert result.status == "timed_out"


def test_memory_json_is_bounded_and_per_player(tmp_path):
    target = tmp_path / "memory.json"
    memory = Memory(target, limit=2)
    memory.remember("Steve", "hello", "hi")
    memory.remember("Alex", "inventory", "empty")
    memory.remember("Steve", "bye", "bye")
    restored = Memory(target)
    assert [item["text"] for item in restored.context("Steve")] == ["bye"]
    assert restored.context("Alex")[0]["reply"] == "empty"
    target.write_text("{", encoding="utf-8")
    assert not Memory(target).entries


async def test_model_stop_by_visitor_keeps_active_follow():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision("stop"),
    )
    try:
        await agent.handle("Steve", "跟我", 0)
        await agent.handle("Alex", "!stop", 0)
        assert "授权玩家" in game.replies[-1]
        assert game.snapshot.action and game.snapshot.action.status == "running"
    finally:
        await scheduler.close()


async def test_lost_start_response_cancels_action(monkeypatch):
    _, game, _, scheduler = build()
    submit = game.submit

    async def lost_response(*args):
        await submit(*args)
        raise GameError("无法接收响应")

    monkeypatch.setattr(game, "submit", lost_response)
    try:
        with pytest.raises(GameError, match="无法接收响应"):
            await scheduler.start("follow", {"player": "Steve"}, 30, 0, continuous=True)
        assert next(iter(game.actions.values())).status == "cancelled"
        assert scheduler.active is None and game.snapshot.action is None
    finally:
        await scheduler.close()


async def test_scheduler_auto_switches_conflicting_skill_without_asking_to_stop():
    from companion.skills.catalog import create_registry

    game = MockBridge()
    model = MockModel(
        [
            decision("follow", player="Steve"),
            decision("navigate_to", x=5, y=64, z=5),
            decision(reply="我已到达目标点。"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "跟着我", 0)
        follow_id = game.snapshot.action.id
        await agent.handle("Steve", "去看看前面那块地方", 0)
        assert (await game.action(follow_id)).status == "cancelled"
        assert "请先停止" not in game.replies[-1]
        assert any(
            a.name == "navigate_to" and a.status == "succeeded" for a in game.actions.values()
        )
    finally:
        await scheduler.close()


async def test_auto_follow_starts_respects_stop_and_resumes_after_task():
    from companion.skills.catalog import create_registry

    game = MockBridge()
    model = MockModel(
        [
            decision("navigate_to", x=4, y=64, z=4),
            decision(reply="到了。"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(
        game,
        model,
        create_registry(),
        scheduler,
        Memory(None),
        "Steve",
        auto_follow=True,
    )
    try:
        # First auto-follow tick starts following without any user command
        await agent._auto_follow_tick()
        assert scheduler.active is not None
        assert scheduler.active[1] == "follow"
        assert agent._background_follow is True

        # Explicit pause/stop keeps the companion from immediately re-following
        await agent.pause_task()
        assert agent._stay_put is True
        await agent._auto_follow_tick()
        assert scheduler.active is None

        # A new task clears _stay_put and schedules auto-follow cooldown after completion
        await agent.handle("Steve", "去 4 64 4", scheduler.generation)
        assert agent._stay_put is False
        agent._auto_follow_cooldown_until = 0.0
        await agent._auto_follow_tick()
        assert scheduler.active is not None and scheduler.active[1] == "follow"
    finally:
        await scheduler.close()
