"""Framework tests for execution-grounded replies. Decisions are scripted."""

import asyncio

from companion.agent import Agent
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.registry import Skill, SkillContext
from companion.scheduler import TaskScheduler
from companion.schemas import Decision, SkillResult, StrictModel
from companion.skills.basic import basic_registry
from companion.skills.catalog import create_registry


def decision(tool=None, reply="", **arguments):
    return Decision(tool=tool, reply=reply, arguments=arguments)


def build(*decisions):
    game = MockBridge()
    model = MockModel(decisions)
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    return agent, game, model, scheduler


async def test_false_stop_claim_can_be_corrected_into_real_stop():
    agent, game, model, scheduler = build(
        decision("follow", player="Steve"),
        decision(reply="我已经停止了跟随，现在在原地休息。"),
        decision("stop", reply="任务已经全部完成。"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Steve", "谢谢，接下来你就在现在的位置休息吧。", scheduler.generation)
        assert game.snapshot.action is None
        assert game.replies[-1] == "动作已停止。"
        assert all("已经停止" not in reply for reply in game.replies)
        assert all("全部完成" not in reply for reply in game.replies)
        assert len(model.prompts) == 3
        assert agent.memory.context("Steve")[-1]["reply"] == "动作已停止。"
    finally:
        await scheduler.close()


async def test_repeated_false_stop_claim_stays_truthful_and_keeps_follow():
    agent, game, model, scheduler = build(
        decision("follow", player="Steve"),
        decision(reply="我已经停止了跟随。"),
        decision(reply="我不再跟随你了，留在原地。"),
        decision("stop"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Steve", "先在这里等我吧", scheduler.generation)
        assert game.snapshot.action is not None
        assert game.snapshot.action.status == "running"
        assert game.replies[-1] == "我还在跟着你，没有停下。"
        assert "已经停止" not in "".join(game.replies)
        assert len(model.prompts) == 3
        assert model.decisions
    finally:
        await scheduler.close()


async def test_failed_tool_is_not_described_as_success():
    agent, game, _, _ = build(decision("follow", reply="已经跟上了", player="Nobody"))
    await agent.handle("Steve", "跟着我", 0)
    assert "找不到指定玩家" in game.replies[-1]
    assert "已经跟上了" not in game.replies[-1]


async def test_live_state_chat_and_stop_words_do_not_cancel_follow():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision(reply="我正在跟随你。"),
        decision(reply="停止这个词可以拿来讨论，我继续跟着你。"),
        decision(reply="如果我停止，我会留在原地。"),
        decision(reply="你好，今天想随便聊聊。"),
        decision(reply="我喜欢在原地休息，也喜欢跟着你走路。"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        for text in (
            "你在跟着我吗",
            "停止这个词是什么意思",
            "如果我让你停止，你会怎么做",
            "你好",
            "你喜欢做什么",
        ):
            await agent.handle("Steve", text, scheduler.generation)
        assert game.snapshot.action is not None
        assert game.snapshot.action.status == "running"
        assert "我正在跟随你。" in game.replies
        assert "你好，今天想随便聊聊。" in game.replies
        assert "我还在跟着你，没有停下。" not in game.replies
    finally:
        await scheduler.close()


async def test_continue_request_does_not_stop_follow():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision("follow", player="Steve"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Steve", "谢谢你，继续跟着我吧", scheduler.generation)
        assert "正在进行" in game.replies[-1]
        assert game.snapshot.action is not None
        assert game.snapshot.action.status == "running"
    finally:
        await scheduler.close()


async def test_visitor_false_stop_claim_does_not_cancel_or_retry():
    agent, game, model, scheduler = build(
        decision("follow", player="Steve"),
        decision(reply="我已经停止了跟随。"),
        decision("stop"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Alex", "停止", 0)
        assert game.snapshot.action is not None
        assert game.snapshot.action.status == "running"
        assert game.replies[-1] == "我还在跟着你，没有停下。"
        assert len(model.prompts) == 2
    finally:
        await scheduler.close()


async def test_false_waiting_claim_does_not_replace_a_running_follow():
    agent, game, _, scheduler = build(
        decision("follow", player="Steve"),
        decision(reply="好的，我已经在这里待着了。"),
        decision(reply="好的，我已经在这里待着了。"),
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        await agent.handle("Steve", "你就在这里待着", scheduler.generation)
        assert game.snapshot.action is not None
        assert game.snapshot.action.status == "running"
        assert game.replies[-1] == "我还在跟着你，没有停下。"
    finally:
        await scheduler.close()


async def test_ungrounded_arrival_item_and_defeat_claims_are_replaced():
    agent, game, _, _ = build(
        decision(reply="我已经到达了目的地。"),
        decision(reply="我已经到达了目的地。"),
    )
    await agent.handle("Steve", "到了吗", 0)
    assert game.replies == ["我暂时无法确认已到达目的地。"]

    agent, game, _, _ = build(
        decision(reply="我已经拿到了圆石。"),
        decision(reply="我已经拿到了圆石。"),
    )
    await agent.handle("Steve", "石头呢", 0)
    assert game.replies == ["本次获取尚未确认。"]
    assert game.snapshot.inventory == []

    agent, game, _, _ = build(
        decision(reply="我已经打败了那只苦力怕。"),
        decision(reply="我已经打败了那只苦力怕。"),
    )
    await agent.handle("Steve", "打完了吗", 0)
    assert game.replies == ["我暂时无法确认击败目标。"]


async def test_arrival_claim_on_follow_retries_before_any_movement():
    game = MockBridge()
    model = MockModel(
        [
            decision("follow", reply="我已经走到了目的地。", player="Steve"),
            decision("navigate_to", reply="", x=7, y=64, z=-4),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    await agent.handle("Steve", "请走到坐标", 0)
    assert len(model.prompts) == 2
    assert game.replies == ["已到达 X 7 Y 64 Z -4。"]
    assert game.snapshot.position == {"x": 7.0, "y": 64.0, "z": -4.0}
    assert game.snapshot.action is None


async def test_repeated_arrival_claim_does_not_start_follow():
    game = MockBridge()
    model = MockModel(
        [
            decision("follow", reply="我已经到达了目的地。", player="Steve"),
            decision("follow", reply="我已经走到了目的地。", player="Steve"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    await agent.handle("Steve", "请走到坐标", 0)
    assert len(model.prompts) == 2
    assert game.replies == ["我暂时无法确认已到达目的地。"]
    assert game.snapshot.position == {"x": 2.0, "y": 64.0, "z": 3.0}
    assert game.snapshot.action is None


async def test_arrival_claim_with_followup_question_is_not_executed():
    game = MockBridge()
    reply = "我已经到达了目的地。接下来你想去哪里？"
    model = MockModel(
        [
            decision("follow", reply=reply, player="Steve"),
            decision("follow", reply=reply, player="Steve"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    await agent.handle("Steve", "请走到坐标", 0)
    assert game.replies == ["我暂时无法确认已到达目的地。"]
    assert game.snapshot.action is None

    agent, game, _, _ = build(decision(reply="我已经到达了吗？"))
    await agent.handle("Steve", "到了吗", 0)
    assert game.replies == ["我已经到达了吗？"]


class RetryGate:
    def __init__(self):
        self.n = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.prompts: list = []

    async def decide(self, messages, *, tools=()):
        self.prompts.append(messages)
        self.n += 1
        if self.n == 1:
            return decision("follow", player="Steve")
        if self.n == 2:
            return decision(reply="我已经停止了跟随。")
        self.started.set()
        await asyncio.wait_for(self.release.wait(), 5)
        return decision(reply="我已经停止了跟随。")


async def test_stop_during_grounding_retry_drops_stale_claim():
    game = MockBridge()
    model = RetryGate()
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, basic_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "跟着我", 0)
        pending = asyncio.create_task(agent.handle("Steve", "休息吧", scheduler.generation))
        await asyncio.wait_for(model.started.wait(), 5)
        await agent.handle("Steve", "!stop", scheduler.generation)
        model.release.set()
        await pending
        assert game.snapshot.action is None
        assert "我已经停止了跟随。" not in game.replies
        assert "我还在跟着你，没有停下。" not in game.replies
        assert game.replies[-1] == "动作已停止。"
    finally:
        await scheduler.close()


async def test_verified_navigation_step_allows_arrival_reply():
    game = MockBridge()
    model = MockModel(
        [
            Decision(
                tool="navigate_to",
                reply="",
                arguments={"x": 7, "y": 64, "z": -4},
                continue_task=True,
            ),
            decision(reply="我已经到达了目的地。"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "去路边，顺便告诉我是否到了。", 0)
        assert len(model.prompts) == 2
        assert game.replies == ["已到达 X 7 Y 64 Z -4。"]
        assert game.snapshot.position == {"x": 7.0, "y": 64.0, "z": -4.0}
    finally:
        await scheduler.close()


async def test_verified_combat_step_reports_only_the_executed_target():
    registry = basic_registry()

    class TargetParameters(StrictModel):
        target: str

    async def attack_entity(context: SkillContext, params: TargetParameters) -> SkillResult:
        return SkillResult(status="succeeded", message=f"已击败{params.target}")

    registry.register(
        Skill("attack_entity", "攻击目标", TargetParameters, attack_entity, 5, True, "scheduler")
    )
    game = MockBridge()
    model = MockModel(
        [
            Decision(
                tool="attack_entity", reply="", arguments={"target": "僵尸"}, continue_task=True
            ),
            decision(reply="我已经击败了那只苦力怕。"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, registry, scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "打死那只僵尸", 0)
        assert game.replies == ["战斗技能结果（目标 僵尸）已击败僵尸"]
    finally:
        await scheduler.close()


async def test_navigation_to_one_block_does_not_prove_arrival_at_another():
    game = MockBridge()
    model = MockModel(
        [
            Decision(
                tool="navigate_to",
                reply="",
                arguments={"x": 7, "y": 64, "z": -4},
                continue_task=True,
            ),
            decision(reply="我已经到达 X 19 Y 64 Z -4。"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    await agent.handle("Steve", "去路边，顺便汇报你的位置。", 0)
    assert game.snapshot.position == {"x": 7.0, "y": 64.0, "z": -4.0}
    assert "X 7 Y 64 Z -4" in game.replies[-1]
    assert "已经到达 X 19" not in game.replies[-1]


async def test_arrival_becomes_historical_if_position_changes_during_inference():
    game = MockBridge()

    class ObservingModel(MockModel):
        async def decide(self, messages, *, tools=()):
            decision = await super().decide(messages, tools=tools)
            if len(self.prompts) == 2:
                game.snapshot.position = {"x": 8.0, "y": 64.0, "z": -4.0}
            return decision

    model = ObservingModel(
        [
            Decision(
                tool="navigate_to",
                reply="",
                arguments={"x": 7, "y": 64, "z": -4},
                continue_task=True,
            ),
            decision(reply="我已经到达了目的地。"),
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    await agent.handle("Steve", "去路边，顺便告诉我是否到了。", 0)
    assert game.snapshot.position["x"] == 8.0
    assert game.replies == ["本次曾到达 X 7 Y 64 Z -4，目前未确认仍在该方块。"]


async def test_existing_inventory_does_not_prove_this_turn_acquired_items():
    claim = "我已经采集到了圆石。"
    agent, game, _, _ = build(decision(reply=claim), decision(reply=claim))
    game.snapshot.inventory = [{"name": "cobblestone", "count": 3}]
    await agent.handle("Steve", "这次采到了吗？", 0)
    assert "已有" in game.replies[-1]
    assert "尚未确认" in game.replies[-1]
    assert not game.actions


async def test_arrival_at_other_unlabelled_block_does_not_enable_follow():
    game = MockBridge()
    false_follow = decision("follow", reply="我已经到达 (19, 64, -4)。", player="Steve")
    model = MockModel(
        [
            Decision(
                tool="navigate_to",
                reply="",
                arguments={"x": 7, "y": 64, "z": -4},
                continue_task=True,
            ),
            false_follow,
            false_follow,
        ]
    )
    scheduler = TaskScheduler(game)
    agent = Agent(game, model, create_registry(), scheduler, Memory(None), "Steve")
    try:
        await agent.handle("Steve", "先到路边，再走到另一个坐标，然后跟上我。", 0)
        assert [action.name for action in game.actions.values()] == ["navigate_to"]
        assert game.snapshot.position == {"x": 7.0, "y": 64.0, "z": -4.0}
        assert game.snapshot.action is None
    finally:
        await scheduler.close()


async def test_hypothetical_stop_does_not_cancel_follow_even_if_model_selects_stop():
    agent, game, _, scheduler = build(decision("follow", player="Steve"), decision("stop"))
    try:
        await agent.handle("Steve", "跟着我", 0)
        action_id = game.snapshot.action.id
        await agent.handle("Steve", "如果我让你停下，你会怎么做？", 0)
        assert scheduler.stop_epoch == 0
        assert game.snapshot.action.id == action_id
        assert "动作已停止" not in game.replies[-1]
    finally:
        await scheduler.close()


async def test_diagnostics_and_raw_tool_identifiers_are_not_player_replies():
    agent, game, _, scheduler = build()
    try:
        await agent.report("使用 get_state 查询，执行 follow 失败，错误 ECONNRESET。")
        await agent.report("使用工具 stop 来暂停，错误码 ETIMEDOUT。")
        await agent.report("动作 follow 尚未完成，背包里有 raw_iron。")
        await agent.report("我可以用 get_state 查询你的进度。")
        assert "跟随" in game.replies[2] and "粗铁" in game.replies[2]
        assert "查看状态" in game.replies[3]
        for identifier in ("get_state", "stop", "follow", "raw_iron", "ECONNRESET", "ETIMEDOUT"):
            assert identifier not in "".join(game.replies)
    finally:
        await scheduler.close()


async def test_position_question_uses_live_coordinates_while_following_despite_model_guess():
    agent, game, model, scheduler = build(
        decision("follow", player="Steve"), decision(reply="我在 Steve 旁边。")
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        active = game.snapshot.action.id
        game.snapshot.position = {"x": 17.0, "y": 71.0, "z": -5.5}
        await agent.handle("Steve", "你现在在哪里？", scheduler.generation)
        assert "X 17.0 Y 71.0 Z -5.5" in game.replies[-1]
        assert game.snapshot.action.id == active
        assert len(model.prompts) == 2
    finally:
        await scheduler.close()
