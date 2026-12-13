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
from .architect_text import landmark
from .architect_view import Camera, Scene
from .i18n import is_english, language
from .worker import ControllerWorker


def rule() -> QWidget:
    divider = QWidget()
    divider.setObjectName("divider")
    divider.setFixedHeight(1)
    return divider


def method_label(method: str) -> str:
    """Translate only method descriptions supplied by the built-in generators."""
    if not is_english():
        return method
    methods = {
        "参数化重建": "Parametric reconstruction",
        "参数化重建 · 分层构件": "Parametric reconstruction · layered parts",
        "程序化设计 · 细节体素": "Procedural design · voxel details",
        "自由设计 · 声明式配方": "Custom design · declarative recipe",
        "GeoJSON 轮廓拉伸": "Extruded GeoJSON footprint",
        "局部检查": "Part inspection",
    }
    if method.startswith("蓝图导入 · "):
        return method.replace("蓝图导入 · ", "Imported blueprint · ", 1)
    if method.startswith("网格体素化 · "):
        return (
            method.replace("网格体素化 · ", "Voxelized mesh · ", 1)
            .replace(" 轴向上", "-up")
            .replace("实心", "solid")
            .replace("表面", "surface")
        )
    return methods.get(method, method)


def _local_edit(meta: dict) -> bool:
    revision = meta.get("revision")
    return isinstance(revision, dict) and not revision.get("model")


def describe_source(meta: dict, bp: Blueprint) -> str:
    if meta.get("draft"):
        return language("未提交草稿", "Unsubmitted draft")
    if _local_edit(meta):
        return language("本地修订", "Local edit")
    if meta.get("mode") == "import":
        return language("本地导入", "Local import")
    if meta.get("backend") == "codex":
        return "Codex"
    if meta.get("backend") == "economy":
        return meta.get("provider") or language("经济 · API", "API")
    return (
        language("离线设计", "Offline")
        if meta.get("backend") == "offline"
        else method_label(bp.method)
    )


def label(text: str, style: str = "secondary") -> QLabel:
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setObjectName(style)
    item.setWordWrap(True)
    return item


def _preview(archive: Archive, row: tuple, light: bool):
    _, version, parent, key, _ = row
    bp, meta, at = archive.card(version, key)
    when = language("旧版未记录创建时间", "Creation date unavailable")
    if at:
        when = (
            datetime.fromisoformat(at).replace(tzinfo=UTC).astimezone().strftime("%Y-%m-%d %H:%M")
        )
    size = " × ".join(map(str, bp.size))
    source = describe_source(meta, bp)
    if model := meta.get("model"):
        source += (
            language(" · 原设计 ", " · Original model ") if _local_edit(meta) else " · "
        ) + model
    lines = [
        source,
        method_label(bp.method),
        language("{} 格 · {:,} 格", "{} · {:,} blocks").format(size, len(bp.blocks)),
        language("归档于 ", "Saved on ") + when if at else when,
    ]
    if parent:
        lines.append(language("上版 ", "Previous version ") + parent[:8])
    if key:
        lines.append(language("施工计划 ", "Build plan ") + key[:10])
        for phase, report in archive.summary(key).items():
            if phase in ("verified", "reverted"):
                title = (
                    language("验收核对 {:,} 格", "Build check · {:,} blocks")
                    if phase == "verified"
                    else language("回滚核对 {:,} 格", "Rollback check · {:,} blocks")
                )
                lines.append(title.format(report.get("checked", 0)))
    image = Scene(bp).render(456, 312, Camera(dark=not light))
    return image, "\n".join(lines)


_PHASES = {
    "verified": ("已验收", "Verified"),
    "reverted": ("已回滚", "Rolled back"),
    "paused": ("已暂停", "Paused"),
    "cancelled": ("已取消", "Canceled"),
    "failed": ("已中止", "Aborted"),
    "intent": ("待核实", "Unverified"),
    "commit": ("分批施工", "Building"),
    "undo_intent": ("回滚中", "Rolling back"),
    "undo_commit": ("回滚中", "Rolling back"),
    "rollback_start": ("回滚中", "Rolling back"),
    "mismatches": ("回读异常", "Mismatch"),
}


class ArchiveDialog(QDialog):
    """Render just the selected item, coalescing rapid selection changes."""

    def __init__(self, parent, worker: ControllerWorker, archive: Archive, rows: list, page: int):
        super().__init__(parent)
        self.setWindowTitle(language("建筑档案", "Library"))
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
        header.addWidget(label(language("建筑档案", "Library"), "title"))
        header.addStretch()
        search = QLineEdit()
        search.setMinimumWidth(264)
        search.setPlaceholderText(
            language("在本页查找建筑或版本", "Find a design or version on this page")
        )
        header.addWidget(search)
        layout.addLayout(header)
        body = QHBoxLayout()
        self.items = QTreeWidget()
        self.items.setRootIsDecorated(False)
        self.items.setHeaderLabels(
            [
                language("建筑名称", "Design"),
                language("版本", "Version"),
                language("记录", "Status"),
            ]
        )
        self.items.header().setStretchLastSection(False)
        self.items.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.items.setColumnWidth(1, 100)
        self.items.setColumnWidth(2, 112 if is_english() else 84)
        for name, version, _, key, phase in rows:
            state = (
                language(*_PHASES.get(phase, ("施工记录", "Build record")))
                if key
                else language("蓝图", "Blueprint")
            )
            row = QTreeWidgetItem(self.items, [landmark(name), version[:8], state])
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
        for caption, delta, enabled in (
            (language("上一页", "Previous page"), -1, page > 0),
            (language("下一页", "Next page"), 1, len(rows) == 200),
        ):
            button = QPushButton(caption)
            button.setEnabled(enabled)
            button.clicked.connect(lambda checked=False, dest=page + delta: self.browse(dest))
            footer.addWidget(button)
        footer.addWidget(label(language("第 {} 页", "Page {}").format(page + 1), "caption"))
        footer.addStretch()
        self.open_btn = QPushButton(language("打开并查看", "Open"))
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
            item.setHidden(
                query.casefold() not in (name + " " + item.text(0) + " " + version).casefold()
            )
            if first is None and not item.isHidden():
                first = item
        self.items.setCurrentItem(first)

    def browse(self, page: int) -> None:
        self.next_page = page
        self.reject()

    def select(self, item) -> None:
        self.selected = self.items.indexOfTopLevelItem(item) if item else -1
        self.open_btn.setEnabled(self.selected >= 0)
        self.thumb.setText(
            language("正在生成缩略图…", "Loading preview…")
            if item
            else language("没有匹配的记录", "No matching records")
        )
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
                    self.thumb.setText(language("缩略图不可用", "Preview unavailable"))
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
        self.setWindowTitle(
            language("审核回滚计划", "Review rollback")
            if rollback
            else language("审核施工计划", "Review build plan")
        )
        caption_width = 106 if is_english() else 66
        self.setFixedWidth(482 + caption_width)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(13)
        heading = (
            language("确认回滚范围", "Confirm rollback area")
            if rollback
            else language("确认施工范围", "Confirm build area")
        )
        layout.addWidget(label(heading, "title"))
        name = " ".join(bp.name.split())[:64]
        description = label(
            language("{} · {} · 版本 {}", "{} · {} · Version {}").format(
                landmark(name), method_label(bp.method), bp.version[:10]
            )
        )
        description.setToolTip(name)
        layout.addWidget(description)
        layout.addWidget(rule())
        fields = QFormLayout()
        fields.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        fields.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.fields = []
        fields.setHorizontalSpacing(22)
        fields.setVerticalSpacing(10)
        size = " × ".join(map(str, bp.size))
        for title, text in (
            (language("世界会话", "World session"), plan.world.world),
            (language("维度", "Dimension"), plan.world.dimension),
            (
                language("编辑范围", "Edit bounds"),
                language("{} 至 {}", "{} to {}").format(plan.bounds[:3], plan.bounds[3:]),
            ),
            (
                language("主体", "Structure"),
                language("{} 格 · {:,} 格", "{} · {:,} blocks").format(size, len(bp.blocks)),
            ),
            (language("场地", "Site"), changes(plan)),
            (
                language("计划上限", "Plan limit"),
                language(
                    "{:,} 格 · 每批最多 256 格 · {}", "{:,} blocks · up to 256 per batch · {}"
                ).format(plan.count, plan.key[:12]),
            ),
        ):
            value = label(text, "value")
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            caption = label(title, "field")
            caption.setFixedWidth(caption_width)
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
                    language(
                        "仅恢复本计划已写入且状态仍匹配的方块。",
                        "Only blocks changed by this plan and still matching its edits will "
                        "be restored. ",
                    )
                    if rollback
                    else language(
                        "保存世界标记和签名记录。遇保护对象、未知区域或原值冲突会中止。",
                        "The app saves a world marker and signed records. Protected objects, "
                        "unknown areas or changes to the original blocks will stop the build. ",
                    )
                )
                + language(
                    "回滚不覆盖自然变化和其他玩家的编辑。请先独立备份。",
                    "Rollback leaves natural changes and other players’ edits intact. Back "
                    "up your world first.",
                )
            )
        )
        self.check = QCheckBox(
            language(
                "我已核对世界、位置和变更范围",
                "I have checked the world, location and scope of changes.",
            )
        )
        layout.addWidget(self.check)
        footer = QHBoxLayout()
        cancel = QPushButton(language("返回预览", "Back to preview"))
        cancel.setDefault(True)
        cancel.clicked.connect(self.reject)
        self.approve = QPushButton(
            language("授权回滚", "Approve rollback")
            if rollback
            else language("授权施工", "Approve build")
        )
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
