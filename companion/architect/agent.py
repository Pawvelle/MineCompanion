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
from .design import brief, compile_recipe
from .executor import Controls, execute
from .game import connect
from .inspection import inspect_build
from .knowledge import guides
from .landmarks import Reference, identify, reconstruct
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

    @property
    def reference(self) -> Reference | None:
        return Reference(**self.meta["reference"]) if self.meta.get("reference") else None

    @property
    def allowed(self) -> bool:
        return bool(
            self.plan
            and self.plan.world.writable
            and not self.activity.intersection({"rollback_start", "verified", "reverted"})
            and not self.blueprint.materials.keys() - self.plan.world.materials - {"air"}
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


class Architect:
    def __init__(self, controller: ApplicationController, archive: Archive | None = None):
        self.controller = controller
        self.archive = archive or Archive()
        self.phase = "需求"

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
        site = None
        warning = ""
        if use_site:
            try:
                site = await self.scan()
            except GameError as exc:
                warning = str(exc)
        self.phase = "规划场地与编译蓝图"
        if ref:
            project = await asyncio.to_thread(fit, ref, height, site)
        elif mode == "design":
            spec = recipe if recipe is not None else brief(text)
            bp = await asyncio.to_thread(compile_recipe, text[:80], spec)
            project = Project(bp, dict(recipe=spec, usage=stats or {}, description=text[:512]))
        elif mode == "import":
            bp, meta = await asyncio.to_thread(imported, Path(text), height, solid)
            project = Project(bp, meta)
        else:
            raise ValueError("未知建筑模式")
        project.meta["guides"] = guides(mode, Path(text).name if mode == "import" else text)
        if site and (not ref or project.plan):
            project = await self.place(project, site)
        if warning:
            project = replace(project, message=warning)
        return await self.save(project)

    async def place(self, project: Project, site: Survey | None = None) -> Project:
        meta = project.meta.copy()
        meta.pop("last_result", None)
        project = replace(project, activity=set(), meta=meta)
        try:
            site = site or await self.scan()
            async with connect() as game:
                if (await game.info()).identity != site.world.identity:
                    raise GameError("勘测后世界已改变")
                for _ in range(4):
                    plan = await asyncio.to_thread(locate, project.blueprint, site)
                    # A heightmap alone cannot identify an entity standing on the surface.
                    cells = await game.read(plan.targets())
                    occupied = [
                        p for p, b in cells.items() if b.protected or b.entity or b.state != "air"
                    ]
                    if not occupied:
                        return replace(project, plan=plan, message="")
                    columns = site.columns.copy()
                    for x, _, z in occupied:
                        columns[x, z] = replace(columns[x, z], guarded=True)
                    site = replace(site, columns=columns)
                raise GameError("候选场地有实体或障碍，请换位置重新勘测")
        except GameError as exc:
            return replace(project, plan=None, message=str(exc))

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
        meta = {**old.meta, "revision": dict(turns=turns, mirror=mirror, materials=materials)}
        for field_name in ("last_result", "comparison", "reviews"):
            meta.pop(field_name, None)
        if old.reference:
            before, flipped = meta.get("orientation", (0, False))
            rotation = (turns + (-before if mirror else before)) % 4
            meta["orientation"] = [rotation, flipped ^ mirror]
            normalized = await asyncio.to_thread(
                lambda: bp.transform(-rotation).transform(mirror=flipped ^ mirror)
            )
            meta["review"] = await asyncio.to_thread(review, old.reference, normalized.blocks)
        return await self.save(
            Project(bp, meta, previous=old.blueprint, message="方案已更新，请重新勘测并授权")
        )

    async def reopen(
        self, version: str, parent: str | None = None, plan_id: str | None = None
    ) -> Project:
        bp, meta = await asyncio.to_thread(self.archive.load, version)
        previous_plan = await asyncio.to_thread(self.archive.latest, version, plan_id)
        if previous_plan:
            meta = previous_plan.get("meta", meta)
            parent = previous_plan.get("parent", parent)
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
                return replace(project, plan=plan, message="已恢复施工记录，执行前须重新审批")
            except GameError as exc:
                return replace(project, message=str(exc))
        return project

    async def run(
        self, project: Project, approval: str, controls: Controls, rollback: bool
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
                )
        finally:
            # A lost response may leave an intent without a commit. Keep recovery accessible.
            project.activity.update(await asyncio.to_thread(self.archive.phases, project.plan.key))
