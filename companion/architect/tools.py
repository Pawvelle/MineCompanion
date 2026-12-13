"""Session-local Architect domain tools. No game client, shell, approval or network."""

import asyncio
import base64
import hashlib
import json
import threading
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from pydantic import ValidationError

from ..client import GameError
from .blueprint import Blueprint, digest
from .briefing import compact, evidence, proportions
from .design import patch_recipe, projection
from .inspection import inspect_build
from .knowledge import guides
from .landmarks import Reference
from .sdk import SDK_NOTES, Drawing, compile_drawing, compile_program
from .site import Plan, Survey
from .terrain import candidates
from .tool_artifacts import Artifacts, render
from .tool_schema import CONTRACTS
from .tool_schema import TOOL_GUIDE as TOOL_GUIDE

if TYPE_CHECKING:
    from .agent import Project

MAX_CALLS = 96
TIMEOUT = 40


@dataclass(frozen=True)
class ToolSubmission:
    blueprint: Blueprint
    plan: Plan | None
    program: str
    recipe: dict
    review: dict
    artifacts: dict
    revision: str
    assembly: dict
    choices: tuple[Plan, ...] = ()


@dataclass(frozen=True)
class _Board:
    drawing: Drawing | None = None
    previous: Blueprint | None = None
    revision: str = ""
    review: dict = field(default_factory=dict)
    changed: int = 0
    files: dict = field(default_factory=dict)
    renders: tuple[dict, ...] = ()
    sites: tuple[Plan, ...] = ()
    submission: ToolSubmission | None = None


@dataclass
class _Response:
    board: _Board
    result: dict
    png: bytes = b""
    writes: dict[str, bytes] = field(default_factory=dict)


def _json(text: str) -> dict | list:
    def unique(items):
        result = dict(items)
        if len(items) != len(result):
            raise ValueError("重复字段")
        return result

    if len(text.encode()) > 65536:
        raise ValueError("配方限 64 KiB")
    try:
        return json.loads(text, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise ValueError("请提供合法 JSON 文本，禁止重复字段") from None


def _detached(bp: Blueprint) -> list:
    """Return a few repair coordinates in local space, never the whole voxel set."""
    frontier = [p for p in bp.blocks if p[1] == 0]
    remaining = set(bp.blocks).difference(frontier)
    while frontier:
        x, y, z = frontier.pop()
        for q in (
            (x + 1, y, z),
            (x - 1, y, z),
            (x, y + 1, z),
            (x, y - 1, z),
            (x, y, z + 1),
            (x, y, z - 1),
        ):
            if q in remaining:
                remaining.remove(q)
                frontier.append(q)
    from heapq import nsmallest

    return nsmallest(8, remaining, key=lambda p: (p[1], p[0], p[2]))


def _review(drawing: Drawing, reference: Reference | None) -> dict:
    bp = drawing.blueprint
    inspection = inspect_build(bp.blocks)
    checks = {
        "底层接地": any(y == 0 for _, y, _ in bp.blocks),
        "无脱离底层的悬空体": not inspection["disconnected_cells"],
    }
    measured = {}
    if reference:
        # Keep the same independent landmark review as the existing design route.
        from .agent import _review as review_reference

        measured = review_reference(reference, bp, {"route": "reference_recipe"})
        checks.update(measured["checks"])
    metrics = dict(
        size=bp.size,
        blocks=len(bp.blocks),
        work=drawing.assembly.work,
        steps=drawing.steps,
        components=inspection["components"],
        disconnected_cells=inspection["disconnected_cells"],
        risks=inspection["risks"],
    )
    if metrics["disconnected_cells"]:
        metrics["detached_examples"] = _detached(bp)
    if measured:
        metrics["reference"] = measured["metrics"]
        metrics["whole_if_full"] = proportions(bp.size, evidence(reference)["size_m"])
    return dict(
        passed=all(checks.values()),
        checks=checks,
        metrics=metrics,
        summary=inspection["summary"] + measured.get("summary", "需人工核对外观与场地。"),
        inspection=inspection,
        **(
            {"reference_audit": measured["reference_audit"]}
            if "reference_audit" in measured
            else {}
        ),
    )


def _relative(site: Survey, cell: tuple) -> tuple:
    x, y, z = cell
    px, _, pz = site.world.player
    return x - px, y, z - pz


def site_summary(site: Survey, plan: Plan, index: int) -> dict:
    fields = (
        "rotation",
        "score",
        "foundation",
        "path",
        "clearance",
        "cut",
        "relief",
        "supported",
        "footprint",
        "materials",
        "penalties",
        "open_entry",
        "foundation_material",
    )
    result = {key: plan.stats[key] for key in fields if key in plan.stats}
    if "entry" in plan.stats:
        result["entry"] = _relative(site, plan.stats["entry"])
    result.update(
        site=index,
        origin=_relative(site, plan.origin),
        changes=plan.count,
        foundation_cells=len(plan.foundation),
        approach_cells=len(plan.approach),
    )
    return result


def terrain_summary(site: Survey, kind: str = "ground") -> dict:
    step = max(1, (site.radius * 2 + 16) // 16)
    # Strip absolute XZ, save, session identity, writable capability data and paths.
    fields = (
        "known",
        "unknown",
        "protected",
        "elevation",
        "water",
        "biomes",
        "surfaces",
        "categories",
        "known_chunks",
        "cliffs",
        "max_slope",
        "largest_walkable",
        "regions",
        "version",
        "sampled_at",
    )
    stats = {key: site.stats[key] for key in fields if key in site.stats}
    return dict(
        available=True,
        player=[0, site.world.player[1], 0],
        dimension=site.world.dimension,
        vertical_limits=[site.world.floor, site.world.ceiling],
        radius=site.radius,
        stats=stats,
        kind=kind,
        step=step,
        map=site.heightmap(kind, step),
        origin_xz=[-site.radius, -site.radius],
        axes="各行从 -X 到 +X，行序从 -Z 到 +Z。null 未知或该类缺失，禁止当作空地。",
    )


def _inspect_region(site: Survey, x: int, z: int, width: int, depth: int) -> dict:
    if min(x, z) < -site.radius or max(x + width, z + depth) > site.radius + 1:
        raise ValueError("该区域超出本次勘测边界")
    px, _, pz = site.world.player
    rows = []
    for dz in range(depth):
        row = []
        for dx in range(width):
            p = (px + x + dx, pz + z + dz)
            c = site.columns.get(p)
            row.append(
                [c.status, c.y, c.ground, c.surface_y, c.canopy_y, c.water_y, site.slope(*p)]
                if c
                else ["unknown"]
            )
        rows.append(row)
    return dict(
        origin_xz=[x, z],
        fields=["status", "y", "ground", "surface_y", "canopy_y", "water_y", "slope"],
        rows=rows,
    )


class ArchitectTools:
    """The bound call method is a capability held by just one authenticated session.

    Every operation computes a replacement snapshot in a worker. Only the event-loop
    owner can publish it, after the timeout, cancellation and persistence checks.
    """

    def __init__(
        self,
        task_id: str,
        workspace: Path,
        *,
        request: str,
        survey: Survey | None = None,
        reference: Reference | None = None,
        prior: "Project | None" = None,
        on_event: Callable[[dict], None] | None = None,
        max_calls: int = MAX_CALLS,
        feedback: str = "",
    ):
        if not task_id or len(task_id) > 128:
            raise ValueError("任务标识无效")
        if type(max_calls) is not int or not 1 <= max_calls <= MAX_CALLS:
            raise ValueError("建筑工具调用上限无效")
        self._max_calls = max_calls
        self._contracts = CONTRACTS.copy()
        self.task_id = task_id
        self._artifacts = Artifacts(workspace)
        self._request = request[:8192]
        self._topics = (feedback[:4096] + " " + self._request)[:8192]
        self._survey = survey
        self._reference = reference
        self._evidence = evidence(reference) if reference else {}
        self._prior = prior
        self._baseline = prior.blueprint if prior and not prior.meta.get("draft") else None
        self._on_event = on_event
        self._stopped = threading.Event()
        self._lock = asyncio.Lock()
        self._board = _Board()
        self._session = uuid4().hex
        self._calls = 0
        self.events: list[dict] = []

    @staticmethod
    def definitions(contracts: dict | None = None) -> list[dict]:
        return [
            dict(name=name, description=description, inputSchema=model.model_json_schema())
            for name, (model, description) in (
                CONTRACTS if contracts is None else contracts
            ).items()
        ]

    def session_definitions(self) -> list[dict]:
        return self.definitions(self._contracts)

    @property
    def revision(self) -> str:
        return self._board.revision

    @property
    def submission(self) -> ToolSubmission | None:
        return None if self._stopped.is_set() else self._board.submission

    def cancel(self) -> None:
        self._stopped.set()

    def _event(self, name: str, status: str, start: float, **extra) -> None:
        event = dict(
            task_id=self.task_id,
            tool=name if name in self._contracts else "unknown",
            status=status,
            duration_ms=round((time.monotonic() - start) * 1000),
            revision=self.revision,
            **extra,
        )
        self.events.append(event)
        if self._on_event:
            self._on_event(deepcopy(event))

    async def call(self, name: str, arguments: dict) -> dict:
        async with self._lock:
            if self._stopped.is_set():
                return dict(ok=False, code="cancelled", error="任务已取消", result={})
            if self._calls >= min(MAX_CALLS, self._max_calls):
                return dict(ok=False, code="budget", error="工具次数已用尽", result={})
            self._calls += 1
            start = time.monotonic()
            name = name if type(name) is str else ""
            self._event(name, "started", start)
            try:
                if name not in self._contracts:
                    raise ValueError("未开放此工具")
                if self.submission:
                    raise ValueError("该任务已提交，续改请开启新一轮")
                schema = self._contracts[name][0]
                args = schema.model_validate(arguments).model_dump()
                async with asyncio.timeout(TIMEOUT):
                    reply = await asyncio.to_thread(self._run, name, args, self._board)
                    if self._stopped.is_set():
                        raise ValueError("任务已取消")
                    if len(compact(reply.result).encode()) > 16 * 1024:
                        raise ValueError("结果过大，请缩小查询范围")
                    for filename, data in reply.writes.items():
                        await asyncio.to_thread(self._artifacts.save, filename, data)
                        if self._stopped.is_set():
                            raise ValueError("任务已取消")
                self._board = reply.board
                self._prior = None
                result = dict(
                    ok=True, result=deepcopy(reply.result), calls_left=self._max_calls - self._calls
                )
                if reply.png:
                    result["_images"] = [
                        "data:image/png;base64," + base64.b64encode(reply.png).decode()
                    ]
                summary = {
                    k: reply.result[k]
                    for k in ("size", "blocks", "changed", "view", "site", "reused")
                    if k in reply.result
                }
                if "sites" in reply.result:
                    summary["candidates"] = len(reply.result["sites"])
                if name in {
                    "compile_program",
                    "compile_recipe",
                    "patch_program",
                    "modify_components",
                }:
                    summary["version"] = self._board.drawing.blueprint.version
                    source = reply.writes[self._board.files["source"]]
                    summary["source_sha256"] = hashlib.sha256(source).hexdigest()
                self._event(name, "completed", start, result=summary)
                return result
            except asyncio.CancelledError:
                self.cancel()
                self._event(name, "failed", start, code="cancelled")
                raise
            except TimeoutError:
                self.cancel()
                code, message = "timeout", "工具超时，当前任务已终止"
            except ValidationError as exc:
                issue = exc.errors(include_context=False, include_input=False, include_url=False)[0]
                key = issue["loc"][0] if issue["loc"] else ""
                key = key if key in schema.model_fields else "参数"
                code, message = "schema", f"{key} 格式无效，请核对工具定义"
            except (UnicodeError, RecursionError):
                code, message = "schema", "文本编码或嵌套不符合要求"
            except (ValueError, GameError) as exc:
                code = "cancelled" if self._stopped.is_set() else "rejected"
                message = str(exc)[:220]
            except OSError:
                code, message = "workspace", "无法安全保存本次任务产物"
            except Exception:
                code, message = "internal", "建筑工具内部错误，未接受本次操作"
            self._event(name, "failed", start, code=code)
            return dict(
                ok=False,
                code=code,
                error=message,
                result={"revision": self.revision},
                calls_left=self._max_calls - self._calls,
            )

    def _restore(self) -> tuple[_Board, dict[str, bytes]]:
        prior = self._prior
        source = prior.meta.get("program")
        drawing = (
            compile_program(prior.blueprint.name, source, cancelled=self._stopped.is_set)
            if source
            else compile_drawing(prior.blueprint.name, prior.meta.get("recipe"))
        )
        if drawing.blueprint.version != prior.blueprint.version:
            raise ValueError("旧程序或配方与所选蓝图不符，无法续改")
        return self._new_board(drawing, None, 0)

    async def prepare_prior(self) -> None:
        """Validate historical inputs before opening a paid turn, without a tool request."""
        async with self._lock:
            if not self._prior:
                return
            async with asyncio.timeout(TIMEOUT):
                board, writes = await asyncio.to_thread(self._restore)
                for filename, data in writes.items():
                    if self._stopped.is_set():
                        raise asyncio.CancelledError
                    await asyncio.to_thread(self._artifacts.save, filename, data)
                if self._stopped.is_set():
                    raise asyncio.CancelledError
                self._board = board
                self._prior = None

    def _run(self, name: str, args: dict, board: _Board) -> _Response:
        writes = {}
        if self._prior:
            board, writes = self._restore()
        if "revision" in args and args["revision"] != board.revision:
            raise ValueError("版本已过期，请调用 get_task_status 获取最新 revision")
        reply = self._dispatch(name, args, board)
        reply.writes.update(writes)
        return reply

    def _new_board(
        self, drawing: Drawing, previous: Blueprint | None, serial: int
    ) -> tuple[_Board, dict[str, bytes]]:
        bp = drawing.blueprint
        source = drawing.program or compact(drawing.recipe)
        revision = digest([self._session, serial, bp.version, source])[:24]
        files = dict(
            source=revision + (".drawing.txt" if drawing.program else ".recipe.json"),
            blueprint=revision + ".blueprint.json",
            report=revision + ".review.json",
        )
        writes = {
            files["source"]: source.encode(),
            files["blueprint"]: compact(bp.pack()).encode(),
        }
        changed = len(bp.blocks)
        if previous:
            changed = sum(previous.blocks.get(p) != b for p, b in bp.blocks.items())
            changed += sum(p not in bp.blocks for p in previous.blocks)
        review = _review(drawing, self._reference)
        writes[files["report"]] = compact(review).encode()
        return _Board(drawing, previous, revision, review, changed, files), writes

    def _edit(self, name: str, args: dict, board: _Board) -> _Response:
        old = board.drawing
        title = args["name"] if "name" in args else old.blueprint.name
        if not title.strip():
            raise ValueError("建筑名称不能为空")
        if name in {"compile_program", "patch_program"}:
            if name == "patch_program":
                if not old.program or old.program.count(args["old"]) != 1:
                    raise ValueError("请先读当前程序，old 必须唯一匹配")
                source = old.program.replace(args["old"], args["new"], 1)
            else:
                source = args["program"]
            if old and old.blueprint.name == title and source == old.program:
                raise ValueError("程序未改变，请直接检查当前版本或修改局部构件")
            drawing = compile_program(title, source, cancelled=self._stopped.is_set)
        else:
            if name == "modify_components":
                if old.program:
                    raise ValueError("此方案由程序生成，请用 patch_program 保留程序")
                recipe = patch_recipe(old.recipe, _json(args["changes"]))
            else:
                recipe = _json(args["recipe"])
            if old and not old.program and old.blueprint.name == title and recipe == old.recipe:
                raise ValueError("配方未改变，请直接检查当前版本或修改局部构件")
            drawing = compile_drawing(title, recipe)
        current, writes = self._new_board(drawing, old.blueprint if old else None, self._calls)
        return _Response(current, self._inspection(current), writes=writes)

    @staticmethod
    def _inspection(
        board: _Board, view: str = "front", focus: str = "", start: int = 0, **_
    ) -> dict:
        drawing = board.drawing
        bp = drawing.blueprint
        model = drawing.assembly
        catalog = list(model.components)
        out = dict(
            revision=board.revision,
            size=bp.size,
            blocks=len(bp.blocks),
            materials=bp.materials,
            changed=board.changed,
            checks=board.review["checks"],
            metrics=board.review["metrics"],
            summary=board.review["summary"],
            total_ids=len(catalog),
            ids=catalog[start : start + 32],
            projection=projection(model, view, focus),
        )
        if focus:
            out["component"] = model.components[focus]
            emitted = drawing.recipe.get("parts", drawing.detail_parts)
            out["declaration"] = next((p for p in emitted if p.get("id") == focus), None)
        return out

    def _dispatch(self, name: str, args: dict, board: _Board) -> _Response:
        site = self._survey
        drawing = board.drawing
        if name == "get_task_status":
            return _Response(
                board,
                dict(
                    revision=board.revision,
                    survey=bool(site),
                    reference=bool(self._reference),
                    program=bool(drawing and drawing.program),
                    candidates=len(board.sites),
                    rendered=[r["view"] for r in board.renders],
                    calls_left=self._max_calls - self._calls,
                    can_authorize=False,
                ),
            )
        if name == "get_design_sdk":
            return _Response(board, SDK_NOTES)
        if name == "get_building_reference":
            mode = "landmark" if self._reference else "design"
            return _Response(
                board, dict(evidence=self._evidence, guides=guides(mode, self._topics))
            )
        if name == "get_terrain_summary":
            info = terrain_summary(site, **args) if site else {"available": False}
            if site:
                info["world_tag"] = digest([self._session, site.world.identity])[:12]
                info["can_propose_site"] = site.world.writable
            return _Response(board, info)
        if name in {"inspect_region", "find_candidate_sites"} and not site:
            raise ValueError("本次任务未提供勘测，不能假设地面已知")
        if name == "inspect_region":
            return _Response(board, _inspect_region(site, **args))
        if name in {"compile_program", "patch_program", "compile_recipe", "modify_components"}:
            return self._edit(name, args, board)
        if name == "read_program":
            source = drawing.program or compact(drawing.recipe)
            start = args["start"]
            return _Response(
                board,
                dict(
                    revision=board.revision,
                    kind="program" if drawing.program else "recipe",
                    text=source[start : start + 3000],
                    start=start,
                    length=len(source),
                ),
            )
        if name == "inspect_blueprint":
            return _Response(board, self._inspection(board, **args))
        if name == "find_candidate_sites":
            plans = board.sites or tuple(candidates(drawing.blueprint, site, limit=3))
            result = [site_summary(site, plan, i) for i, plan in enumerate(plans)]
            return _Response(
                replace(board, sites=plans), dict(revision=board.revision, sites=result)
            )
        if name == "render_blueprint":
            return self._render(board, **args)
        if name == "submit_blueprint":
            return self._submit(board, args["summary"], args["site"])
        raise ValueError("未开放此工具")

    def _render(
        self, board: _Board, *, view: str, focus: str, layer: int, site: int, revision: str
    ) -> _Response:
        # A view is reusable only inside its immutable board revision. Re-read the
        # verified artifact instead of retaining another copy of its image in RAM.
        for item in board.renders:
            if (
                item["view"] == view
                and item["layer"] == layer
                and item["focus"] == focus
                and (view != "site" or item.get("site") == site)
            ):
                png = self._artifacts.verified(item["file"])
                result = dict(
                    revision=revision,
                    view=view,
                    focus=focus,
                    layer=layer,
                    png_sha256=item["sha256"],
                    reused=True,
                )
                return _Response(board, result, png)
        if len(board.renders) >= 16:
            raise ValueError("本版预览次数已达 16")
        plan = board.sites[site] if view == "site" and site < len(board.sites) else None
        png = render(
            board.drawing,
            board.previous,
            plan,
            view=view,
            focus=focus,
            layer=layer,
            survey=self._survey,
        )
        filename = f"{revision}-{self._calls}-{view}.png"
        data = dict(
            view=view,
            focus=focus,
            layer=layer,
            file=filename,
            sha256=hashlib.sha256(png).hexdigest(),
        )
        if plan:
            data["site"] = site
        current = replace(board, renders=(*board.renders, data))
        result = dict(
            revision=revision, view=view, focus=focus, layer=layer, png_sha256=data["sha256"]
        )
        return _Response(current, result, png, {filename: png})

    def _submit(self, board: _Board, summary: str, index: int) -> _Response:
        if not summary.strip():
            raise ValueError("缺少设计说明")
        if not any(
            r["view"] in {"iso", "front", "back", "side", "top"}
            and not r["focus"]
            and r["layer"] < 0
            for r in board.renders
        ):
            raise ValueError("请先用 render_blueprint 渲染当前版本完整外观")
        plan = None
        if self._survey:
            if index >= len(board.sites):
                raise ValueError("请先查询本版候选，并选择有效 site")
            plan = board.sites[index]
        elif index:
            raise ValueError("离线设计没有候选")
        drawing = board.drawing
        bp = drawing.blueprint
        if self._baseline and bp.blocks == self._baseline.blocks:
            raise ValueError("与续改前的蓝图相同，请先按反馈修改")
        # Independently validate version, coordinates, palette, block states, packing
        # and budget. Candidate identity and plan consistency never come from a model.
        source = self._artifacts.verified(board.files["source"])
        self._artifacts.verified(board.files["report"])
        for item in board.renders:
            self._artifacts.verified(item["file"])
        packed = self._artifacts.verified(board.files["blueprint"])
        restored = Blueprint.unpack(json.loads(packed))
        if restored.version != bp.version or restored.blocks != bp.blocks:
            raise ValueError("版本或方块回读不一致")
        if plan:
            if plan.blueprint.version != bp.version or plan.world != self._survey.world:
                raise ValueError("计划版本或勘测世界已变更")
            preview = plan.preview()
            if preview.materials.keys() - plan.world.materials - {"air"}:
                raise ValueError("当前世界未支持全部材料")
        report = _review(drawing, self._reference)
        if not report["passed"]:
            raise ValueError(
                "请先修订未通过的几何检查："
                + "、".join(k for k, v in report["checks"].items() if not v)
            )
        files = dict(
            **board.files,
            revision=board.revision,
            version=bp.version,
            source_sha256=hashlib.sha256(source).hexdigest(),
            summary=summary,
            renders=list(board.renders),
            manifest=board.revision + ".manifest.json",
        )
        assembly = dict(
            components=drawing.assembly.components,
            work=drawing.assembly.work,
            connected_parts=report["metrics"]["components"],
            disconnected_cells=report["metrics"]["disconnected_cells"],
            size=bp.size,
            blocks=len(bp.blocks),
            projections={
                view: projection(drawing.assembly, view) for view in ("front", "top", "side")
            },
        )
        submission = ToolSubmission(
            bp,
            plan,
            drawing.program,
            drawing.recipe,
            report,
            files,
            board.revision,
            assembly,
            board.sites,
        )
        manifest = dict(
            **files,
            name=bp.name,
            request=self._request,
            source_kind="drawing" if drawing.program else "recipe",
            evidence=self._evidence,
            axes="XYZ +Y up -Z front",
            scale=report["metrics"].get("whole_if_full", "block"),
            components=assembly["components"],
            size=bp.size,
            materials=bp.materials,
            site=site_summary(self._survey, plan, index) if plan else None,
            review=report,
            tool_history=[e for e in self.events if e["status"] != "started"],
            world_authorized=False,
        )
        result = dict(
            revision=board.revision,
            version=bp.version,
            size=bp.size,
            blocks=len(bp.blocks),
            site=index if plan else None,
            world_authorized=False,
        )
        return _Response(
            replace(board, submission=submission),
            result,
            writes={files["manifest"]: compact(manifest).encode()},
        )
