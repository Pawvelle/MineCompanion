"""Inspect a local part without replacing the workbench blueprint or its approval."""

import asyncio
import json
import math
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from companion.architect.blueprint import PALETTE
from companion.architect.precision import EmptyDetail

from .architect_view import Camera, Scene, Viewport

if TYPE_CHECKING:
    from .architect import Workbench


_VIEWS = {
    "斜视": (0.55, 0.32),
    "正面": (0, 0),
    "侧面": (math.pi / 2, 0),
    "背面": (math.pi, 0),
    "俯视": (0, math.pi / 2),
}


def _changes(text: str, key: str, original: dict) -> dict:
    def unique(pairs):
        if len(pairs) != len(dict(pairs)):
            raise ValueError("同一个字段只能填写一次。")
        return dict(pairs)

    if len(text) > 65536:
        raise ValueError("单个构件的 JSON 过长。")
    try:
        values = json.loads(text, object_pairs_hook=unique)
    except (json.JSONDecodeError, RecursionError):
        raise ValueError("请输入有效的 JSON 对象。") from None
    try:
        json.dumps(values, allow_nan=False)
    except (ValueError, RecursionError):
        raise ValueError("字段值必须是有限的 JSON 数据。") from None
    if not isinstance(values, dict) or values.get("id", key) != key:
        raise ValueError("只能修改当前构件，不能更改 id。")
    changes = {k: v for k, v in values.items() if k not in original or v != original[k]}
    if not changes:
        raise ValueError("没有修改字段。省略的字段将保留原值。")
    return changes | {"id": key}


def _label(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def _materials(box: QComboBox, names: list[str]) -> None:
    for name in names:
        tile = QPixmap(16, 16)
        tile.fill(QColor("#" + PALETTE.get(name, "8b8991")))
        box.addItem(QIcon(tile), name)


class PartDialog(QDialog):
    def __init__(self, workbench: "Workbench", parts: dict):
        super().__init__(workbench)
        self.setObjectName("content")
        self.setWindowTitle("构件特写与修改")
        self.resize(760, 460)
        self.workbench = workbench
        self.project = workbench.project
        self.job = None
        self.parts = parts
        self.masonry = bool(self.project.meta.get("parts"))
        self.specs = {
            item["id"]: item
            for item in (self.project.meta.get("recipe") or {}).get("parts", [])
            if item.get("id")
        }
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        layout.addLayout(header)
        self.choice = QComboBox()
        self.choice.setAccessibleName("选择构件")
        for key, part in parts.items():
            self.choice.addItem(f"{part.get('label') or part.get('shape', '')}  ·  {key}", key)
        self.angle = QComboBox()
        self.angle.setAccessibleName("特写视角")
        self.angle.addItems(list(_VIEWS))
        header.addWidget(self.choice, 1)
        header.addWidget(self.angle)
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        self.view = Viewport(workbench.worker)
        body.addWidget(self.view, 3)
        edit = QVBoxLayout()
        body.addLayout(edit, 2)
        self.summary = _label("")
        edit.addWidget(self.summary)
        if self.masonry:
            edit.addWidget(_label("只替换归属于该构件的方块。另存后查看新方案和版本差异。"))
            form = QFormLayout()
            self.old, self.new = QComboBox(), QComboBox()
            self.new.addItem("保持材料")
            _materials(self.new, sorted(PALETTE))
            form.addRow("原材料", self.old)
            form.addRow("替换为", self.new)
            edit.addLayout(form)
            self.count = _label("")
            edit.addWidget(self.count)
            self.old.currentTextChanged.connect(self.show_count)
            edit.addStretch()
        else:
            edit.addWidget(_label("特写取第一处实例及邻格。填写要更新的 JSON 字段，省略项保留。"))
            self.editor = QPlainTextEdit()
            self.editor.setAccessibleName("构件 JSON")
            edit.addWidget(self.editor, 1)
        self.status = _label("")
        layout.addWidget(self.status)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        footer.addWidget(_label("仅另存所选构件的修改，不会写入游戏。"), 1)
        close = QPushButton("关闭")
        close.clicked.connect(self.reject)
        self.save = QPushButton("另存新方案")
        self.save.setObjectName("primary")
        self.save.clicked.connect(self.submit)
        footer.addWidget(close)
        footer.addWidget(self.save)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.choice.currentIndexChanged.connect(self.select)
        self.angle.currentIndexChanged.connect(self.orient)
        self.select()

    def orient(self) -> None:
        yaw, pitch = _VIEWS[self.angle.currentText()]
        self.view.camera = Camera(yaw=yaw, pitch=pitch, relief=True)
        self.view.change()

    def show_count(self, name: str) -> None:
        materials = self.parts[self.choice.currentData()].get("materials", {})
        n = materials.get(name, 0)
        self.count.setText(f"所选材料 {n:,} 格，共 {sum(materials.values()):,} 格")

    def select(self) -> None:
        key = self.choice.currentData()
        part = self.parts[key]
        self.summary.setText("范围 " + str(part.get("bounds", "未知")))
        if self.masonry:
            self.old.clear()
            _materials(self.old, sorted(part.get("materials", {})))
            self.new.setCurrentIndex(0)
        else:
            spec = self.specs.get(key)
            self.summary.setText(
                f"{self.summary.text()}\n共 {part.get('copies', 1)} 处，修改会影响所有实例。"
            )
            self.editor.setReadOnly(not spec)
            self.editor.setPlainText(json.dumps(spec, ensure_ascii=False, indent=2) if spec else "")
        self.save.setEnabled(False)
        self.status.setText("正在提取构件…")
        self.view.scene = self.view.frame = None
        self.view.update()
        if not self.job:
            self.extract()

    def extract(self) -> None:
        from companion.architect.precision import detail

        self.pending = self.choice.currentData()
        self.job = self.workbench.worker.submit(
            asyncio.to_thread, detail, self.project.blueprint, self.project.meta, self.pending
        )
        self.timer.start(40)

    def poll(self) -> None:
        if not self.job.done():
            return
        self.timer.stop()
        task, self.job = self.job, None
        if self.pending != self.choice.currentData():
            # Coalesce fast selection changes and never show a previous component's frame.
            self.extract()
            return
        if (
            not task.cancelled()
            and isinstance(task.exception(), EmptyDetail)
            and not self.masonry
            and self.pending in self.specs
        ):
            self.status.setText("此处没有可见方块，仍可调整构件声明。")
            self.save.setEnabled(True)
            return
        if task.cancelled() or task.exception():
            self.status.setText("无法提取该构件，请核对蓝图和构件索引。")
            return
        bp = task.result()
        self.view.show_scene(Scene(bp))
        self.orient()
        editable = self.old.count() > 0 if self.masonry else self.pending in self.specs
        self.save.setEnabled(editable)
        size = " × ".join(map(str, bp.size))
        note = "左键旋转，右键平移，滚轮缩放。" if editable else "缺少编辑数据，仅可查看。"
        self.status.setText(f"特写范围 {size} 格  ·  {len(bp.blocks):,} 格  ·  {note}")

    def submit(self) -> None:
        work = self.workbench
        if self.project is not work.project or work.future is not None:
            self.status.setText("当前方案已变化或正在处理，请关闭后重新选择。")
            return
        if not self.save.isEnabled():
            return
        key = self.choice.currentData()
        if self.masonry:
            old, new = self.old.currentText(), self.new.currentText()
            if not self.new.currentIndex() or new == old:
                self.status.setText("没有更换材料。请选择不同的材料。")
                return
            args = (work.agent.revise_part, self.project, key, old, new)
        else:
            try:
                change = _changes(self.editor.toPlainText(), key, self.specs[key])
            except ValueError as exc:
                self.status.setText(str(exc)[:120])
                return
            args = (work.agent.patch, self.project, [change])
        self.accept()
        work.start(*args)

    def done(self, result: int) -> None:
        self.timer.stop()
        self.view.timer.stop()
        for job in (self.job, self.view.job):
            if job:
                job.cancel()
        super().done(result)


def inspect_parts(workbench: "Workbench") -> None:
    project = workbench.project
    if workbench.future is not None:
        workbench.status.setText("请等当前任务完成后再查看构件。")
        return
    meta = project.meta if project else {}
    parts = meta.get("parts") or (meta.get("assembly") or {}).get("components")
    if not parts:
        workbench.status.setText("当前蓝图没有可选构件。请选择含命名构件的设计或高精度教堂。")
        return
    dialog = PartDialog(workbench, parts)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.open()
