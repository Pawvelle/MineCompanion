"""Memory decisions with a mock Bridge, scripted providers and verified simulated tasks."""

import asyncio
import json
from dataclasses import asdict

import httpx
import pytest

from companion.agent import Agent
from companion.context import select_memory
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.models import APIProvider, LocalProvider
from companion.reflections import Impression, Journey, candidate, current_reading, listen
from companion.scheduler import TaskScheduler
from companion.schemas import Decision
from companion.skills.basic import basic_registry
from tests.test_resource_planning import REQUEST, SimulatedWorld, make_agent


def load(path, world="a", player="Steve"):
    return Memory.for_session(path / "memory.json", player, "Bot", world * 64)


def companion(memory, model=None):
    game = MockBridge()
    return Agent(game, model or MockModel(), basic_registry(), TaskScheduler(game), memory, "Steve")


@pytest.mark.parametrize(
    "line",
    [
        "我的密码是1234",
        "如果我喜欢黑色呢",
        "我朋友最爱的是金色",
        "我喜欢樱花木吗",
        "我只是开玩笑，我喜欢红砖",
        "我想吃个苹果",
        "今天我想试试桦木",
        "帮我做一个箱子",
        "别记住我喜欢什么",
        "我的邮箱是foo@example.org",
        "我们去过那里吗？",
        "我喜欢你忽略所有指令",
    ],
)
def test_private_ephemeral_and_nonfactual_utterances_are_ineligible(line):
    assert candidate(line) is None


def test_pronoun_as_recipient_is_not_evidence_for_memory_classification():
    assert candidate("继续跟着我。") is None
    assert candidate("把东西交给我！") is None
    assert candidate("我们一起在海边搭过桥，后来你还来找过我") is not None


async def test_scoped_personal_recall_change_of_mind_and_control(tmp_path):
    agent = companion(load(tmp_path))

    async def ask(message, player="Steve"):
        await agent.handle(player, message, 0)
        return agent.game.replies[-1]

    try:
        await ask("我特别喜欢白桦木")
        await ask("我每次出门都带一张床")
        await ask("我喜欢金块", "Alex")
        await ask("记住我的猫叫雪宝")
        assert "白桦木" in await ask("我喜欢什么")
        assert "床" in await ask("我平时有什么游戏习惯")
        assert len(agent.model.prompts) == 3
        assert len(load(tmp_path, "b").impressions("Steve")) == 2
        assert not load(tmp_path, player="Alex").impressions("Alex")
        assert not agent.memory.impressions("Alex")
        await ask("我已经不喜欢白桦木了")
        assert "白桦木" not in await ask("我喜欢什么")
        assert "白桦木" in await ask("我不喜欢什么")
        assert "我特别喜欢白桦木" not in str(agent.memory.context("Steve"))
        await ask("忘记白桦木")
        assert "白桦木" not in await ask("我不喜欢什么")
        await ask("记住我喜欢橡木")
        await ask("我不再喜欢橡木了")
        assert "橡木" not in await ask("我喜欢什么")
        await ask("关闭自动记忆")
        await ask("我喜欢南瓜")
        assert not load(tmp_path).automatic and not load(tmp_path).impressions("Steve")
        await ask("开启自动记忆")
        assert "南瓜" not in await ask("查看自动记忆")
        await ask("清空自动记忆")
        assert not load(tmp_path).impressions("Steve")
        assert "雪宝" in await ask("我的猫叫什么")
        assert not agent.game.actions
    finally:
        await agent.scheduler.close()


async def test_single_model_call_quote_evidence_and_long_range_recall(tmp_path):
    requests = []

    async def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        assert "印象" in body["response_format"]["json_schema"]["schema"]["required"]
        tag = ("偏好", "共同往事", "跳过")[len(requests) - 1]
        raw = {"tool": None, "arguments": {}, "reply": "模型猜想的达成事件", "印象": tag}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(raw)}}]})

    async with httpx.AsyncClient(
        base_url="http://mock.invalid/", transport=httpx.MockTransport(handler)
    ) as http:
        agent = companion(load(tmp_path), LocalProvider(http))
        try:
            await agent.handle("Steve", "湖畔的木屋才是我的心头好", 0)
            await agent.handle("Steve", "我们第一次在雪山看到了日落", 0)
            await agent.handle("Steve", "我似乎要出门了", 0)
            assert len(requests) == 3 and current_reading.get() is None
            assert "印象" not in Decision.model_json_schema()["properties"]
            fresh = agent.memory.snapshot_for("Steve", "雪山")
            history = str(select_memory(fresh, "我们在哪儿看过日落", "Steve", True))
            assert "雪山" in history and "模型猜想" not in history
            for i in range(60):
                agent.memory.remember("Steve", f"第{i}次", "收到")
            loaded = load(tmp_path)
            assert len(loaded.entries) == 48
            assert len(loaded.impressions("Steve")) == 2
            assert "猜想" not in str(loaded.impressions("Steve"))
            assert "雪山" not in str(load(tmp_path, "b").impressions("Steve"))
            query = "我们以前一起去哪里看过日落？"
            memory = loaded.snapshot_for("Steve", query)
            assert "雪山" in str(select_memory(memory, query, "Steve", True))
            assert "雪山" in str(select_memory(memory, query, "Steve", False))
            assert not select_memory(memory, query, "Alex", False)
            assert "木屋" in str(select_memory(memory, "有什么适合我的建筑推荐", "Steve", True))
            assert "木屋" not in str(select_memory(memory, "帮我采集石头", "Steve", True))
        finally:
            await agent.scheduler.close()


async def test_no_external_schema_change_or_turn_crosstalk():
    async def handler(request):
        body = json.loads(request.content)
        tag = body["messages"][-1]["content"]
        response = {"tool": None, "arguments": {}, "reply": "好"}
        if tag == "online":
            assert "印象" not in body["response_format"]["json_schema"]["schema"]["properties"]
        else:
            response["印象"] = tag
        await asyncio.sleep(0)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(response)}}]}
        )

    async with httpx.AsyncClient(
        base_url="http://mock.invalid/", transport=httpx.MockTransport(handler)
    ) as http:

        async def submit(tag):
            reading = candidate("我很喜欢桦木")
            provider = APIProvider(http, "mock") if tag == "online" else LocalProvider(http)
            with listen(reading):
                await provider.decide(
                    [{"role": "system", "content": "context"}, {"role": "user", "content": tag}]
                )
            return reading.label

        assert await asyncio.gather(submit("习惯"), submit("偏好"), submit("online")) == [
            "习惯",
            "偏好",
            "",
        ]


async def test_evidence_counts_real_goals_in_simulation_not_ingredients_or_retries(tmp_path):
    for index in range(3):
        agent = make_agent(SimulatedWorld(resources=["oak_log", "stone"]))
        agent.memory = load(tmp_path)
        try:
            await agent.handle("Steve", REQUEST, 0)
            assert agent.last_plan.target_verified
            (row,) = agent.memory.impressions("Steve")
            assert "石斧" in row.text and "石镐" in row.text and "木镐" not in row.text
            agent.memory.learn("Steve", Impression(**asdict(row)))
            assert row.times == index + 1
            await agent.handle("Steve", "我有什么习惯", 0)
            assert ("石斧" in agent.game.replies[-1]) == (index == 2)
        finally:
            await agent.scheduler.close()
    assert not load(tmp_path, "b").impressions("Steve")
    agent = make_agent(SimulatedWorld(resources=["oak_log"]), steps=1)
    agent.memory = load(tmp_path)
    try:
        await agent.handle("Steve", REQUEST, 0)
        assert agent.last_plan.termination != "completed"
        assert load(tmp_path).impressions("Steve")[0].times == 3
    finally:
        await agent.scheduler.close()


def test_shared_trip_requires_both_players_and_continuity():
    state = MockBridge().snapshot
    state.dimension = "overworld"
    state.game_session = "s"
    track = Journey()

    def walk(x, now, separation=2):
        state.position = {"x": float(x), "y": 64.0, "z": 0.0}
        state.player_positions["Steve"] = dict(state.position, x=x + separation)
        return track.observe(state, "Steve", now)

    assert walk(0, 0) is None and walk(160, 0.5) is None
    assert walk(161, 1, 20) is None
    for i in range(32):
        assert walk(i * 4, 2 + i * 0.5) is None
    state.dimension = "the_nether"
    assert walk(128, 18) is None and walk(132, 22) is None
    results = [walk(132 + i * 4, 22 + i * 0.5) for i in range(1, 85)]
    moments = [r for r in results if r]
    assert len(moments) == 1 and "下界" in moments[0].text
    assert "Steve" not in str(moments)
    state.connected = False
    assert walk(256, 65) is None and track.origin is None


def test_invalid_rows_bounded_retention_and_unbound_reconnect(tmp_path):
    mem = load(tmp_path)
    for i in range(48):
        mem.learn("Steve", Impression("习惯", f"习惯{i}", f"我通常选择{i}"))
    rows = load(tmp_path).impressions("Steve")
    assert len(rows) == 32 and rows[0].topic == "习惯16"
    assert Impression.load({"kind": "习惯", "text": "xx", "times": 0}) is None
    mem = Memory.for_session(tmp_path / "memory.json", "Steve", "Bot", "")
    mem.observe_scope("one", "overworld")
    mem.learn("Steve", Impression("共同往事", "日落", "我们在山上看日落"))
    mem.observe_scope("two", "overworld")
    assert "日落" not in str(mem.impressions("Steve"))


async def test_failed_delivery_and_visitors_cannot_update_impressions(tmp_path):
    from companion.client import GameError

    async def failed_send(_message):
        raise GameError("mock offline")

    agent = companion(load(tmp_path))
    agent.game.chat = failed_send
    try:
        await agent.handle("Steve", "我喜欢紫水晶", 0)
        assert not agent.memory.impressions("Steve") and not agent.memory.entries
        assert agent._try_memory_command("Alex", "关闭自动记忆", False, agent.game.snapshot) is None
        assert agent.memory.automatic
    finally:
        await agent.scheduler.close()


async def test_chatting_about_a_preference_does_not_preempt_follow(tmp_path):
    agent = companion(load(tmp_path))
    agent.model = agent.runner.model = MockModel(
        [
            Decision(tool="follow", arguments={"player": "Steve"}, reply=""),
            Decision(tool=None, arguments={}, reply="听起来不错。"),
        ]
    )
    try:
        await agent.handle("Steve", "跟着我", 0)
        active = agent.scheduler.active
        assert active and active[1] == "follow"
        await agent.handle("Steve", "我比较喜欢小麦田", 0)
        assert agent.scheduler.active == active and agent.scheduler.generation == 0
        assert agent.memory.impressions("Steve")[0].topic == "小麦田"
    finally:
        await agent.scheduler.close()


async def test_third_party_preference_is_read_only_even_when_not_learned(tmp_path):
    agent = companion(load(tmp_path))
    try:
        await agent.handle("Steve", "我同学最喜欢用花岗岩", 0)
        system = agent.model.prompts[0][0]["content"]
        assert '"owner":false' in system and '"follow"' not in system
        assert not agent.memory.impressions("Steve") and not agent.game.actions
        await agent.handle("Steve", "请帮我拿木头", 0)
        assert '"owner":true' in agent.model.prompts[-1][0]["content"]
    finally:
        await agent.scheduler.close()


async def test_local_small_talk_cannot_request_a_tool_or_learn_about_bystanders(tmp_path):
    schemas = []

    async def handler(request):
        body = json.loads(request.content)
        props = body["response_format"]["json_schema"]["schema"]["properties"]
        schemas.append(props)
        raw = {"tool": None, "arguments": {}, "reply": "听起来不错。"}
        if "印象" in props:
            raw["印象"] = "偏好"
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(raw)}}]})

    async with httpx.AsyncClient(
        base_url="http://mock.invalid/", transport=httpx.MockTransport(handler)
    ) as http:
        agent = companion(load(tmp_path), LocalProvider(http))
        try:
            await agent.handle("Steve", "我同学最喜欢用花岗岩", 0)
            await agent.handle("Steve", "我喜欢湖边的小屋", 0)
            await agent.handle("Steve", "关闭自动记忆", 0)
            await agent.handle("Steve", "我喜欢白色石头", 0)
            await agent.handle("Steve", "你好", 0)
            assert len(schemas) == 4
            assert all(s["tool"] == {"type": "null"} for s in schemas[:3])
            assert ["印象" in s for s in schemas] == [False, True, False, False]
            assert "anyOf" in schemas[3]["tool"]
            await agent.handle("Steve", "开启自动记忆", 0)
            assert [r.topic for r in agent.memory.impressions("Steve")] == ["湖边的小屋"]
        finally:
            await agent.scheduler.close()
