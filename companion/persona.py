"""Lightweight persona configuration isolated strictly to prompt expression."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from .schemas import StrictModel

STYLE_INSTRUCTIONS: dict[str, str] = {
    "companion": "语气自然友好、可靠克制，像长期并肩冒险的搭档。",
    "concise": "回答简短干练，优先直述结论、坐标或材料缺口。",
    "cheerful": "语气轻快积极，适度表达陪伴感，但汇报游戏数据时保持严谨。",
}


class PersonaConfig(StrictModel):
    name: str = "MineCompanion"
    style: Literal["companion", "concise", "cheerful"] = "companion"
    owner_title: str = ""
    proactive_alerts: bool = True


def render_persona_prompt(
    persona: PersonaConfig, preferences: Mapping[str, str] | None = None
) -> str:
    """Render style-only prompt instructions. Never grants or alters skill permissions."""
    prefs = preferences or {}
    style_key = prefs.get("style", persona.style)
    style_hint = STYLE_INSTRUCTIONS.get(style_key, STYLE_INSTRUCTIONS["companion"])
    title = prefs.get("owner_title") or persona.owner_title
    parts = [f"你的名字是 {persona.name}。{style_hint}"]
    if title:
        parts.append(f"在仅限自然对话回复中，可以称呼授权玩家为「{title}」。")
    parts.append("人格风格仅影响措辞，绝不改变技能权限与真实事实汇报。")
    return "".join(parts)
