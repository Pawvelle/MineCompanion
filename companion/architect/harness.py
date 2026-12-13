"""Coordinate read-only planning, durable drafts and explicitly approved execution."""

import asyncio
from dataclasses import replace
from pathlib import Path

from ..client import GameError
from .agent import Architect, Project
from .backends import ArchitectBackend, Design, Request
from .blueprint import digest
from .briefing import evidence
from .executor import Controls
from .landmarks import identify
from .site import Plan
from .tasks import STAGES, Task
from .terrain import candidates
from .tools import site_summary


class Harness:
    def __init__(self, architect: Architect):
        self.agent = architect
        self.root = architect.archive.root
        self.active: Task | None = None
        self.feed: tuple[str, ...] = ()

    def _stage(self, task: Task, phase: str) -> None:
        task.done()
        task.advance(phase)
        self.agent.phase = STAGES[phase]

    def _event(self, task: Task, generation: int, event: dict) -> None:
        if self.active is not task or task.generation != generation or task.status != "working":
            return
        kind = event.get("type", "")
        if "tool" in event:
            summary = (
                f"{event['tool']} · {event.get('status', '')} · {event.get('duration_ms', 0)} ms"
            )
            if event.get("code"):
                summary += " · " + str(event["code"])[:32]
            task.log("tool", summary)
            task.events[-1]["revision"] = event.get("revision", "")
            if event.get("result"):
                task.events[-1]["result"] = event["result"]
        elif kind == "thread/ready":
            task.thread = event["thread_id"]
            summary = "Codex 会话已连接"
            task.log("thread", summary)
            task.save(self.root)
        elif kind in {"turn/started", "turn/completed", "image/skipped", "thread/compacted"}:
            summary = kind
            task.log("codex", kind)
        elif kind == "item/agentMessage/delta":
            # Public text only, ephemeral and bounded. Never forward reasoning or wire frames.
            self.agent.phase = "Codex · " + str(event.get("text", ""))[:72]
            return
        else:
            return
        self.agent.phase = summary
        self.feed = (*self.feed[-39:], summary)

    async def recover(self, key: str) -> Project:
        """Recover only a compiled drawing. Never infer a submission, approval or placement."""
        task = Task.read(self.root, key)
        if task.version:
            project = await self.agent.reopen(task.version)
            if project.meta.get("task_id") != key:
                raise GameError("当前版本已有其他来源，请在档案中核对原始任务")
            return project
        if task.backend != "codex" or not task.thread:
            raise ValueError("没有可恢复的设计")
        project = await asyncio.to_thread(self._recover_drawing, task)
        project = await self.agent.save(project)
        task.version = project.blueprint.version
        task.log("recover", "重编译最近完整草稿，仅供检查和续改")
        task.status = "draft"
        task.save(self.root)
        return project

    def _recover_drawing(self, task: Task) -> Project:
        import json
        import re

        from .blueprint import Blueprint
        from .sdk import compile_drawing, compile_program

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

        files = [
            f
            for f in workspace.glob("*.blueprint.json")
            if re.fullmatch(r"[0-9a-f]{24}\.blueprint\.json", f.name)
        ]
        if not files:
            raise ValueError("没有已编译草稿，请从任务记录继续")
        latest = max(files, key=lambda f: f.lstat().st_mtime_ns)
        bp = Blueprint.unpack(json.loads(read(latest, 5 << 20)))
        revision = latest.name.split(".")[0]
        path = workspace / (revision + ".drawing.txt")
        if path.exists():
            drawing = compile_program(bp.name, read(path, 128 << 10).decode("utf8"))
        else:
            recipe = json.loads(read(workspace / (revision + ".recipe.json"), 128 << 10))
            drawing = compile_drawing(bp.name, recipe)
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
        if req.mode == "import" and backend.name != "offline":
            raise ValueError("本地文件仅供离线导入")
        async with self.agent._busy:
            if req.resume:
                task = Task.read(self.root, req.resume)
                if (
                    task.backend != backend.name
                    or task.mode != req.mode
                    or task.version != (req.prior.blueprint.version if req.prior else "")
                ):
                    raise ValueError("任务或版本已变，请先打开最新设计")
                task.begin(req.text)
            else:
                text = Path(req.text).name if req.mode == "import" else req.text
                task = Task(text, backend.name, req.mode, req.height)
                task.begin()
            self.active = task
            self.feed = ()
            try:
                task.save(self.root)
                return await self._design(task, backend, req)
            except (Exception, asyncio.CancelledError) as exc:
                task.status = "cancelled" if isinstance(exc, asyncio.CancelledError) else "failed"
                task.error = getattr(exc, "code", type(exc).__name__)
                task.log(task.status, task.error)
                if hasattr(exc, "stats"):
                    task.context["usage"] = exc.stats
                task.save(self.root)
                raise
            finally:
                self.active = None

    async def _design(self, task: Task, backend: ArchitectBackend, req: Request) -> Project:
        generation = task.generation
        self._stage(task, "research")
        ref = req.prior.reference if req.prior else None
        if req.mode != "import" and not ref:
            try:
                ref = identify(task.request)
            except ValueError:
                pass
        if ref:
            task.context["evidence"] = evidence(ref)
        site = None
        if req.survey:
            self._stage(task, "survey")
            try:
                site = await self.agent.scan()
                task.context.update(
                    world=digest(site.world.identity),
                    dimension=site.world.dimension,
                    survey=site.stats,
                )
            except GameError as exc:
                task.problems.append(str(exc)[:250])
                if backend.name != "offline":
                    raise GameError("请连接真实游戏，或取消自动勘测后离线预览") from None
        self._stage(task, "planning")
        workspace = task.directory(self.root) / "workspace"
        if workspace.is_symlink():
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
        task.guard(generation)
        result.meta.update(
            backend=backend.name,
            task_id=task.id,
            generation=generation,
            request=task.request[:1024],
            mode=task.mode,
        )
        if site:
            self._stage(task, "selection")
            if result.plan and backend.name == "codex":
                # Preserve the model's explicit choice. Never substitute another site silently.

                plan = result.plan
                other = await asyncio.to_thread(candidates, result.blueprint, site)
                plans = (
                    plan,
                    *(p for p in other if (p.origin, p.turns) != (plan.origin, plan.turns)),
                )
                result = await self.agent.select(replace(result, choices=plans, survey=site), plan)
            elif not result.meta.get("attempts") or result.plan:
                result = await self.agent.place(result, site)
            else:
                result = replace(result, survey=site)
            if result.plan:
                self._binding(task, result)
            else:
                task.problems.append(result.message)
        elif task.problems:
            result = replace(result, message=task.problems[-1])
        self._stage(task, "preview")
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
        result = await self.agent.save(result)
        task.guard(generation)
        task.done()
        task.context["review"] = result.meta.get("review", {}).get(
            "summary", result.meta["structure"]["summary"]
        )
        if result.allowed:
            task.advance("authorization")
        else:
            task.advance("archive")
            task.done()
        task.version = bp.version
        task.status = "review" if result.allowed else "preview"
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

    async def select(self, project: Project, plan: Plan | None = None) -> Project:
        result = await (self.agent.select(project, plan) if plan else self.agent.place(project))
        if key := project.meta.get("task_id"):
            task = Task.read(self.root, key)
            if task.version == project.blueprint.version:
                for k in ("plan", "candidates", "orientation", "world", "dimension", "survey"):
                    task.context.pop(k, None)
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
            if not rollback and (
                task.version != project.blueprint.version or task.context.get("plan") != plan.key
            ):
                raise GameError("设计版本或场地已变，请重新勘测并审批")
            task.log("decision", "玩家批准回滚" if rollback else "玩家批准当前计划")
            task.status = "working"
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

            try:
                receipt = await self.agent.run(
                    project, approval, controls, rollback, on_progress=progress
                )
                task.status = receipt["phase"]
                if task.status in ("verified", "reverted"):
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
