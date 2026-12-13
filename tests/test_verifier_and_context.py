"""Tests for deterministic ExecutionVerifier and budgeted ContextBuilder."""

from companion.context import ContextBuilder
from companion.item_goal import plan_item_goal
from companion.mcdata import load_game_data
from companion.schemas import NearbyEntity, Resource, SkillResult, State
from companion.verifier import ExecutionVerifier


def _state(*, inv=(), food=20.0, health=20.0, resources=(), entities=()):
    return State(
        connected=True,
        username="MineCompanion",
        position={"x": 0.0, "y": 64.0, "z": 0.0},
        health=health,
        food=food,
        inventory=[{"name": n, "count": c} for n, c in inv],
        players=["Steve"],
        resources=[Resource(name=n, position={"x": 2.0, "y": 64.0, "z": 0.0}) for n in resources],
        entities=[
            NearbyEntity(name=n, position={"x": 4.0, "y": 64.0, "z": 0.0}, distance=4.0, threat=t)
            for n, t in entities
        ],
    )


def test_verifier_detects_collect_success_partial_and_false_positive():
    data = load_game_data("26.1")
    verifier = ExecutionVerifier(data)
    pre = _state(inv=[("wooden_pickaxe", 1)])
    post_ok = _state(inv=[("wooden_pickaxe", 1), ("cobblestone", 3)])
    out_ok = verifier.verify(
        "collect_block",
        {"block": "stone", "count": 3},
        pre,
        post_ok,
        SkillResult(status="succeeded", message="ok"),
    )
    assert out_ok.status == "succeeded"
    assert out_ok.inventory_delta["cobblestone"] == 3

    post_partial = _state(inv=[("wooden_pickaxe", 1), ("cobblestone", 1)])
    out_partial = verifier.verify(
        "collect_block",
        {"block": "stone", "count": 3},
        pre,
        post_partial,
        SkillResult(status="succeeded", message="ok"),
    )
    assert out_partial.status == "partial"

    out_fake = verifier.verify(
        "collect_block",
        {"block": "stone", "count": 3},
        pre,
        pre,
        SkillResult(status="succeeded", message="假装采完了"),
    )
    assert out_fake.status == "failed"
    assert out_fake.failure_kind == "prerequisite_missing"

    # An unbound count in the result cannot turn existing inventory into a new gain.
    out_reported = verifier.verify(
        "collect_block",
        {"block": "stone", "count": 3},
        post_ok,
        post_ok,
        SkillResult(status="succeeded", data={"collected": 3}),
    )
    assert out_reported.status == "failed"


def test_verifier_compares_navigation_evidence_with_the_requested_block():
    verifier = ExecutionVerifier(load_game_data("26.1"))
    state = _state()
    observed = {"x": 7.5, "y": 64.0, "z": -3.5}
    result = SkillResult(status="succeeded", data={"position": observed})
    at_target = state.model_copy(update={"position": observed})
    assert (
        verifier.verify("navigate_to", {"x": 7, "y": 64, "z": -4}, state, at_target, result).status
        == "succeeded"
    )
    assert (
        verifier.verify("navigate_to", {"x": 7, "y": 64, "z": -3}, state, at_target, result).status
        == "failed"
    )


def test_verifier_craft_deliver_and_eat_evidence():
    data = load_game_data("26.1")
    verifier = ExecutionVerifier(data)

    # Craft verification
    pre = _state(inv=[("cobblestone", 3), ("stick", 2)])
    post = _state(inv=[("stone_pickaxe", 1)])
    crafted = verifier.verify(
        "craft_item", {"item": "stone_pickaxe"}, pre, post, SkillResult(status="succeeded")
    )
    assert crafted.status == "succeeded"

    # Deliver separates dropped vs confirmed received
    delivered = verifier.verify(
        "give_item",
        {"item": "stone_pickaxe", "player": "Steve", "count": 1},
        post,
        _state(),
        SkillResult(
            status="succeeded",
            data={"dropped_count": 1, "confirmed_received": False},
        ),
    )
    assert delivered.status == "succeeded"
    assert "暂未确认" in delivered.evidence

    # Eat verifies food increase
    hungry = _state(inv=[("bread", 2)], food=8.0)
    fed = _state(inv=[("bread", 1)], food=13.0)
    ate = verifier.verify(
        "eat_food", {"item": "bread"}, hungry, fed, SkillResult(status="succeeded")
    )
    assert ate.status == "succeeded"


def test_verifier_classifies_failures_and_cancellation():
    data = load_game_data("26.1")
    verifier = ExecutionVerifier(data)
    st = _state()

    cancelled = verifier.verify(
        "follow", {"player": "Steve"}, st, st, SkillResult(status="cancelled")
    )
    assert cancelled.status == "cancelled" and not cancelled.recoverable

    missing = verifier.verify(
        "craft_item",
        {"item": "stone_pickaxe"},
        st,
        st,
        SkillResult(status="failed", message="缺少工作台 crafting_table"),
    )
    assert missing.failure_kind == "prerequisite_missing" and missing.recoverable

    perm = verifier.verify(
        "follow",
        {"player": "Steve"},
        st,
        st,
        SkillResult(status="failed", message="只有授权玩家可以下达动作指令。"),
    )
    assert perm.failure_kind == "unrecoverable" and not perm.recoverable


def test_context_builder_stays_within_budget_and_prioritizes_goal_items():
    data = load_game_data("26.1")
    builder = ContextBuilder(data, max_chars=5200)
    many_inv = [(f"flower_{i}", i + 1) for i in range(25)] + [
        ("stone_pickaxe", 1),
        ("cobblestone", 3),
        ("bread", 2),
    ]
    # Replace fake flower names with valid-looking items; builder handles any dict items.
    st = _state(
        inv=many_inv,
        resources=["stone", "oak_log", "crafting_table"],
        entities=[("cow", False), ("zombie", True)],
    )
    plan = plan_item_goal(data, "stone_pickaxe", 1, {"cobblestone": 3}, ["stone", "oak_log"])
    skills = [
        {
            "name": f"skill_{i}",
            "description": "说明" * 10,
            "parameters": {"properties": {"a": {}}},
            "owner_only": True,
        }
        for i in range(6)
    ]
    msgs = builder.build_messages(
        player="Steve",
        owner=True,
        text="做一把石镐给我",
        state=st,
        skills_catalog=skills,
        memory_context=[{"player": "Steve", "text": "hi", "reply": "hello"}] * 4,
        goal_plan=plan,
        step_history=[f"step {i}: 做了某事 -> ok" for i in range(10)],
        last_critique="上次缺少木镐",
    )
    assert len(msgs) == 2
    total_chars = sum(len(m["content"]) for m in msgs)
    assert total_chars <= 5200
    assert "上次缺少木镐" in msgs[1]["content"]
    assert "stone_pickaxe" in msgs[1]["content"]


def test_food_verification_requires_the_requested_produce_or_meat():
    verifier = ExecutionVerifier(load_game_data("26.1"))
    success = SkillResult(status="succeeded", data={"collected": 2})
    for tool, args, wrong, right in [
        ("collect_block", {"block": "wheat"}, "wheat_seeds", "wheat"),
        ("hunt_food", {"target": "cow"}, "chicken", "beef"),
    ]:
        assert (
            verifier.verify(tool, args, _state(), _state(inv=[(wrong, 2)]), success).status
            == "failed"
        )
        assert (
            verifier.verify(tool, args, _state(), _state(inv=[(right, 2)]), success).status
            == "succeeded"
        )


def test_tight_context_preserves_goal_and_valid_observation_with_full_catalog():
    import json

    from companion.skills.catalog import create_registry

    messages = ContextBuilder(load_game_data(), max_chars=1500).build_messages(
        player="Steve",
        owner=True,
        text="帮我收集原木",
        state=_state(),
        skills_catalog=create_registry().catalog(),
        memory_context=[],
        last_result_json="x" * 500,
        last_critique="确认背包" * 90,
    )
    assert sum(len(msg["content"]) for msg in messages) <= 1500
    assert "帮我收集原木" in messages[1]["content"]
    assert json.loads(messages[0]["content"].split("游戏观察：")[-1])["state"]["connected"]
