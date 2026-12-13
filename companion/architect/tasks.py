"""Local durable design checkpoints. Execution authority never crosses a checkpoint."""

import asyncio
import json
import os
import re
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from uuid import uuid4

STAGES = {
    "requirement": "需求",
    "research": "检索建筑资料",
    "survey": "只读勘测",
    "planning": "规划尺度与构件",
    "modeling": "生成建筑",
    "selection": "场地与地基",
    "preview": "生成预览",
    "review": "校验蓝图",
    "authorization": "待玩家授权",
    "preflight": "施工预检",
    "construction": "分批施工",
    "verification": "世界回读",
    "archive": "归档",
}
DEPS = {
    "research": ["requirement"],
    "survey": ["requirement"],
    "planning": ["requirement"],
    "modeling": ["planning"],
    "selection": ["survey", "modeling"],
    "preview": ["modeling"],
    "review": ["preview"],
    "authorization": ["review", "selection"],
    "preflight": ["authorization"],
    "construction": ["preflight"],
    "verification": ["construction"],
    "archive": ["review"],
}


@dataclass
class Task:
    request: str
    backend: str
    mode: str
    height: int
    id: str = field(default_factory=lambda: uuid4().hex)
    generation: int = 0
    phase: str = "requirement"
    status: str = "pending"
    completed: list[str] = field(default_factory=list)
    feedback: list[str] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    context: dict = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    error: str = ""
    version: str = ""
    draft: dict = field(default_factory=dict)
    thread: str = ""
    updated: float = 0

    def begin(self, feedback: str = "") -> None:
        self.generation += 1
        self.status = "working"
        self.error = ""
        self.problems.clear()
        self.completed.clear()
        if feedback:
            self.feedback = [*self.feedback[-7:], feedback[:4096]]
        # Only immutable design history survives a new generation.
        self.context = {}
        self.advance("requirement")

    def advance(self, name: str) -> None:
        if name not in STAGES or not set(DEPS.get(name, ())) <= set(self.completed):
            raise ValueError("阶段的前置任务尚未完成")
        # Invalidate descendants when re-entering a completed stage.
        pending = {name}
        for stage, deps in DEPS.items():
            if pending.intersection(deps):
                pending.add(stage)
        self.completed = [s for s in self.completed if s not in pending]
        self.phase = name
        self.log("stage", STAGES[name])

    def done(self) -> None:
        if self.phase not in self.completed:
            self.completed.append(self.phase)

    def log(self, kind: str, summary: str) -> None:
        self.events = self.events[-127:] + [
            dict(at=int(time.time()), generation=self.generation, kind=kind, summary=summary[:240])
        ]

    def guard(self, generation: int) -> None:
        if generation != self.generation or self.status != "working":
            raise asyncio.CancelledError

    def directory(self, root: Path) -> Path:
        if not re.fullmatch("[a-f0-9]{32}", self.id):
            raise ValueError("任务编号无效")
        tasks = root / "tasks"
        path = tasks / self.id
        if tasks.is_symlink() or path.is_symlink():
            raise ValueError("拒绝链接工作区")
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        return path

    def save(self, root: Path) -> None:
        path = self.directory(root)
        self.updated = time.time()
        encoded = json.dumps(asdict(self), ensure_ascii=False, allow_nan=False).encode()
        if len(encoded) > 512 * 1024:
            raise ValueError("任务摘要超限")
        with tempfile.NamedTemporaryFile(dir=path, delete=False) as out:
            try:
                out.write(encoded)
                out.flush()
                os.fsync(out.fileno())
                out.close()
                os.replace(out.name, path / "state.json")
            finally:
                Path(out.name).unlink(missing_ok=True)

    @classmethod
    def read(cls, root: Path, key: str) -> "Task":
        if not re.fullmatch("[a-f0-9]{32}", key):
            raise ValueError("任务编号无效")
        path = root / "tasks" / key / "state.json"
        if (
            path.parent.parent.is_symlink()
            or path.parent.is_symlink()
            or path.is_symlink()
            or path.stat().st_size > 512 * 1024
        ):
            raise ValueError("拒绝异常检查点")
        task = cls(**json.loads(path.read_bytes()))
        if task.id != key or task.phase not in STAGES or not isinstance(task.request, str):
            raise ValueError("检查点与任务不匹配")
        if task.status == "working":
            task.status = "interrupted"
        return task

    @classmethod
    def recent(cls, root: Path) -> list["Task"]:
        result = []
        for file in (root / "tasks").glob("*/state.json"):
            try:
                result.append(cls.read(root, file.parent.name))
            except (OSError, ValueError, TypeError, RecursionError):
                continue
        return sorted(result, key=lambda t: t.updated, reverse=True)[:40]
