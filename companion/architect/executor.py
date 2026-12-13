"""One explicitly approved build. All writes run through the controller's action runtime."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from itertools import batched

from ..action_runtime import ActionRuntime, TaskPlan
from ..client import GameError
from ..controller import ApplicationController
from ..mcdata import load_game_data
from ..registry import SkillContext, SkillRegistry
from ..skills import architect
from ..verifier import ExecutionVerifier
from .archive import Archive
from .game import FabricGame
from .inspection import light_positions, lighting
from .site import Plan, translate


@dataclass
class Controls:
    pause: bool = False
    cancel: bool = False
    progress: tuple[str, int, int] = ("等待授权", 0, 0)


async def execute(
    controller: ApplicationController,
    game: FabricGame,
    plan: Plan,
    approved: str,
    archive: Archive,
    controls: Controls,
    *,
    rollback: bool = False,
    on_progress: Callable | None = None,
) -> dict:
    """A pause/cancel takes effect at a transaction boundary. Retry requires renewed consent."""
    key = plan.key
    if approved != plan.approval(rollback) or not plan.count:
        raise GameError("尚未批准当前蓝图、世界和范围")
    world = await game.info()
    if world.identity != plan.world.identity or not world.writable:
        raise GameError("世界、维度或服务端权限不符")
    if unsupported := plan.blueprint.materials.keys() - world.materials - {"air"}:
        raise GameError("当前仅支持预览这些材料 " + ", ".join(sorted(unsupported)[:5]))
    archive.stage(plan)
    phases = archive.phases(key)
    if "reverted" in phases:
        raise GameError("已完成回滚，原计划已关闭")
    if not rollback and "rollback_start" in phases:
        raise GameError("已启动回滚，请重新勘测并审批新计划")
    if rollback and "intent" not in phases:
        raise GameError("没有本次施工写入记录")
    targets = plan.targets()
    attempted = set()
    confirmed = set()
    undo_attempted = set()
    for phase, event in archive.batches(key):
        if phase == "intent":
            attempted.update(tuple(row[:3]) for row in event["changes"])
        elif phase == "undo_intent":
            undo_attempted.update(tuple(row[:3]) for row in event["changes"])
        elif phase == "commit":
            confirmed.update(map(tuple, event["positions"]))
    total = plan.count
    started = time.monotonic()

    def update(phase: str, count: int):
        controls.progress = (phase, count, total)
        if on_progress:
            on_progress(*controls.progress)

    async with controller.architect_session(game) as scheduler:
        gen = scheduler.generation

        def check():
            if controls.cancel or not scheduler.is_current(gen):
                raise asyncio.CancelledError

        try:
            update("预检", 0)
            ground = await game.read(plan.ground)
            for p, b in ground.items():
                # Grass spreads and decays on random ticks. Neither soil state is edited.
                turf = {plan.ground[p], b.state.split("[")[0]} == {
                    "grass_block",
                    "dirt",
                }
                if (
                    b.protected
                    or b.entity
                    or (b.state.split("[")[0] != plan.ground[p] and not turf)
                ):
                    raise GameError("地基状态或保护范围已变化")
            live = await game.read(targets)
            edits = []
            for p, b in live.items():
                target = targets[p]
                if b.protected or b.entity:
                    raise GameError(f"受保护位置或方块实体 {p}")
                if b.state != "air" and not (p in attempted and b.state == target):
                    raise GameError(f"现场冲突 {p}，已停止")
                if rollback:
                    if p in confirmed and b.state == "air" and p not in undo_attempted:
                        raise GameError(f"已放置方块被外部移除 {p}")
                    if (
                        p in confirmed
                        or p in undo_attempted
                        or (p in attempted and b.state == target and target != "air")
                    ):
                        edits.append((*p, target, "air"))
                elif target != "air":
                    if p in confirmed and b.state != target:
                        raise GameError(f"已完成区域发生变化 {p}")
                    # Revalidate even already-sent cells against server-side ownership on retry.
                    edits.append((*p, "air", target))
            check()
            if rollback and not edits:
                raise GameError("未确认任何可撤回的施工方块")
            if controls.pause:
                update("已暂停", 0)
                return {"phase": "paused", "changed": 0}
            edits.sort(key=lambda row: (row[1], row[2], row[0]), reverse=rollback)
            auth = {"plan": key, "bounds": list(plan.bounds)}
            approval = {**auth, "count": plan.count}
            if plan.original_identity != world.identity:
                if key not in world.resumed:
                    raise GameError("未找到服务器签名施工记录")
                approval["resume"] = True
            if (await game.call("authorize", **approval)).get("authorized") is not True:
                raise GameError("服务器未授权此计划")
            archive.record(
                key,
                "rollback_start" if rollback else "start",
                bounds=plan.bounds,
                count=len(edits),
                method=plan.blueprint.method,
                before="air" if not rollback else "approved targets",
            )
            registry = SkillRegistry()
            architect.register(registry)
            runtime = ActionRuntime(game, registry, scheduler, ExecutionVerifier(load_game_data()))
            ctx = SkillContext(game, scheduler, "local", True, gen)
            task = TaskPlan(plan.blueprint.name, "local", True, gen, deadline=started + 3600)
            pre = await game.state()
            total = len(edits)
            done = 0
            for batch in batched(edits, 256):
                check()
                if controls.pause:
                    archive.record(key, "paused", changed=done)
                    update("已暂停", done)
                    return {"phase": "paused", "changed": done}
                prior = undo_attempted if rollback else attempted
                fresh = [row for row in batch if row[:3] not in prior]
                if fresh:
                    archive.record(key, "undo_intent" if rollback else "intent", changes=fresh)
                receipt = await runtime.act(
                    task, "architect_batch", {**auth, "changes": list(batch)}, ctx, pre
                )
                if receipt is None or receipt.result.status != "succeeded":
                    raise GameError(receipt.result.message if receipt else "批次中止，需重新预检")
                pre = receipt.after
                positions = [row[:3] for row in batch if rollback or row[:3] not in confirmed]
                if positions:
                    archive.record(
                        key, "undo_commit" if rollback else "commit", positions=positions
                    )
                done += len(batch)
                update("回滚" if rollback else "施工", done)
            check()
            update("回读验收", done)
            actual = await game.read(targets)
            check()
            mismatches = [
                p
                for p, b in actual.items()
                if b.state != ("air" if rollback else targets[p]) or b.entity
            ]
            if mismatches:
                archive.record(key, "mismatches", positions=mismatches)
                raise GameError(f"有 {len(mismatches)} 格与目标不同")
            light = {}
            if not rollback:
                eyes = [p for p in light_positions(targets) if p[1] <= world.ceiling]
                check()
                mask = await game.read(q for p in eyes for q in (p, translate(p, (0, -1, 0))))
                clear = [
                    p
                    for p in eyes
                    if mask[p].state == mask[translate(p, (0, -1, 0))].state == "air"
                    and actual[translate(p, (0, -2, 0))].state == targets[translate(p, (0, -2, 0))]
                ]
                readings = {p: (mask[p].block_light, mask[p].sky_light) for p in clear}
                light = lighting(readings, expected=clear or None)
                archive.record(
                    key, "lighting", readings=[[*p, *v] for p, v in readings.items()], report=light
                )
            current_ground = await game.read(plan.ground)
            changes = [
                [*p, plan.ground[p], b.state]
                for p, b in current_ground.items()
                if b.state.split("[")[0] != plan.ground[p]
            ]
            if changes:
                archive.record(key, "ground_changes", changes=changes)
            report = {
                "ground_changes": len(changes),
                "light": light.get("summary"),
                "phase": "reverted" if rollback else "verified",
                "checked": len(actual),
                "changed": done,
                "seconds": round(time.monotonic() - started, 3),
                "mismatches": 0,
            }
            archive.record(
                key, report["phase"], **{k: v for k, v in report.items() if k != "phase"}
            )
            update("已回滚" if rollback else "已验收", done)
            return report
        except asyncio.CancelledError:
            archive.record(key, "cancelled")
            update("已取消", controls.progress[1])
            return {"phase": "cancelled"}
        except Exception:
            archive.record(key, "failed")
            update("已中止", controls.progress[1])
            raise
