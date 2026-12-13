"""The workbench has one design pipeline and a separate, explicit construction entry point."""

import asyncio
import hashlib
import math
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from ..client import GameError
from ..controller import ApplicationController
from . import formats, geodata, research, voxelizer
from .archive import Archive
from .blueprint import Blueprint
from .briefing import evidence
from .design import brief, compile_overview, patch_recipe
from .executor import Controls, execute
from .game import connect
from .inspection import inspect_build
from .knowledge import guides
from .landmarks import Reference, identify, reconstruct
from .precision import evaluate, recolour, study
from .quality import review
from .site import Plan, Survey, locate, survey


@dataclass(frozen=True)
class Project:
    blueprint: Blueprint
    meta: dict
    plan: Plan | None = None
    message: str = ""
    previous: Blueprint | None = None
    activity: set[str] = field(default_factory=set, compare=False)

    survey: Survey | None = field(default=None, compare=False)
    choices: tuple[Plan, ...] = field(default=(), compare=False)
    preview: Blueprint | None = field(default=None, compare=False)

    @property
    def reference(self) -> Reference | None:
        return Reference(**self.meta["reference"]) if self.meta.get("reference") else None

    @property
    def allowed(self) -> bool:
        return bool(
            self.plan
            and not self.meta.get("draft")
            and self.plan.world.writable
            and not self.activity.intersection({"rollback_start", "verified", "reverted"})
            and not (self.preview or self.blueprint).materials.keys()
            - self.plan.world.materials
            - {"air"}
            and self.meta.get("review", {}).get("passed", True)
        )

    @property
    def reversible(self) -> bool:
        return bool(
            self.plan
            and self.plan.world.writable
            and "intent" in self.activity
            and "reverted" not in self.activity
        )


def imported(path: Path, height: int, solid: bool) -> tuple[Blueprint, dict]:
    mesh = path.suffix.lower() in {".obj", ".stl", ".glb", ".ply", ".gltf"}
    geo = path.suffix.lower() == ".geojson"
    if not mesh and not geo and path.suffix.lower() not in (".nbt", ".schem"):
        raise ValueError("请选择 NBT、Sponge v3 或支持的模型")
    limit = geodata.MAX_BYTES if geo else voxelizer.MAX_BYTES if mesh else formats.FILE_LIMIT
    if not path.is_file() or path.is_symlink() or path.stat().st_size > limit:
        raise ValueError("导入文件类型或大小不符合要求")
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if geo:
        return geodata.extrude(data, path.name, height)
    bp = (
        voxelizer.voxelize(data, path.name, height, solid=solid)
        if mesh
        else formats.decode(data, path.name)
    )
    return bp, dict(
        source=path.name,
        sha256=hashlib.sha256(data).hexdigest(),
        license="用户本地提供，未核实再分发许可",
    )


def fit(ref: Reference, height: int, site: Survey | None) -> Project:
    if ref.family == "cathedral" and ref.sources and height >= 120:
        if type(height) is not int or height > 192:
            raise ValueError("高精度教堂支持 120–192 格，建议使用 144 格")
        attempts = []
        first = None
        # Keep fine features. Smaller versions must pass the same independent audit.
        for h in (height, *(n for n in (168, 144, 132, 120) if n < height)):
            bp, meta = study(ref, h)
            meta.update(requested_height=height, attempts=attempts)
            project = Project(bp, meta)
            first = first or project
            attempt = {"height": h, "blocks": len(bp.blocks), "review": meta["review"]["passed"]}
            attempts.append(attempt)
            if not site:
                return project
            if not attempt["review"]:
                attempt["reason"] = meta["review"]["summary"]
                continue
            try:
                return replace(project, plan=locate(bp, site))
            except GameError as exc:
                attempt["reason"] = str(exc)
        return replace(first, message="未找到通过检查的高精度选址。保留原高度预览。")
    limit = height
    if site:
        limit = min(
            height,
            site.world.ceiling - min(c.y for c in site.columns.values()),
            math.floor(125 * ref.height_m / max(ref.width_m, ref.depth_m)),
        )
    error = ""
    result = None
    # Only a short deterministic scale search. Never remove terrain to fit a design.
    for h in dict.fromkeys([limit, int(limit * 0.82), int(limit * 0.64), int(limit * 0.5)]):
        try:
            bp = Blueprint(ref.name, "参数化重建", reconstruct(ref, h))
        except ValueError:
            if not site:
                raise
            continue
        quality = review(ref, bp.blocks)
        project = Project(
            bp,
            dict(
                reference=asdict(ref),
                review=quality,
                requested_height=height,
                scale=h / ref.height_m,
            ),
        )
        result = result or project
        if not site:
            return project
        if not quality["passed"]:
            error = "比例过小或特征检查未通过，保留预览"
            continue
        try:
            return replace(project, plan=locate(bp, site))
        except GameError as exc:
            error = str(exc)
    if not result:
        raise ValueError("场地或尺寸不足以保持关键特征，请更换位置或调整高度")
    return replace(result, message=error)


def _review(ref: Reference, bp: Blueprint, meta: dict) -> dict:
    if ref.family == "cathedral" and meta.get("route") in ("metric", "reference_recipe"):
        return evaluate(bp)
    if meta.get("route") == "reference_recipe":
        if bp.size[1] < 12 or any(min(p[i] for p in bp.blocks) > 0 for i in range(3)):
            return dict(
                passed=False,
                checks={"参考坐标": False},
                metrics={"size": bp.size},
                summary="需复核 · 整体需对齐原点，高度至少 12 格。",
            )
        try:
            return review(ref, bp.blocks)
        except (ValueError, KeyError, IndexError, ZeroDivisionError):
            return dict(
                passed=False,
                checks={"可测量": False},
                metrics={"size": bp.size},
                summary="当前草稿缺少完整参照面，仅供预览和修订。",
            )
    return review(ref, bp.blocks)


def _restore_recipe(bp: Blueprint, meta: dict) -> None:
    """Old transformed archives can retain their pre-transform recipe."""
    if "recipe" not in meta:
        return
    try:
        rebuilt, overview = compile_overview(bp.name, meta["recipe"])
        if rebuilt.version == bp.version:
            meta["assembly"] = overview
            return
    except (ValueError, TypeError):
        pass
    meta.pop("recipe", None)
    meta.pop("assembly", None)
    meta["edit_warning"] = "原配方与蓝图不匹配，已停用该配方的续改。"


def _revision(old: Project, operation: dict) -> dict:
    meta = {**old.meta, "revision": operation}
    for name in (
        "last_result",
        "comparison",
        "reviews",
        "attempts",
        "program",
        "artifacts",
        "thread",
        "task_id",
    ):
        meta.pop(name, None)
    return meta


class Architect:
    def __init__(self, controller: ApplicationController, archive: Archive | None = None):
        self.controller = controller
        self.archive = archive or Archive()
        self.phase = "需求"
        self._busy = asyncio.Lock()

    async def scan(self) -> Survey:
        if self.controller.get_status().simulated:
            raise GameError("模拟模式仅供离线预览")
        self.phase = "只读勘测"
        async with connect() as game:
            return await survey(game)

    async def prepare(
        self,
        mode: str,
        text: str,
        height: int,
        *,
        online: bool = False,
        use_site: bool = True,
        solid: bool = False,
        recipe: dict | None = None,
        stats: dict | None = None,
        reference: Reference | None = None,
        measured: Survey | None = None,
        draft: bool = False,
    ) -> Project:
        if not text.strip() or len(text) > 8192:
            raise ValueError("请输入有效的建筑名称或需求")
        self.phase = "检索建筑资料"
        ref = None
        if mode == "landmark":
            try:
                ref = identify(text)
            except ValueError as exc:
                if not online or "未确定" not in str(exc):
                    raise
                result = await asyncio.to_thread(research.lookup, text)
                choices = []
                for item in result["candidates"]:
                    dims = " ".join(f"{k}={v}" for k, v in item.items() if k.endswith("_m"))
                    choices.append(f"{item['label']} {dims} {item['source']}")
                raise ValueError(
                    str(exc)
                    + "\nWikidata CC0 · 候选尺寸未核实\n"
                    + ("\n".join(choices) or "没有可确认的候选")
                ) from None
        site = measured
        warning = ""
        if use_site and not site:
            try:
                site = await self.scan()
            except GameError as exc:
                warning = str(exc)
        self.phase = "规划场地与编译蓝图"
        if ref:
            project = await asyncio.to_thread(fit, ref, height, site)
        elif mode == "design":
            spec = recipe if recipe is not None else brief(text)
            bp, assembly = await asyncio.to_thread(compile_overview, text[:80], spec)
            meta = dict(recipe=spec, assembly=assembly, usage=stats or {}, description=text[:512])
            if reference:
                meta.update(
                    reference=asdict(reference),
                    evidence=evidence(reference),
                    route="reference_recipe",
                    scale=bp.size[1] / reference.height_m,
                )
                meta["review"] = await asyncio.to_thread(_review, reference, bp, meta)
            project = Project(bp, meta)
        elif mode == "import":
            bp, meta = await asyncio.to_thread(imported, Path(text), height, solid)
            project = Project(bp, meta)
        else:
            raise ValueError("未知建筑模式")
        project.meta["guides"] = guides(mode, Path(text).name if mode == "import" else text)
        if draft:
            return project
        if site and (not ref or project.plan):
            project = await self.place(project, site)
        if warning:
            project = replace(project, message=warning)
        return await self.save(project)

    async def place(
        self, project: Project, site: Survey | None = None, *, preferences: dict | None = None
    ) -> Project:
        meta = project.meta.copy()
        meta.pop("last_result", None)
        project = replace(project, activity=set(), meta=meta, preview=None, choices=(), survey=None)
        try:
            site = site or await self.scan()
            project = replace(project, survey=site)
            async with connect() as game:
                if (await game.info()).identity != site.world.identity:
                    raise GameError("勘测后世界已改变")
                for _ in range(4):
                    if site.world.terrain >= 2:
                        from .terrain import candidates

                        plans = await asyncio.to_thread(
                            candidates, project.blueprint, site, **(preferences or {})
                        )
                        plan = plans[0]
                    else:
                        plan = await asyncio.to_thread(locate, project.blueprint, site)
                        plans = [plan]
                    # A heightmap alone cannot identify an entity standing on the surface.
                    cells = await game.read(await asyncio.to_thread(plan.targets))
                    occupied = [
                        p
                        for p, b in cells.items()
                        if b.protected or b.entity or b.state != plan.original(p)
                    ]
                    if not occupied:
                        return await self.select(
                            replace(project, choices=tuple(plans), survey=site), plan
                        )
                    columns = site.columns.copy()
                    for x, _, z in occupied:
                        columns[x, z] = replace(columns[x, z], guarded=True)
                    site = replace(site, columns=columns)
                raise GameError("候选场地有实体或障碍，请换位置重新勘测")
        except GameError as exc:
            return replace(project, plan=None, message=str(exc))

    async def select(self, project: Project, plan: Plan) -> Project:
        if (
            not any(plan is p for p in project.choices)
            or project.blueprint.version != plan.blueprint.version
            or project.activity
        ):
            raise GameError("候选与蓝图不匹配，须重新勘测")
        preview = await asyncio.to_thread(plan.preview)
        await asyncio.to_thread(lambda: (plan.key, plan.count, preview.materials, preview.version))
        return replace(project, plan=plan, preview=preview, message="")

    async def save(self, project: Project) -> Project:
        self.phase = "检查结构与资料"
        bp = project.blueprint
        report = await asyncio.to_thread(inspect_build, bp.blocks)
        project = replace(project, meta={**project.meta, "structure": report})
        parent = project.previous.version if project.previous else None
        await asyncio.to_thread(self.archive.save, bp, project.meta, parent)
        self.phase = "等待授权" if project.allowed else "仅预览"
        return project

    async def revise(self, old: Project, turns: int, mirror: bool, materials: dict) -> Project:
        bp = await asyncio.to_thread(old.blueprint.transform, turns, mirror, materials)
        if bp.version == old.blueprint.version:
            raise ValueError("变换后蓝图没有变化，保留当前方案。")
        meta = _revision(old, dict(turns=turns, mirror=mirror, materials=materials))
        # A global transform bakes the geometry. Never expose stale coordinates for editing.
        for key in ("assembly", "parts", "spans", "layout", "recipe"):
            meta.pop(key, None)
        if old.reference:
            before, flipped = meta.get("orientation", (0, False))
            rotation = (turns + (-before if mirror else before)) % 4
            meta["orientation"] = [rotation, flipped ^ mirror]
            normalized = await asyncio.to_thread(
                lambda: bp.transform(-rotation).transform(mirror=flipped ^ mirror)
            )
            meta["review"] = await asyncio.to_thread(_review, old.reference, normalized, meta)
        return await self.save(
            Project(bp, meta, previous=old.blueprint, message="方案已更新，请重新勘测并授权")
        )

    async def revise_part(self, old: Project, key: str, source: str, target: str) -> Project:
        meta = _revision(old, dict(part=key, source=source, target=target))
        bp = await asyncio.to_thread(recolour, old.blueprint, meta, key, source, target)
        return await self.save(
            Project(bp, meta, previous=old.blueprint, message="局部材料已调整，请重新勘测并授权")
        )

    async def patch(self, old: Project, changes: list[dict]) -> Project:
        if not old.meta.get("recipe"):
            raise ValueError("当前蓝图不含可编辑配方")
        recipe = await asyncio.to_thread(patch_recipe, old.meta["recipe"], changes)
        return await self.redesign(old, recipe)

    async def redesign(self, old: Project, recipe: dict, usage: dict | None = None) -> Project:
        if not old.meta.get("recipe"):
            raise ValueError("需要可编辑的原始配方")
        bp, assembly = await asyncio.to_thread(compile_overview, old.blueprint.name, recipe)
        if bp.version == old.blueprint.version:
            raise ValueError("修订没有改变蓝图")
        meta = _revision(old, dict(parent=old.blueprint.version, model=usage is not None))
        meta.update(recipe=recipe, assembly=assembly, usage=usage or {})
        if old.reference:
            meta["scale"] = bp.size[1] / old.reference.height_m
            meta["review"] = await asyncio.to_thread(_review, old.reference, bp, meta)
        return await self.save(
            Project(
                bp, meta, previous=old.blueprint, message="配方已调整，请检查版本差异并重新勘测"
            )
        )

    async def reopen(
        self,
        version: str,
        parent: str | None = None,
        plan_id: str | None = None,
        *,
        task_id: str = "",
    ) -> Project:
        bp, meta = await asyncio.to_thread(self.archive.load, version)
        previous_plan = await asyncio.to_thread(self.archive.latest, version, plan_id)
        if previous_plan:
            meta = previous_plan.get("meta", meta)
            parent = previous_plan.get("parent", parent)
        elif task_id:
            source = await asyncio.to_thread(self.archive.source, version, task_id)
            meta, parent = source["meta"], source["parent"]
        elif not parent:
            parent = await asyncio.to_thread(self.archive.parent, version)
        if task_id and meta.get("task_id") != task_id:
            raise GameError("档案与当前设计任务不符")
        await asyncio.to_thread(_restore_recipe, bp, meta)
        previous = (await asyncio.to_thread(self.archive.load, parent))[0] if parent else None
        project = Project(bp, meta, previous=previous, message="本地档案 · 请勘测后重新审批")
        if prior := await asyncio.to_thread(self.archive.summary, version):
            meta["reviews"] = prior
        if previous_plan:
            key = previous_plan["key"]
            meta["last_result"] = await asyncio.to_thread(self.archive.summary, key)
            project.activity.update(await asyncio.to_thread(self.archive.phases, key))
            if self.controller.get_status().simulated:
                return project
            try:
                async with connect() as game:
                    plan = Plan.restore(bp, await game.info(), previous_plan)
                return replace(
                    project,
                    plan=plan,
                    preview=await asyncio.to_thread(plan.preview),
                    message="已恢复施工记录，执行前须重新审批",
                )
            except GameError as exc:
                return replace(project, message=str(exc))
        return project

    async def run(
        self,
        project: Project,
        approval: str,
        controls: Controls,
        rollback: bool,
        *,
        on_progress=None,
    ) -> dict:
        if not project.plan or self.controller.get_status().simulated:
            raise GameError("没有可用的真实世界施工计划")
        if not rollback and not project.allowed:
            raise GameError("无法施工，请检查权限、材料及几何报告")
        try:
            async with connect() as game:
                return await execute(
                    self.controller,
                    game,
                    project.plan,
                    approval,
                    self.archive,
                    controls,
                    rollback=rollback,
                    on_progress=on_progress,
                    task_id=project.meta.get("task_id", ""),
                )
        finally:
            # A lost response may leave an intent without a commit. Keep recovery accessible.
            project.activity.update(await asyncio.to_thread(self.archive.phases, project.plan.key))
