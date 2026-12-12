"""Deterministic execution verifier and failure classifier.

Combines MineDojo deterministic inventory/lifestat predicates (MIT),
Voyager CriticAgent post-observation critique (MIT), and
Mindcraft CE structured toolResult status semantics (MIT).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from .mcdata import GameData
from .schemas import SkillResult, State
from .skills.navigation import format_block, position_in_block

VerificationStatus = Literal[
    "succeeded", "running", "partial", "failed", "unverifiable", "cancelled"
]
FailureKind = Literal["none", "transient", "prerequisite_missing", "unrecoverable", "cancelled"]


@dataclass(frozen=True)
class VerificationOutcome:
    status: VerificationStatus
    failure_kind: FailureKind
    evidence: str
    critique: str
    recoverable: bool
    inventory_delta: dict[str, int]
    acquired: dict[str, int] = field(default_factory=dict)
    receipt_confirmed: bool = False


def _compute_inventory_delta(pre: Mapping[str, int], post: Mapping[str, int]) -> dict[str, int]:
    keys = set(pre) | set(post)
    delta: dict[str, int] = {}
    for key in sorted(keys):
        diff = post.get(key, 0) - pre.get(key, 0)
        if diff != 0:
            delta[key] = diff
    return delta


def _classify_failure(message: str, data: Mapping[str, Any]) -> tuple[FailureKind, bool, str]:
    match data.get("code"):
        case "resource_unseen":
            return ("transient", True, "在当前位置未观察到目标资源，可换方向探索或改变寻找策略。")
        case "animal_unseen":
            return (
                "transient",
                True,
                "当前 16 格内未发现目标动物，可换方向探索或寻找浆果/农作物。",
            )
        case "no_drops_collected":
            return ("transient", True, "已击倒目标但暂未拾取掉落，可继续寻找附近食物。")
        case "unsafe":
            return ("transient", True, "附近有威胁或生命偏低，请先避险或补充状态。")
        case "no_safe_route" | "route_interrupted" | "return_blocked":
            return ("transient", True, "当前路线受阻，可重新观察并寻找安全路线。")
    text = message.lower()
    if any(
        kw in text
        for kw in (
            "未注册",
            "授权玩家",
            "参数无效",
            "找不到指定玩家",
            "不存在配方",
            "没有配方",
            "不可食用",
            "disconnected",
            "尚未连接",
        )
    ):
        return ("unrecoverable", False, f"不可恢复失败：{message}")
    if any(
        kw in text
        for kw in (
            "工作台",
            "crafting_table",
            "熔炉",
            "furnace",
            "缺少",
            "材料不足",
            "原料不足",
            "工具",
            "pickaxe",
            "axe",
            "燃料",
            "coal",
            "缺少食物",
            "背包中没有",
            "inventory",
        )
    ):
        return ("prerequisite_missing", True, f"缺少前置条件：{message}。请先补齐前置再重试。")
    if (
        data.get("missing_tool")
        or data.get("requires_table")
        or data.get("requires_furnace")
        or data.get("missing_fuel")
        or data.get("missing_ingredients")
    ):
        return ("prerequisite_missing", True, f"缺少前置条件：{message}。")
    if any(
        kw in text
        for kw in ("超时", "timed_out", "不可达", "阻挡", "卡住", "移动", "正在进行", "繁忙")
    ):
        return ("transient", True, f"瞬时阻断：{message}。可换路径、换目标或探索后重试。")
    if "找不到" in message or "附近没有" in message:
        return ("transient", True, f"当前范围未发现目标：{message}。可尝试换同类资源或探索周围。")
    return ("transient", True, f"动作失败：{message}")


def _extract_item_arg(arguments: Mapping[str, Any]) -> str | None:
    for key in ("item", "block", "block_type", "target", "name", "recipe", "food"):
        val = arguments.get(key)
        if isinstance(val, str) and val:
            return val
    return None


def _extract_count_arg(arguments: Mapping[str, Any]) -> int:
    for key in ("count", "amount", "num", "quantity"):
        val = arguments.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val > 0:
            return val
    return 1


_HARVEST_DROPS: dict[str, tuple[str, ...]] = {
    "sweet_berry_bush": ("sweet_berries",),
    "wheat": ("wheat",),
    "carrots": ("carrot",),
    "potatoes": ("potato",),
    "beetroots": ("beetroot",),
    "melon": ("melon_slice", "melon"),
    "hay_block": ("hay_block", "wheat"),
}


class ExecutionVerifier:
    """Verify actual Minecraft state changes after each skill execution."""

    def __init__(self, data: GameData) -> None:
        self.data = data

    def verify(
        self,
        tool: str,
        arguments: Mapping[str, Any],
        pre_state: State,
        post_state: State,
        result: SkillResult,
    ) -> VerificationOutcome:
        pre_inv = self.data.normalize_inventory(pre_state.inventory)
        post_inv = self.data.normalize_inventory(post_state.inventory)
        delta = _compute_inventory_delta(pre_inv, post_inv)

        if result.status == "cancelled":
            return VerificationOutcome(
                status="cancelled",
                failure_kind="cancelled",
                evidence="动作已取消",
                critique="",
                recoverable=False,
                inventory_delta=delta,
            )

        if result.status in {"accepted", "running"}:
            return VerificationOutcome(
                status="running",
                failure_kind="none",
                evidence=result.message or f"{tool} 正在执行",
                critique="",
                recoverable=False,
                inventory_delta=delta,
            )

        if result.status in {"failed", "timed_out"}:
            kind, recoverable, critique = _classify_failure(
                result.message or result.status, result.data
            )
            if "craft" in tool.lower() and kind == "prerequisite_missing":
                item_arg = _extract_item_arg(arguments)
                if item_arg:
                    detail = self._craft_deficit_hint(item_arg, post_inv)
                    if detail:
                        critique = detail
            return VerificationOutcome(
                status="failed",
                failure_kind=kind,
                evidence=result.message or result.status,
                critique=critique,
                recoverable=recoverable,
                inventory_delta=delta,
            )

        # Skill claims `succeeded`: verify objective state transitions where applicable.
        lowered = tool.lower()
        item_arg = _extract_item_arg(arguments)
        requested_count = _extract_count_arg(arguments)

        if lowered == "hunt_food":
            meats = {
                "cow": "beef",
                "pig": "porkchop",
                "sheep": "mutton",
                "chicken": "chicken",
                "rabbit": "rabbit",
            }
            target = arguments.get("target")
            expected = {meats[target]} if target in meats else set(meats.values())
            expected |= {"cooked_" + item for item in expected}
            gained = sum(max(0, delta.get(item, 0)) for item in expected)
            if not gained or not post_state.connected:
                return VerificationOutcome(
                    "failed",
                    "transient",
                    "未确认背包新增肉类。",
                    "重新检查背包或改找其他食物。",
                    True,
                    delta,
                )
            partial = gained < requested_count
            return VerificationOutcome(
                "partial" if partial else "succeeded",
                "transient" if partial else "none",
                f"背包新增 {gained} 份肉类。",
                "还未达到要求的数量。" if partial else "",
                partial,
                delta,
            )

        if any(k in lowered for k in ("collect", "mine", "gather", "dig")):
            return self._verify_collect(item_arg, requested_count, delta, result)

        if "craft" in lowered:
            return self._verify_craft(item_arg, delta, result)

        if "smelt" in lowered:
            return self._verify_smelt(item_arg, delta, result)

        if any(k in lowered for k in ("give", "deliver", "toss", "drop")):
            return self._verify_deliver(item_arg, requested_count, delta, result)

        if any(k in lowered for k in ("eat", "consume", "feed")):
            return self._verify_eat(pre_state, post_state, delta, result)

        if lowered == "navigate_to":
            place = format_block(arguments)
            if arguments.get("radius"):
                place += " 附近"
            if not position_in_block(result.data.get("position"), arguments):
                return VerificationOutcome(
                    status="failed",
                    failure_kind="transient",
                    evidence="导航结果未确认到达指定方块。",
                    critique="请核对目标与实际到达坐标后再规划。",
                    recoverable=True,
                    inventory_delta=delta,
                )
            if not post_state.connected or not position_in_block(post_state.position, arguments):
                return VerificationOutcome(
                    status="unverifiable",
                    failure_kind="transient",
                    evidence=f"曾到达 {place}，目前未确认仍在目的地。",
                    critique="请重新核对当前位置。",
                    recoverable=True,
                    inventory_delta=delta,
                )
            return VerificationOutcome(
                status="succeeded",
                failure_kind="none",
                evidence=f"已到达 {place}。",
                critique="",
                recoverable=False,
                inventory_delta=delta,
            )

        return VerificationOutcome(
            status="succeeded",
            failure_kind="none",
            evidence=result.message or "操作完成",
            critique="",
            recoverable=False,
            inventory_delta=delta,
        )

    def _craft_deficit_hint(self, item_name: str, inv: Mapping[str, int]) -> str:
        recipes = self.data.recipes_for(item_name)
        if not recipes:
            return ""
        best_missing: list[str] | None = None
        best_score = 999999
        needs_table = False
        for recipe in recipes:
            missing_parts: list[str] = []
            score = 0
            for ing, qty in recipe.ingredients.items():
                have = inv.get(ing, 0)
                if have < qty:
                    deficit = qty - have
                    score += deficit
                    missing_parts.append(f"{ing}还缺{deficit}(有{have}/需{qty})")
            if score < best_score:
                best_score = score
                best_missing = missing_parts
                needs_table = recipe.requires_table
        if best_missing:
            missing_text = "、".join(best_missing)
            return f"合成 {item_name} 材料不足：{missing_text}，请先合成或采集所缺材料。"
        if needs_table and inv.get("crafting_table", 0) <= 0:
            return f"合成 {item_name} 材料已齐，但缺少工作台 crafting_table。"
        return ""

    def _verify_collect(
        self,
        target: str | None,
        requested: int,
        delta: dict[str, int],
        result: SkillResult,
    ) -> VerificationOutcome:
        if not target:
            return VerificationOutcome(
                status="unverifiable",
                failure_kind="none",
                evidence=result.message or "未提供采集目标名",
                critique="",
                recoverable=True,
                inventory_delta=delta,
            )
        expected_drops = set(self.data.block_drops(target))
        if target in _HARVEST_DROPS:
            expected_drops = set(_HARVEST_DROPS[target])
        else:
            expected_drops.add(target)
        acquired = {
            name: count for name, count in delta.items() if name in expected_drops and count > 0
        }
        gained = sum(acquired.values())
        if gained <= 0:
            return VerificationOutcome(
                status="failed",
                failure_kind="prerequisite_missing",
                evidence=f"采集 {target} 后背包目标物及掉落物均未增加（delta={delta}）",
                critique=(
                    f"采集 {target} 未获得真实掉落物，可能缺少对应等级工具"
                    "（如挖石头需木镐）或掉落物未拾取，请检查工具或重新拾取。"
                ),
                recoverable=True,
                inventory_delta=delta,
            )
        if gained < requested:
            return VerificationOutcome(
                status="partial",
                failure_kind="none",
                evidence=f"采集 {target} 获得 {gained}/{requested}",
                critique=(
                    f"仅采集到 {gained} 个（目标 {requested}），若仍不足可继续采集或换附近资源。"
                ),
                recoverable=True,
                inventory_delta=delta,
                acquired=acquired,
            )
        return VerificationOutcome(
            status="succeeded",
            failure_kind="none",
            evidence=f"采集 {target} 成功，背包净增 {gained}",
            critique="",
            recoverable=False,
            inventory_delta=delta,
            acquired=acquired,
        )

    def _verify_craft(
        self,
        target: str | None,
        delta: dict[str, int],
        result: SkillResult,
    ) -> VerificationOutcome:
        if not target:
            return VerificationOutcome(
                status="unverifiable",
                failure_kind="none",
                evidence=result.message or "未指定合成产物",
                critique="",
                recoverable=True,
                inventory_delta=delta,
            )
        gained = delta.get(target, 0)
        if gained <= 0:
            return VerificationOutcome(
                status="failed",
                failure_kind="prerequisite_missing",
                evidence=f"合成 {target} 后背包数量未增加（delta={delta}）",
                critique=f"合成 {target} 未生效，请确认材料与工作台条件后再试。",
                recoverable=True,
                inventory_delta=delta,
            )
        return VerificationOutcome(
            status="succeeded",
            failure_kind="none",
            evidence=f"成功合成 {target}×{gained}",
            critique="",
            recoverable=False,
            inventory_delta=delta,
            acquired={target: gained},
        )

    def _verify_smelt(
        self,
        target: str | None,
        delta: dict[str, int],
        result: SkillResult,
    ) -> VerificationOutcome:
        raw_output = result.data.get("output")
        output_name = raw_output if isinstance(raw_output, str) else None
        resolved_target = output_name or target
        if not resolved_target:
            return VerificationOutcome(
                status="unverifiable",
                failure_kind="none",
                evidence=result.message or "未指定烧炼产物",
                critique="",
                recoverable=True,
                inventory_delta=delta,
            )
        gained = delta.get(resolved_target, 0)
        if gained <= 0:
            return VerificationOutcome(
                status="failed",
                failure_kind="prerequisite_missing",
                evidence=f"烧炼 {resolved_target} 后背包未增加（delta={delta}）",
                critique=f"烧炼 {resolved_target} 未产生产物，请核对熔炉、原料与燃料。",
                recoverable=True,
                inventory_delta=delta,
            )
        return VerificationOutcome(
            status="succeeded",
            failure_kind="none",
            evidence=f"成功烧炼 {resolved_target}×{gained}",
            critique="",
            recoverable=False,
            inventory_delta=delta,
            acquired={resolved_target: gained},
        )

    def _verify_deliver(
        self,
        target: str | None,
        requested: int,
        delta: dict[str, int],
        result: SkillResult,
    ) -> VerificationOutcome:
        dropped = result.data.get("dropped_count")
        confirmed = result.data.get("confirmed_received")
        if target:
            removed = max(0, -delta.get(target, 0))
            if removed <= 0 and not (isinstance(dropped, int) and dropped > 0):
                return VerificationOutcome(
                    status="failed",
                    failure_kind="prerequisite_missing",
                    evidence=f"交付 {target} 后背包未减少（delta={delta}）",
                    critique=f"未观察到 {target} 从背包交出，请先确认持有该物品并接近玩家。",
                    recoverable=True,
                    inventory_delta=delta,
                )
            qty = removed if removed > 0 else int(dropped)
        else:
            qty = int(dropped) if isinstance(dropped, int) else 0
        if qty < requested:
            return VerificationOutcome(
                status="failed",
                failure_kind="transient",
                evidence=f"只确认交出 {qty} 个，还没达到你要的数量。",
                critique="核对已交出数量，避免重复投掷。",
                recoverable=False,
                inventory_delta=delta,
            )
        if confirmed is True:
            evidence = f"已交出 {target or '物品'}×{qty}，且玩家已确认拾取"
        elif isinstance(confirmed, int) and confirmed > 0:
            evidence = f"已交出 {target or '物品'}×{qty}，且玩家已确认拾取×{confirmed}"
        else:
            evidence = f"已向玩家位置丢出 {target or '物品'}×{qty}，玩家是否拾取暂未确认"
        return VerificationOutcome(
            status="succeeded",
            failure_kind="none",
            evidence=evidence,
            critique="",
            recoverable=False,
            inventory_delta=delta,
            receipt_confirmed=confirmed is True
            or (type(confirmed) is int and confirmed >= requested),
        )

    def _verify_eat(
        self,
        pre_state: State,
        post_state: State,
        delta: dict[str, int],
        result: SkillResult,
    ) -> VerificationOutcome:
        food_gained = (
            post_state.food is not None
            and pre_state.food is not None
            and post_state.food > pre_state.food
        )
        food_consumed = any(diff < 0 and self.data.is_edible(name) for name, diff in delta.items())
        if not food_gained and not food_consumed:
            return VerificationOutcome(
                status="failed",
                failure_kind="transient",
                evidence="进食后饥饿值未上升且未观察到食物消耗",
                critique="进食未生效（可能已满饥饿或未持有可用食物）。",
                recoverable=False,
                inventory_delta=delta,
            )
        return VerificationOutcome(
            status="succeeded",
            failure_kind="none",
            evidence=(
                f"进食完成（饥饿 {pre_state.food} -> {post_state.food}，"
                f"消耗={[k for k, v in delta.items() if v < 0]}）"
            ),
            critique="",
            recoverable=False,
            inventory_delta=delta,
        )
