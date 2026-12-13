"""User-visible, read-only design records and the separate world write consent."""

import asyncio
from datetime import UTC, datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from companion.architect.agent import Project
from companion.architect.archive import Archive
from companion.architect.blueprint import Blueprint

from .architect_site import changes
from .architect_view import Camera, Scene
from .worker import ControllerWorker


def rule() -> QWidget:
    divider = QWidget()
    divider.setObjectName("divider")
    divider.setFixedHeight(1)
    return divider


def describe_source(meta: dict, bp: Blueprint) -> str:
    if meta.get("draft"):
        return "未提交草稿"
    revision = meta.get("revision")
    if isinstance(revision, dict) and not revision.get("model"):
        return "本地修订"
    if meta.get("mode") == "import":
        return "本地导入"
    if meta.get("backend") == "codex":
        return "Codex"
    if meta.get("backend") == "economy":
        return meta.get("provider") or "经济模式"
    return "离线设计" if meta.get("backend") == "offline" else bp.method[:12]


def label(text: str, style: str = "secondary") -> QLabel:
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setObjectName(style)
    item.setWordWrap(True)
    return item


def _preview(archive: Archive, row: tuple, light: bool):
    _, version, parent, key, _ = row
    bp, meta, at = archive.card(version, key)
    when = "旧版未记录创建时间"
    if at:
        when = (
            datetime.fromisoformat(at).replace(tzinfo=UTC).astimezone().strftime("%Y-%m-%d %H:%M")
        )
    size = " × ".join(map(str, bp.size))
    source = describe_source(meta, bp)
    if model := meta.get("model"):
        source += (" · 原设计 " if source == "本地修订" else " · ") + model
    lines = [
        source,
        bp.method,
        f"{size} 格 · {len(bp.blocks):,} 格",
        "归档于 " + when if at else when,
    ]
    if parent:
        lines.append("上版 " + parent[:8])
    if key:
        lines.append("施工计划 " + key[:10])
        for phase, report in archive.summary(key).items():
            if phase in ("verified", "reverted"):
                title = "验收" if phase == "verified" else "回滚"
                lines.append(f"{title}核对 {report.get('checked', 0):,} 格")
    image = Scene(bp).render(456, 312, Camera(dark=not light))
    return image, "\n".join(lines)


_PHASES = {
    "verified": "已验收",
    "reverted": "已回滚",
    "paused": "已暂停",
    "cancelled": "已取消",
    "failed": "已中止",
    "intent": "待核实",
    "commit": "分批施工",
    "undo_intent": "回滚中",
    "undo_commit": "回滚中",
    "rollback_start": "回滚中",
    "mismatches": "回读异常",
}


class ArchiveDialog(QDialog):
    """Render just the selected item, coalescing rapid selection changes."""

    def __init__(self, parent, worker: ControllerWorker, archive: Archive, rows: list, page: int):
        super().__init__(parent)
        self.setWindowTitle("建筑档案")
        self.resize(744, 458)
        self.worker, self.archive, self.rows = worker, archive, rows
        self.light = getattr(parent.window(), "light", False)
        self.next_page = None
        self.selected = -1
        self.pending = -1
        self.job = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)
        header = QHBoxLayout()
        header.addWidget(label("建筑档案", "title"))
        header.addStretch()
        search = QLineEdit()
        search.setPlaceholderText("在本页查找建筑或版本")
        header.addWidget(search)
        layout.addLayout(header)
        body = QHBoxLayout()
        self.items = QTreeWidget()
        self.items.setRootIsDecorated(False)
        self.items.setHeaderLabels(["建筑名称", "版本", "记录"])
        self.items.header().setStretchLastSection(False)
        self.items.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.items.setColumnWidth(1, 100)
        self.items.setColumnWidth(2, 84)
        for name, version, _, key, phase in rows:
            state = _PHASES.get(phase, "施工记录") if key else "蓝图"
            row = QTreeWidgetItem(self.items, [name, version[:8], state])
            row.setToolTip(0, name)
            row.setToolTip(1, version)
        body.addWidget(self.items, 1)
        side = QVBoxLayout()
        self.thumb = label("")
        self.thumb.setFixedSize(228, 156)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.summary = label("")
        self.summary.setFixedWidth(228)
        side.addWidget(self.thumb)
        side.addWidget(self.summary)
        side.addStretch()
        body.addLayout(side)
        layout.addLayout(body, 1)
        layout.addWidget(rule())
        footer = QHBoxLayout()
        for caption, delta, enabled in (("上一页", -1, page > 0), ("下一页", 1, len(rows) == 200)):
            button = QPushButton(caption)
            button.setEnabled(enabled)
            button.clicked.connect(lambda checked=False, dest=page + delta: self.browse(dest))
            footer.addWidget(button)
        footer.addWidget(label(f"第 {page + 1} 页", "caption"))
        footer.addStretch()
        self.open_btn = QPushButton("打开并查看")
        self.open_btn.setObjectName("primary")
        self.open_btn.clicked.connect(self.accept)
        self.open_btn.setEnabled(False)
        footer.addWidget(self.open_btn)
        layout.addLayout(footer)
        self.timer = QTimer(self)
        self.timer.setInterval(80)
        self.timer.timeout.connect(self.refresh)
        self.items.currentItemChanged.connect(self.select)
        self.items.itemDoubleClicked.connect(lambda *_: self.open_btn.click())
        search.textChanged.connect(self.search)
        if rows:
            self.items.setCurrentItem(self.items.topLevelItem(0))

    def search(self, query: str) -> None:
        first = None
        for i, (name, version, *_) in enumerate(self.rows):
            item = self.items.topLevelItem(i)
            item.setHidden(query.casefold() not in (name + " " + version).casefold())
            if first is None and not item.isHidden():
                first = item
        self.items.setCurrentItem(first)

    def browse(self, page: int) -> None:
        self.next_page = page
        self.reject()

    def select(self, item) -> None:
        self.selected = self.items.indexOfTopLevelItem(item) if item else -1
        self.open_btn.setEnabled(self.selected >= 0)
        self.thumb.setText("正在生成缩略图…" if item else "没有匹配的记录")
        self.summary.clear()
        self.timer.start()

    def refresh(self) -> None:
        if self.job:
            if not self.job.done():
                return
            job, self.job = self.job, None
            if self.pending == self.selected:
                self.timer.stop()
                try:
                    image, description = job.result()
                    thumb = QPixmap.fromImage(image)
                    thumb.setDevicePixelRatio(2)
                    self.thumb.setPixmap(thumb)
                    self.summary.setText(description)
                except Exception:
                    self.thumb.setText("缩略图不可用")
                return
        if self.selected < 0:
            self.timer.stop()
            return
        self.pending = self.selected
        self.job = self.worker.submit(
            asyncio.to_thread, _preview, self.archive, self.rows[self.selected], self.light
        )

    def done(self, code: int) -> None:
        self.timer.stop()
        if self.job:
            self.job.cancel()
        super().done(code)


class ApprovalDialog(QDialog):
    """No default accept. The caller revalidates the displayed plan after the dialog."""

    def __init__(self, parent, project: Project, rollback: bool):
        super().__init__(parent)
        plan, bp = project.plan, project.blueprint
        action = "回滚" if rollback else "施工"
        self.setWindowTitle("审核" + action + "计划")
        self.setFixedWidth(548)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(13)
        layout.addWidget(label("确认" + action + "范围", "title"))
        layout.addWidget(
            label(f"{' '.join(bp.name.split())[:64]} · {bp.method} · 版本 {bp.version[:10]}")
        )
        layout.addWidget(rule())
        fields = QFormLayout()
        fields.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        fields.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.fields = []
        fields.setHorizontalSpacing(22)
        fields.setVerticalSpacing(10)
        size = " × ".join(map(str, bp.size))
        for title, text in (
            ("世界会话", plan.world.world),
            ("维度", plan.world.dimension),
            ("编辑范围", f"{plan.bounds[:3]} 至 {plan.bounds[3:]}"),
            ("主体", f"{size} 格 · {len(bp.blocks):,} 格"),
            ("场地", changes(plan)),
            ("计划上限", f"{plan.count:,} 格 · 每批最多 256 格 · {plan.key[:12]}"),
        ):
            value = label(text, "value")
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            caption = label(title, "field")
            caption.setFixedWidth(66)
            value.setFixedWidth(410)
            value.ensurePolished()
            value.setMinimumHeight(value.heightForWidth(410) + 2)
            fields.addRow(caption, value)
            self.fields.append(value)
        layout.addLayout(fields)
        layout.addWidget(rule())
        layout.addWidget(
            label(
                (
                    "仅恢复本计划已写入且状态仍匹配的方块。"
                    if rollback
                    else "保存世界标记和签名记录。遇保护对象、未知区域或原值冲突会中止。"
                )
                + "回滚不覆盖自然变化和其他玩家的编辑。请先独立备份。"
            )
        )
        self.check = QCheckBox("我已核对世界、位置和变更范围")
        layout.addWidget(self.check)
        footer = QHBoxLayout()
        cancel = QPushButton("返回预览")
        cancel.setDefault(True)
        cancel.clicked.connect(self.reject)
        self.approve = QPushButton("授权" + action)
        self.approve.setAutoDefault(False)
        self.approve.setObjectName("primary")
        self.approve.setEnabled(False)
        self.check.toggled.connect(self.approve.setEnabled)
        self.approve.clicked.connect(self.accept)
        footer.addStretch()
        footer.addWidget(cancel)
        footer.addWidget(self.approve)
        layout.addLayout(footer)

    def accept(self) -> None:
        if self.check.isChecked():
            super().accept()
