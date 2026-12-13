"""Coordinate read-only planning, durable drafts and explicitly approved execution."""

import asyncio
import hashlib
from dataclasses import replace
from pathlib import Path

from ..client import GameError
from . import research
from .agent import Architect, Project
from .backends import ArchitectBackend, CodexBackend, DeepSeekBackend, Design, Request
from .blueprint import digest
from .briefing import evidence
from .executor import Controls
from .inspection import inspect_build
from .landmarks import identify
from .sdk import compile_drawing, compile_program
from .site import Plan
from .tasks import STAGES, Task
from .tools import site_summary

_OPERATIONS = {
    "get_task_status": "核对任务版本与工具预算",
    "get_design_sdk": "查阅绘图语法与材料",
    "get_building_reference": "读取建筑资料与设计知识",
    "get_terrain_summary": "读取地形摘要",
    "inspect_region": "核对局部地形",
    "compile_program": "编译建筑程序",
    "compile_recipe": "编译构件配方",
    "read_program": "读取当前设计",
    "patch_program": "局部修订建筑程序",
    "modify_components": "修改指定构件",
    "inspect_blueprint": "检查结构与投影",
    "find_candidate_sites": "比较场地与地基方案",
    "render_blueprint": "渲染蓝图",
    "submit_blueprint": "提交蓝图供独立校验",
    "palette": "查询材料",
    "measure": "测量尺寸与构件",
    "select_site": "提议候选场地",
}


class Harness:
    def __init__(self, architect: Architect):
        self.agent = architect
        self.root = architect.archive.root
        self.active: Task | None = None
        self.feed: tuple[str, ...] = ()
        self.updates: tuple[str, ...] = ()
        self._owner: asyncio.Task | None = None

    def _update(self, text: str) -> None:
        self.agent.phase = text
        self.updates = (*self.updates[-39:], text)

    def _stage(self, task: Task, phase: str, *, previous_ok: bool = True) -> None:
        if previous_ok:
            task.done()
        task.advance(phase)
        self._update(STAGES[phase])

    def _event(self, task: Task, generation: int, event: dict) -> None:
        if (
            self.active is not task
            or task.generation != generation
            or task.status != "working"
            or self._owner
            and self._owner.cancelling()
        ):
            return
        kind = event.get("type", "")
        if "tool" in event:
            name = _OPERATIONS.get(event["tool"], "建筑工具")
            state = event.get("status")
            result = event.get("result") or {}
            if state == "started":
                message = "正在" + name
            elif state == "failed":
                message = name + "未通过"
            elif "candidates" in result:
                message = f"找到 {result['candidates']} 个候选场地，尚未授权"
            elif result.get("reused"):
                message = "已读取本版相同视角的预览"
            elif result.get("version"):
                message = f"已编译草稿，共 {result['blocks']:,} 格"
            else:
                message = "已" + name
            summary = (
                f"{event['tool']} · {event.get('status', '')} · {event.get('duration_ms', 0)} ms"
            )
            if event.get("code"):
                summary += " · " + str(event["code"])[:32]
            task.log("tool", summary)
            task.events[-1]["revision"] = event.get("revision", "")
            if event.get("result"):
                task.events[-1]["result"] = event["result"]
                if event["result"].get("version") and event["status"] == "completed":
                    task.mark(compiled=True)
                    task.draft = dict(
                        generation=generation,
                        revision=event["revision"],
                        version=event["result"]["version"],
                        source_sha256=event["result"].get("source_sha256"),
                    )
                    task.save(self.root)
        elif kind == "thread/ready":
            task.thread = event["thread_id"]
            summary = message = "Codex 会话已连接"
            task.log("thread", summary)
            task.save(self.root)
        elif kind in {
            "turn/started",
            "turn/completed",
            "image/skipped",
            "thread/compacted",
            "turn/plan/updated",
            "error",
            "model/completed",
        }:
            summary = kind
            task.log("model" if kind == "model/completed" else "codex", kind)
            if kind in ("turn/completed", "model/completed"):
                task.mark(inference=True)
            message = {
                "turn/started": "Codex 正在设计",
                "turn/completed": "Codex 回合完成，正在核对交付",
                "model/completed": "已收到模型结果，正在核对配方",
                "image/skipped": "当前模型不支持图片，已改用文字与几何检查",
                "thread/compacted": "已压缩会话上下文",
                "turn/plan/updated": "已更新设计计划",
                "error": "Codex 正在重试连接",
            }[kind]
        else:
            return
        self._update(message)
        self.feed = (*self.feed[-39:], summary)

    async def recover(self, key: str) -> Project:
        """Recover only a compiled drawing. Never infer a submission, approval or placement."""
        if self.agent._busy.locked():
            raise GameError("已有建筑任务正在执行")
        async with self.agent._busy:
            return await self._recover(key)

    async def _recover(self, key: str) -> Project:
        task = Task.read(self.root, key)
        if task.draft and task.backend == "codex" and task.thread:
            try:
                project = await asyncio.to_thread(self._recover_drawing, task)
            except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError):
                if not task.version:
                    raise ValueError("草稿文件缺失、损坏或版本不兼容，已保留原文件") from None
                prior = await self.agent.reopen(task.version, plan_id="", task_id=task.id)
                return replace(
                    prior, message="最近草稿无法核验，已打开上次交付版。请保留草稿并另行设计。"
                )
            project.meta["structure"] = await asyncio.to_thread(
                inspect_build, project.blueprint.blocks
            )
            task.log("recover", "重编译最近完整草稿，仅供检查和续改")
            task.status = "draft"
            task.save(self.root)
            return project
        if not task.version:
            raise ValueError("没有可恢复的设计")
        return await self.agent.reopen(
            task.version, plan_id=task.context.get("plan", ""), task_id=task.id
        )

    def _recover_drawing(self, task: Task) -> Project:
        import json
        import re

        from .blueprint import Blueprint

        workspace = task.directory(self.root) / "workspace"
        if workspace.is_symlink() or workspace.is_junction():
            raise ValueError("拒绝链接工作区")

        def read(path: Path, limit: int) -> bytes:
            if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
                raise ValueError("拒绝异常文件")
            with path.open("rb") as file:
                data = file.read(limit + 1)
            if len(data) > limit:
                raise ValueError("草稿超限")
            return data

        revision = task.draft["revision"]
        if not re.fullmatch("[a-f0-9]{24}", revision):
            raise ValueError("无效草稿编号")
        latest = workspace / (revision + ".blueprint.json")
        bp = Blueprint.unpack(json.loads(read(latest, 5 << 20)))
        if bp.version != task.draft["version"]:
            raise ValueError("草稿摘要已改变")
        path = workspace / (revision + ".drawing.txt")
        is_program = path.exists()
        source = read(path if is_program else workspace / (revision + ".recipe.json"), 128 << 10)
        if (
            task.draft.get("source_sha256")
            and hashlib.sha256(source).hexdigest() != task.draft["source_sha256"]
        ):
            raise ValueError("草稿源码已改变")
        if is_program:
            drawing = compile_program(bp.name, source.decode("utf8"))
        else:
            drawing = compile_drawing(bp.name, json.loads(source))
        if bp.version != drawing.blueprint.version:
            raise ValueError("草稿与原程序不一致")
        meta = dict(
            backend="codex",
            task_id=task.id,
            mode=task.mode,
            generation=task.generation,
            draft=True,
            program=drawing.program,
            revision=revision,
            request=task.request[:1024],
        )
        if drawing.recipe:
            meta["recipe"] = drawing.recipe
        return Project(bp, meta, message="未提交草稿 · 只读预览，请用反馈继续原会话")

    async def design(self, backend: ArchitectBackend, req: Request) -> Project:
        if self.agent._busy.locked():
            raise GameError("已有建筑任务正在执行")
        if not req.text.strip() or len(req.text) > 8192:
            raise ValueError("请输入有效的建筑需求")
        if req.mode not in {"landmark", "design", "import"}:
            raise ValueError("未知建筑任务类型")
        if type(req.height) is not int or not 1 <= req.height <= 512:
            raise ValueError("建筑目标高度无效")
        if req.mode == "import" and backend.name != "offline":
            raise ValueError("本地文件仅供离线导入")
        if req.prior and req.prior.reversible and "verified" not in req.prior.activity:
            raise GameError("请先完成或回滚该施工计划，再续改")
        if isinstance(backend, (DeepSeekBackend, CodexBackend)):
            # Pin settings before the first await (including optional field survey).
            backend = replace(backend, config=backend.config.copy())
        async with self.agent._busy:
            if req.resume:
                task = Task.read(self.root, req.resume)
                if (
                    task.backend != backend.name
                    or task.mode != req.mode
                    or task.draft.get("version", task.version)
                    != (req.prior.blueprint.version if req.prior else "")
                    or req.prior
                    and req.prior.meta.get("task_id") != task.id
                    or task.draft
                    and (
                        not req.prior
                        or req.prior.meta.get("revision") != task.draft.get("revision")
                    )
                    or backend.name == "codex"
                    and not task.thread
                ):
                    raise ValueError("任务或版本已变，请先打开最新设计")
                task.begin(req.text)
            else:
                text = Path(req.text).name if req.mode == "import" else req.text
                task = Task(text, backend.name, req.mode, req.height)
                task.begin()
            self.active = task
            self._owner = asyncio.current_task()
            self.feed = ()
            self.updates = ()
            task.context["intent"] = {
                "mode": req.mode,
                "revision": bool(req.prior),
                "height": req.height,
                "survey": req.survey,
                "image": bool(req.image),
            }
            try:
                task.save(self.root)
                return await self._design(task, backend, req)
            except (Exception, asyncio.CancelledError) as exc:
                cancelled = (
                    isinstance(exc, asyncio.CancelledError)
                    or getattr(exc, "code", "") == "cancelled"
                )
                task.status = "cancelled" if cancelled else "failed"
                task.error = getattr(exc, "code", type(exc).__name__)
                task.context["failure"] = {
                    "stage": task.phase,
                    "code": task.error,
                    "recovery": (
                        "draft"
                        if task.draft
                        else "archive"
                        if task.version
                        else "resume"
                        if task.thread
                        else "request"
                    ),
                }
                self._update("设计已取消" if cancelled else "设计未交付")
                task.log(task.status, task.error)
                if hasattr(exc, "stats"):
                    task.context["usage"] = exc.stats
                task.save(self.root)
                raise
            finally:
                self.active = None
                self._owner = None

    async def _design(self, task: Task, backend: ArchitectBackend, req: Request) -> Project:
        generation = task.generation
        self._stage(task, "research")
        ref = req.prior.reference if req.prior else None
        if req.mode == "landmark" and not ref:
            try:
                ref = identify(task.request)
            except ValueError as error:
                if "多个" in str(error) or "尺寸必须" in str(error):
                    raise
        if ref:
            task.context["evidence"] = evidence(ref)
            self._update(f"已核对{ref.name}的本地资料" if ref.sources else "使用用户提供的尺寸")
        if req.online and req.mode == "landmark" and backend.name != "offline":
            try:
                if ref and ref.photo and not req.image:
                    req = replace(req, image=await asyncio.to_thread(research.fetch_photo, ref))
                elif not ref:
                    task.context["unverified_candidates"] = await asyncio.to_thread(
                        research.lookup, task.request
                    )
            except (OSError, ValueError):
                task.problems.append("联网资料未取得，仅使用本地证据")
        site = None
        if req.survey:
            self._stage(task, "survey")
            try:
                site = await self.agent.scan()
                stats = await asyncio.to_thread(lambda: site.stats)
                task.context.update(
                    world=digest(site.world.identity),
                    dimension=site.world.dimension,
                    survey=stats,
                )
                self._update(f"勘测已完成，读取 {stats['known']:,} 列地形")
            except GameError as exc:
                task.problems.append(str(exc)[:250])
                if backend.name != "offline":
                    raise GameError(f"{exc}。请重新勘测，或关闭自动勘测后设计。") from None
                self._update("未取得地形，继续生成离线预览")
        self._stage(task, "planning", previous_ok=not req.survey or site is not None)
        workspace = task.directory(self.root) / "workspace"
        if workspace.is_symlink() or workspace.is_junction():
            raise ValueError("拒绝链接工作区")
        workspace.mkdir(mode=0o700, exist_ok=True)
        design = Design(
            self.agent,
            req,
            task,
            workspace,
            site,
            ref,
            lambda event: self._event(task, generation, event),
        )
        task.save(self.root)
        self._stage(task, "modeling")
        result = await backend.design(design)
        if self._owner and self._owner.cancelling():
            raise asyncio.CancelledError
        task.guard(generation)
        task.mark(blueprint=True)
        if result.meta.get("recipe") or result.meta.get("program"):
            task.mark(compiled=True)
        self._update(f"已生成蓝图，共 {len(result.blueprint.blocks):,} 格")
        result.meta.update(
            backend=backend.name,
            task_id=task.id,
            generation=generation,
            request=task.request[:1024],
            mode=task.mode,
        )
        if "unverified_candidates" in task.context:
            result.meta["unverified_candidates"] = task.context["unverified_candidates"]
        if site:
            self._stage(task, "selection")
            if result.plan and backend.name in {"economy", "codex"}:
                # Preserve the model's explicit choice. Never substitute another site silently.
                result = await self.agent.select(
                    replace(result, plan=None, survey=site), result.plan
                )
            elif result.meta.get("review", {}).get("passed", True):
                result = await self.agent.place(result, site)
            else:
                result = replace(result, survey=site)
            if result.plan:
                self._binding(task, result)
                self._update(f"已核对 {len(result.choices)} 个候选场地，尚未授权")
            else:
                task.problems.append(result.message)
        elif task.problems:
            result = replace(result, message=task.problems[-1])
        self._stage(task, "preview", previous_ok=not site or result.plan is not None)
        bp = result.blueprint
        task.context.update(
            size=bp.size,
            scale=result.meta.get("scale"),
            components=list(result.meta.get("assembly", {}).get("components", {}))[:128],
            parts=list(result.meta.get("parts", {}))[:128],
            blocks=len(bp.blocks),
        )
        self._stage(task, "review")
        task.guard(generation)
        if req.prior and req.prior.meta.get("draft") and result.previous:
            # Archive a draft only as a distinct parent of an approved design.
            await asyncio.to_thread(self.agent.archive.save, req.prior.blueprint, req.prior.meta)
        result = await self.agent.save(result)
        task.guard(generation)
        task.done()
        task.mark(reviewed=True)
        if "passed" in result.meta.get("review", {}):
            task.mark(review_passed=result.meta["review"]["passed"])
        task.context["review"] = result.meta.get("review", {}).get(
            "summary", result.meta["structure"]["summary"]
        )
        if result.allowed:
            task.advance("authorization")
        else:
            task.advance("archive")
            task.done()
        task.version = bp.version
        task.draft = {}
        task.status = "review" if result.allowed else "preview"
        self._update("等待审核施工计划" if result.allowed else "蓝图仅供预览")
        task.save(self.root)
        return result

    @staticmethod
    def _binding(task: Task, project: Project) -> None:
        if project.plan and project.survey:
            site = project.survey
            task.context.update(
                world=digest(site.world.identity),
                dimension=site.world.dimension,
                survey=site.stats,
                plan=project.plan.key,
                orientation=project.plan.turns * 90,
                candidates=[site_summary(site, p, i) for i, p in enumerate(project.choices)],
            )

    async def select(
        self, project: Project, plan: Plan | None = None, preferences: dict | None = None
    ) -> Project:
        if self.agent._busy.locked():
            raise GameError("已有建筑任务正在执行")
        if project.meta.get("draft"):
            raise GameError("未提交草稿只可预览和续改")
        if project.reversible and "verified" not in project.activity:
            raise GameError("请先完成或回滚已有施工计划")
        async with self.agent._busy:
            result = await (
                self.agent.select(project, plan)
                if plan
                else self.agent.place(project, preferences=preferences)
            )
            if key := project.meta.get("task_id"):
                task = Task.read(self.root, key)
                if task.version != project.blueprint.version or task.draft:
                    # Branch a historical redeployment. Do not move the active model thread.
                    task = Task(task.request, "offline", task.mode, project.blueprint.size[1])
                    task.begin()
                    task.version = project.blueprint.version
                    result = replace(
                        result,
                        meta={
                            **result.meta,
                            "origin_task": key,
                            "task_id": task.id,
                            "generation": task.generation,
                        },
                    )
                    await asyncio.to_thread(
                        self.agent.archive.save,
                        result.blueprint,
                        result.meta,
                        result.previous.version if result.previous else None,
                    )
                for k in ("plan", "candidates", "orientation", "world", "dimension", "survey"):
                    task.context.pop(k, None)
                task.clear_execution()
                task.completed = [s for s in task.completed if s not in {"survey", "selection"}]
                if result.survey:
                    task.completed.append("survey")
                if result.plan:
                    task.completed.append("selection")
                self._binding(task, result)
                task.status = "review" if result.allowed else "preview"
                task.phase = "authorization" if result.allowed else "selection"
                task.log("site", "重新选址，原审批失效")
                task.save(self.root)
            return result

    async def execute(
        self, project: Project, approval: str, controls: Controls, rollback: bool
    ) -> dict:
        plan = project.plan
        if not plan or approval != plan.approval(rollback) or self.agent._busy.locked():
            raise GameError("施工授权已失效或任务繁忙")
        async with self.agent._busy:
            key = project.meta.get("task_id")
            if not key:
                return await self.agent.run(project, approval, controls, rollback)
            task = Task.read(self.root, key)
            stale = (
                task.version != project.blueprint.version or task.context.get("plan") != plan.key
            )
            if stale and not rollback:
                raise GameError("设计版本或场地已变，请重新勘测并审批")
            if stale:
                # Undoing a historical deployment is tracked by its plan in Archive.
                # Do not overwrite the live task's status, plan or revision with an old receipt.
                return await self.agent.run(project, approval, controls, rollback)
            task.clear_execution()
            task.context["execution"] = "rollback" if rollback else "build"
            task.mark(approved=True)
            task.completed.append("authorization")
            task.log("decision", "玩家批准回滚" if rollback else "玩家批准当前计划")
            task.status = "working"
            task.error = ""
            task.phase = "preflight"
            task.save(self.root)

            def progress(phase: str, count: int, total: int) -> None:
                name = {
                    "预检": "preflight",
                    "施工": "construction",
                    "回滚": "construction",
                    "回读验收": "verification",
                }.get(phase)
                if name and task.phase != name:
                    task.done()
                    task.phase = name
                    task.log("stage", STAGES[name])
                task.context["progress"] = [phase, count, total]
                if name == "verification" and total and count == total:
                    task.mark(applied=True)

            try:
                receipt = await self.agent.run(
                    project, approval, controls, rollback, on_progress=progress
                )
                task.status = receipt["phase"]
                if task.status in ("verified", "reverted"):
                    expected = "reverted" if rollback else "verified"
                    checked = len(plan.blueprint.blocks) + len(plan.foundation) + len(plan.approach)
                    if (
                        task.status != expected
                        or receipt.get("mismatches") != 0
                        or receipt.get("checked") != checked
                    ):
                        raise GameError("回读凭据不完整，请核对施工档案")
                    task.mark(applied=True, **{expected: True})
                    task.done()
                    task.phase = "archive"
                    task.done()
                return receipt
            except (Exception, asyncio.CancelledError) as exc:
                task.status = "interrupted"
                task.error = type(exc).__name__
                raise
            finally:
                task.log("execution", task.status)
                task.save(self.root)
