"""Budgeted stateless prompt and observation context builder.

Combines Voyager's fixed 2-message stateless prompt window & core-item
filtering (commit 55e45a88, MIT License) with Mindcraft CE's compact
structured execution feedback and output truncation (commit 9da32467, MIT).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from typing import Any

from .item_goal import ItemGoalPlan
from .mcdata import GameData
from .schemas import State

BASE_SYSTEM_PROMPT = (
    "你是 Minecraft 陪玩伙伴 MineCompanion。用玩家的中文或英文自然交流，"
    "记住最近对话上下文，不要机械复读。"
    "根据玩家意图、实时观察、技能参数 schema 和材料情况自主决策。"
    "闲聊或回答问题时设 tool=null, arguments={} 并在 reply 自然回复；"
    '调用技能时尽量设 reply="" 并严格遵守 params 里的类型、枚举和取值范围；'
    "收到真实技能结果后继续判断，仅当任务还需更多步骤时设 continue_task=true。"
    "移动时先区分同行和独立探索。玩家邀请一起行动、要求靠近或陪伴时，"
    "直接用 follow，player 填发言者用户名，保持同行。"
    "只有独自巡视环境、侦察地形或搜寻资源时，"
    "先用 scan_surroundings 观察或直接用 explore_area"
    "（可设 category='food'/'wood'/'ore'/'any' 或省略参数自主探索，不必向玩家要方向/坐标/物品ID），"
    "遇到食物目标优先寻找浆果(sweet_berry_bush)、农作物或用 hunt_food 安全狩猎牛/猪/羊/鸡；"
    "玩家未指定采集数量时先少量尝试（1至3份），不要默认取满一组。"
    "若当前策略失败或未发现目标，请更换策略或方向再尝试，不可重复索要方向或复读上一句。"
    "玩家下达新任务或要求切换行动时，直接调用新技能切换，"
    "系统会自动安全中止旧动作，不要让玩家先说停止。"
    "观察中的 action 仍在运行时，玩家若明确要求停下、等待或休息，"
    "必须调用 stop；询问或要求继续时不要调用 stop。"
    "没有技能结果时，禁止声称已经停止、到达、获得或交付物品。"
    "回复简洁自然，不报内部物品ID、工具名或错误码。"
)

CORE_ITEM_SUFFIXES = ("_pickaxe", "_axe", "_sword", "_shovel", "_log", "_planks", "_ore", "_ingot")
CORE_ITEM_NAMES = frozenset(
    {
        "stick",
        "crafting_table",
        "furnace",
        "chest",
        "cobblestone",
        "stone",
        "coal",
        "charcoal",
        "torch",
        "raw_iron",
        "raw_gold",
        "raw_copper",
        "diamond",
        "sand",
    }
)


def _dist(a: Mapping[str, float] | None, b: Mapping[str, float] | None) -> float:
    if not a or not b:
        return 9999.0
    return math.sqrt(
        (a.get("x", 0.0) - b.get("x", 0.0)) ** 2
        + (a.get("y", 0.0) - b.get("y", 0.0)) ** 2
        + (a.get("z", 0.0) - b.get("z", 0.0)) ** 2
    )


def estimate_tokens(text: str) -> int:
    """Calibrated token estimator for mixed Chinese/English JSON prompts."""
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other = len(text) - cjk
    return math.ceil(cjk * 1.35 + other / 3.2)


def _compact_schema(parameters: Mapping[str, Any] | None) -> str:
    if not parameters:
        return ""
    props = parameters.get("properties") or {}
    required = set(parameters.get("required") or ())
    defs = parameters.get("$defs") or {}
    items: list[str] = []
    for name, spec in props.items():
        if not isinstance(spec, Mapping):
            continue
        type_desc = _describe_type(spec, defs)
        suffix = "" if name in required else "?"
        items.append(f"{name}{suffix}:{type_desc}")
    return ", ".join(items)


def _describe_type(spec: Mapping[str, Any], defs: Mapping[str, Any]) -> str:
    if "$ref" in spec:
        ref_name = str(spec["$ref"]).rsplit("/", 1)[-1]
        if ref_name in defs:
            return _describe_type(defs[ref_name], defs)
    if "anyOf" in spec:
        parts = [_describe_type(item, defs) for item in spec["anyOf"] if item.get("type") != "null"]
        return "|".join(parts) if parts else "any"
    if "enum" in spec:
        return "|".join(str(v) for v in spec["enum"])
    typ = spec.get("type", "any")
    if typ == "integer":
        typ = "int"
    elif typ == "string":
        typ = "str"
    elif typ == "boolean":
        typ = "bool"
    lo = spec.get("minimum")
    hi = spec.get("maximum")
    if lo is not None or hi is not None:
        return f"{typ}({lo if lo is not None else ''}..{hi if hi is not None else ''})"
    return str(typ)


class ContextBuilder:
    """Build compact, bounded 2-message prompts compatible with 4096-ctx local models."""

    def __init__(
        self,
        data: GameData,
        *,
        max_chars: int = 5200,
        max_tokens: int = 3200,
    ) -> None:
        self.data = data
        self.max_chars = max_chars
        self.max_tokens = max_tokens

    def compact_observation(
        self,
        state: State,
        *,
        focus_items: Sequence[str] = (),
        max_inventory: int = 16,
        max_resources: int = 8,
        max_entities: int = 6,
    ) -> dict[str, Any]:
        counts = self.data.normalize_inventory(state.inventory)
        focus_set = set(focus_items)

        def _inv_priority(pair: tuple[str, int]) -> tuple[int, int, str]:
            name, _ = pair
            in_focus = name in focus_set
            is_food = self.data.is_edible(name)
            is_core = name in CORE_ITEM_NAMES or name.endswith(CORE_ITEM_SUFFIXES)
            return (0 if in_focus else 1 if is_core else 2 if is_food else 3, -pair[1], name)

        ordered_inv = sorted(counts.items(), key=_inv_priority)
        kept_inv = [{"name": name, "count": count} for name, count in ordered_inv[:max_inventory]]

        pos = (
            {axis: round(val, 1) for axis, val in state.position.items()}
            if state.position
            else None
        )
        sorted_resources = sorted(state.resources, key=lambda r: _dist(state.position, r.position))[
            :max_resources
        ]
        sorted_entities = sorted(state.entities, key=lambda e: (0 if e.threat else 1, e.distance))[
            :max_entities
        ]

        return {
            "connected": state.connected,
            "username": state.username,
            "position": pos,
            "health": state.health,
            "food": state.food,
            "players": state.players,
            "action": state.action.model_dump() if state.action else None,
            "inventory": kept_inv,
            "inventory_truncated": len(ordered_inv) > max_inventory,
            "resources": [
                {
                    "name": item.name,
                    "position": {k: round(v, 1) for k, v in item.position.items()},
                }
                for item in sorted_resources
            ],
            "entities": [
                {
                    "name": item.name,
                    "distance": round(item.distance, 1),
                    "threat": item.threat,
                }
                for item in sorted_entities
            ],
        }

    def build_messages(
        self,
        *,
        player: str,
        owner: bool,
        text: str,
        state: State,
        skills_catalog: Sequence[Mapping[str, Any]],
        memory_context: Any,
        persona_prompt: str = "",
        goal_plan: ItemGoalPlan | None = None,
        step_history: Sequence[str] = (),
        last_result_json: str = "",
        last_critique: str = "",
        extra_note: str = "",
        allowed_tools: Sequence[str] | None = None,
    ) -> list[dict[str, str]]:
        """Assemble a strictly bounded `[system, user]` message pair."""
        allowed_set = set(allowed_tools) if allowed_tools is not None else None
        filtered_skills = [
            {
                "name": s["name"],
                "desc": s["description"],
                "params": _compact_schema(s.get("parameters")),
            }
            for s in skills_catalog
            if (owner or not s.get("owner_only", False))
            and (allowed_set is None or s["name"] in allowed_set)
        ]

        focus: list[str] = []
        if goal_plan:
            focus.append(goal_plan.target)
            focus.extend(s.item for s in goal_plan.steps)
            focus.extend(goal_plan.missing_raw.keys())

        system_parts = [BASE_SYSTEM_PROMPT]
        if persona_prompt:
            system_parts.append(persona_prompt.strip())
        system_header = "\n".join(system_parts)

        obs_full = self.compact_observation(state, focus_items=focus)
        obs_tight = self.compact_observation(
            state, focus_items=focus, max_inventory=8, max_resources=4, max_entities=3
        )

        def _render_system(obs_dict: dict[str, Any], mem: Any) -> str:
            obs_payload: dict[str, Any] = {
                "player": player,
                "owner": owner,
                "skills": filtered_skills,
                "state": obs_dict,
                "memory": mem,
            }
            obs_json = json.dumps(obs_payload, ensure_ascii=False, separators=(",", ":"))
            return f"{system_header}\n游戏观察：{obs_json}"

        def _render_user(history_slice: Sequence[str]) -> str:
            parts: list[str] = []
            if last_result_json:
                parts.append(f"实际技能结果：{last_result_json[:280]}")
            parts.append(text[:280])
            meta: dict[str, Any] = {}
            if goal_plan:
                meta["goal_plan"] = goal_plan.summary[:360]
            if history_slice:
                meta["recent_steps"] = [item[:120] for item in history_slice]
            if last_critique:
                meta["critique"] = last_critique[:240]
            if extra_note:
                meta["note"] = extra_note[:180]
            if meta:
                parts.append(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
            return "\n".join(parts)

        def _within_budget(sys_txt: str, usr_txt: str) -> bool:
            combined = sys_txt + "\n" + usr_txt
            return len(combined) <= self.max_chars and estimate_tokens(combined) <= self.max_tokens

        mem_list = list(memory_context) if isinstance(memory_context, Sequence) else []
        system_content = _render_system(obs_full, mem_list)
        user_content = _render_user(list(step_history)[-6:])
        if not _within_budget(system_content, user_content):
            system_content = _render_system(obs_full, mem_list[-3:])
            user_content = _render_user(list(step_history)[-4:])
        if not _within_budget(system_content, user_content):
            system_content = _render_system(obs_tight, mem_list[-2:])
            user_content = _render_user(list(step_history)[-2:])
        if not _within_budget(system_content, user_content):
            system_content = _render_system(obs_tight, [])
            user_content = _render_user(list(step_history)[-1:])

        if not _within_budget(system_content, user_content):
            # Keep the tool names and parameter constraints before verbose descriptions.
            for skill in filtered_skills:
                skill.pop("desc", None)
            system_content = _render_system(obs_tight, [])
        if not _within_budget(system_content, user_content):
            filtered_skills = [s["name"] for s in filtered_skills]
            system_header = (
                "你是 Minecraft 陪玩伙伴。按玩家意图选择允许的技能，闲聊时 tool=null。"
                "只按实际证据报告行动结果。"
            )
            minimal = {k: obs_tight[k] for k in ("connected", "position", "health", "food")}
            system_content = _render_system(minimal, [])
            user_content = _render_user([])
            if not _within_budget(system_content, user_content):
                user_content = text[:280] + "\n" + last_critique[:120]
            if not _within_budget(system_content, user_content):
                raise ValueError("上下文预算不足以容纳当前指令和必要状态。")

        return [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content},
        ]
