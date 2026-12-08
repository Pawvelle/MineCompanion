"""Tests for structured Memory v2, Persona isolation, and Agent memory commands."""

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
