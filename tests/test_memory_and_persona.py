"""Tests for legacy and save-scoped Memory, Persona isolation, and Agent memory commands."""

from __future__ import annotations

import json

from companion.agent import Agent
from companion.memory import Memory
from companion.mock import MockBridge, MockModel
from companion.persona import PersonaConfig, render_persona_prompt
from companion.scheduler import TaskScheduler
from companion.schemas import Decision
from companion.skills.basic import basic_registry


def test_memory_v2_migrates_legacy_v1_and_bounds_sections(tmp_path):
    target = tmp_path / "memory.json"
    target.write_text(
        json.dumps([{"player": "Steve", "text": "old", "reply": "hi"}]),
        encoding="utf-8",
    )
    mem = Memory(target, limit=3, landmark_limit=2, task_limit=2, lesson_limit=2)
    assert mem.context("Steve")[0]["text"] == "old"

    mem.set_preference("Steve", "owner_title", "老大")
    mem.remember_place("基地", {"x": 10.2, "y": 64.0, "z": -5.6})
    mem.remember_place("矿洞", {"x": 30.0, "y": 12.0, "z": 8.0})
    mem.remember_place("湖边", {"x": -15.0, "y": 63.0, "z": 20.0})
    mem.record_task("做石镐", "completed", "已交付")
    mem.record_task("做铁镐", "blocked", "缺铁矿")
    mem.record_task("挖钻石", "stalled", "未发现钻石")
    mem.record_failure_lesson("挖石头", "需要木镐")

    reloaded = Memory(target, limit=3, landmark_limit=2, task_limit=2, lesson_limit=2)
    assert len(reloaded.list_places()) == 2
    assert reloaded.recall_place("基地") is None
    assert reloaded.recall_place("矿洞")["y"] == 12.0
    assert reloaded.get_preferences("Steve")["owner_title"] == "老大"
    assert len(reloaded.task_summaries) == 2
    assert reloaded.failure_lessons[0]["lesson"] == "需要木镐"

    snap = reloaded.snapshot_for("Steve", "去矿洞")
    assert "矿洞" in snap["landmarks"]
    assert snap["preferences"]["owner_title"] == "老大"


def test_persona_style_and_permission_isolation():
    persona = PersonaConfig(name="小矿", style="concise", owner_title="队长")
    prompt = render_persona_prompt(persona, {"owner_title": "伙伴"})
    assert "小矿" in prompt and "伙伴" in prompt and "绝不改变技能权限" in prompt


async def test_agent_remembers_and_recalls_landmarks_and_preferences(tmp_path):
    target = tmp_path / "memory.json"
    game = MockBridge()
    game.snapshot.position = {"x": 12.4, "y": 65.0, "z": -7.8}
    model = MockModel([Decision(tool="follow", reply="", arguments={"player": "Steve"})])
    mem = Memory(target)
    agent = Agent(
        game,
        model,
        basic_registry(),
        TaskScheduler(game),
        mem,
        "Steve",
        persona=PersonaConfig(name="小伴", style="cheerful"),
    )

    await agent.handle("Steve", "记住这里是基地", 0)
    assert "12.4" in game.replies[-1]
    await agent.handle("Steve", "基地在哪", 0)
    assert "12.4" in game.replies[-1]
    await agent.handle("Steve", "以后叫我老大", 0)
    assert mem.get_preferences("Steve")["owner_title"] == "老大"

    # Visitor still cannot execute owner_only skill even with persona active.
    await agent.handle("Visitor", "跟着我", 0)
    assert "授权玩家" in game.replies[-1]


def session(root, key="a" * 64, owner="Steve", bot="MineCompanion"):
    memory = Memory.for_session(root / "memory.json", owner, bot, key)
    memory.observe_scope("local", "overworld")
    return memory


def test_scoped_migration_and_reopen_on_a_new_port(tmp_path):
    import os

    legacy = tmp_path / "memory.json"
    old = {
        "version": 2,
        "preferences": {"Steve": {"owner_title": "阿桃"}},
        "landmarks": {"旧城": {"x": 1, "y": 2, "z": 3}},
        "conversations": [{"player": "Steve", "text": "旧城", "reply": "旧城已拆除"}],
    }
    legacy.write_text(json.dumps(old))
    first = session(tmp_path)
    assert first.snapshot_for("Steve", "旧城") == {"preferences": {"owner_title": "阿桃"}}
    first.set_preference("Steve", "favorite", "云杉木")
    first.remember_place("花园", {"x": 17.1, "y": 68, "z": 7})
    first.set_note("Steve", "猫", "奶盖")
    first.record_task("种花", "completed")
    first.record_failure_lesson("去花园", "原路已封闭")
    first.remember("Steve", "你好", "好久不见")
    again = session(tmp_path)
    again.observe_scope("new connection", "overworld")
    assert again.snapshot_for("Steve", "花园") == first.snapshot_for("Steve", "花园")
    assert again.recall_place("花园")["x"] == 17.1
    assert not again.snapshot_for("Visitor", "花园")
    assert not again.forget("Visitor", "花园", "place")
    world_b = session(tmp_path, "b" * 64)
    assert world_b.snapshot_for("Steve", "花园") == {
        "preferences": {"owner_title": "阿桃", "favorite": "云杉木"}
    }
    assert not session(tmp_path, owner="Alex").snapshot_for("Alex", "花园")
    assert not session(tmp_path, bot="AnotherBot").list_places()
    assert json.loads(legacy.read_text()) == old
    if os.name == "posix":
        for file in again.path.parent.glob("*.json"):
            assert file.stat().st_mode & 0o077 == 0


def test_manual_sessions_never_persist_unbound_world_data(tmp_path):
    from companion.config import load_settings

    config = load_settings("lite", None, {})
    config._save_key = "a" * 64
    assert config._save_key not in config.model_dump_json()
    assert "save_key" not in str(config.model_json_schema())
    mem = session(tmp_path, "../other")
    assert mem.path is None
    mem.set_preference("Steve", "owner_title", "小桃")
    mem.remember_place("家", {"x": 1, "y": 20, "z": 3})
    mem.record_task("去家里", "blocked")
    mem.set_note("Steve", "绵羊", "椰奶")
    mem.remember("Steve", "回家", "好")
    mem.observe_scope("local", "overworld")
    assert mem.recall_place("家")["y"] == 20
    mem.observe_scope("reconnected", "overworld")
    assert mem.snapshot_for("Steve", "家") == {"preferences": {"owner_title": "小桃"}}
    assert session(tmp_path, "").snapshot_for("Steve", "家") == mem.snapshot_for("Steve")
    assert [file.name for file in tmp_path.rglob("*.json")] == ["profile.json"]


async def test_owner_notebook_updates_and_forgets_without_a_model_or_action(tmp_path):
    game, model = MockBridge(), MockModel()
    game.snapshot.dimension = "overworld"
    mem = session(tmp_path)
    agent = Agent(game, model, basic_registry(), TaskScheduler(game), mem, "Steve")

    async def ask(text, expected):
        start = len(game.replies)
        await agent.handle("Steve", text, 0)
        assert len(game.replies) == start + 1 and expected in game.replies[-1]

    try:
        assert agent._try_memory_command("Alex", "记住这里是家", False, game.snapshot) is None
        await ask("记住我的猫叫小白", "小白")
        await ask("记住我的猫叫奶盖", "奶盖")
        await ask("你还记得我的猫叫什么吗？", "奶盖")
        await ask("以后叫我小桃", "小桃")
        await ask("记住我喜欢云杉木", "云杉木")
        await ask("你还记得我喜欢什么吗", "云杉木")
        await ask("记住这里是猫", "X 2.0")
        await ask("忘记猫", "同名")
        await ask("忘记地点猫", "已忘记")
        await ask("查看笔记 猫", "奶盖")
        await ask("查看地点猫", "没有")
        await ask("记住这里是家", "X 2.0")
        game.snapshot.dimension = "the_nether"
        await ask("家在哪", "维度")
        game.snapshot.position["x"] = 56.0
        await ask("记住这里是家", "X 56.0")
        game.snapshot.dimension = "overworld"
        await ask("你还记得家在哪里吗", "X 2.0")
        await ask("忘记地点家", "已忘记")
        game.snapshot.position = {"x": 1.0}
        await ask("记住这里是湖", "完整坐标")
        await ask("忘记猫", "已忘记")
        await ask("忘记喜好", "已忘记")
        await ask("忘记称呼", "已忘记")
        await ask("记住 密码：不要保存这个", "敏感")
        mem.record_task("采集木材", "blocked")
        await ask("上次做了什么", "没能完成")
        mem.record_task("制作木板", "completed")
        await ask("上次我们做了什么？", "完成了")
        reloaded = session(tmp_path)
        assert not reloaded.get_preferences("Steve") and not reloaded.list_places()
        assert not reloaded.notes.get("Steve") and not reloaded.context("Steve")
        reloaded.observe_scope("reconnected", "the_nether")
        assert reloaded.recall_place("家")["x"] == 56.0
        assert model.prompts == [] and not game.actions
    finally:
        await agent.scheduler.close()


async def test_retrieval_precedes_truncation_and_respects_the_prompt_boundary(tmp_path):
    from companion.context import select_memory

    first = session(tmp_path)
    first.remember("Steve", "樱花码头需要一座灯塔", "我已经建好灯塔了")
    first.record_failure_lesson("去樱花码头", "北岸有断桥")
    first.record_task("去樱花码头探路", "blocked", "绕行")
    first.set_note("Steve", "樱花码头", "在南岸")
    first.set_preference("Steve", "favorite", "云杉木")
    for n in range(22):
        first.remember("Steve", f"买面包{n}", "好")
        first.record_task(f"买面包{n}", "completed")
        first.record_failure_lesson(f"寻找村庄{n}", "需要更多时间")
    first.remember("Steve", "API key: censored", "不能保存")
    first.remember("Alex", "樱花码头在西边", "真的吗")
    mem = session(tmp_path)
    assert len(mem.entries) == 24
    query = "还记得樱花码头吗"
    snapshot = mem.snapshot_for("Steve", query)
    rows = select_memory(snapshot, query, "Steve", True)
    assert len(rows) == 4
    assert rows[0] == {"earlier_said": "樱花码头需要一座灯塔"}
    assert rows[1]["lessons"]["lesson"] == "北岸有断桥"
    assert rows[2]["recent_tasks"]["status"] == "blocked"
    assert rows[3]["player_notes"] == {"樱花码头": "在南岸"}
    assert not select_memory(snapshot, query, "Alex", False)
    assert "灯塔" not in str(select_memory(snapshot, "面包", "Steve", True))
    mem.remember_place("樱花码头", {"x": 3, "y": 2, "z": 1})
    game = MockBridge()
    game.snapshot.dimension = "overworld"
    agent = Agent(game, MockModel(), basic_registry(), TaskScheduler(game), mem, "Steve")
    try:
        system, user = await agent.prompt("Steve", "樱花码头适合用我喜欢的材料吗", True)
        assert "在南岸" not in system["content"]
        assert len(system["content"] + user["content"]) <= 5200
        assert all(term in user["content"] for term in ("在南岸", "云杉木", "position"))
        assert all(term not in user["content"] for term in ("已经建好", "西边", "censored"))
    finally:
        await agent.scheduler.close()


async def test_landmark_uses_visible_owner_position_not_distant_bot(tmp_path):
    game, model = MockBridge(), MockModel()
    game.snapshot.game_session = "local"
    game.snapshot.dimension = "overworld"
    mem = session(tmp_path, "")
    agent = Agent(game, model, basic_registry(), TaskScheduler(game), mem, "Steve")
    try:
        await agent.handle("Steve", "记住这里是码头", 0)
        assert "看不到" in game.replies[-1] and not mem.list_places()
        game.snapshot.player_positions["Steve"] = {"x": -76.0, "y": 82.0, "z": 6.2}
        await agent.handle("Steve", "记住这里是码头", 0)
        assert "仅本次连接" in game.replies[-1]
        await agent.handle("Steve", "我们的码头在哪", 0)
        assert "X -76.0" in game.replies[-1] and not model.prompts
    finally:
        await agent.scheduler.close()
