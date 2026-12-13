"""Native workbench. Only the dedicated confirmation dialog can dispatch an edit."""

import asyncio
import json
from concurrent.futures import CancelledError
from functools import partial
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer
from PySide6.QtGui import QImage, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from companion.architect.agent import Architect, Project, imported
from companion.architect.backends import (
    CodexBackend,
    DeepSeekBackend,
    DeterministicBackend,
    Request,
)
from companion.architect.blueprint import PALETTE
from companion.architect.codex import CodexError
from companion.architect.executor import Controls
from companion.architect.formats import encode
from companion.architect.harness import Harness
from companion.architect.inspection import REVIEW, aesthetic_review
from companion.architect.landmarks import CATALOGUE
from companion.architect.research import fetch_photo
from companion.architect.tasks import STAGES, Task
from companion.client import GameError
from companion.models import ModelError

from . import appearance
from .architect_camera import CameraBar
from .architect_codex import CodexDialog
from .architect_codex import preferences as codex_preferences
from .architect_parts import inspect_parts
from .architect_records import ApprovalDialog, ArchiveDialog, describe_source, rule
from .architect_settings import ModelDialog, atomic_save, key_for, preferences
from .architect_site import SiteDialog, heightmap
from .architect_view import Scene, Viewport
from .brand import render_icon
from .model_panel import language
from .worker import ControllerWorker

_FILES = "建筑文件 (*.nbt *.schem *.obj *.stl *.ply *.glb *.gltf *.geojson)"


def _label(text: str, style: str = "caption") -> QLabel:
    label = QLabel(text)
    label.setObjectName(style)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def _button(text: str, fn, style: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setAccessibleName(text)
    btn.setObjectName(style)
    btn.clicked.connect(lambda: fn())
    return btn


def _reference_image(path: Path) -> bytes:
    if not path.is_file() or path.stat().st_size > 6 << 20 or path.is_symlink():
        raise ValueError("图片上限 6 MiB")
    reader = QImageReader(str(path))
    size = reader.size()
    if (
        bytes(reader.format()) not in (b"png", b"jpeg")
        or not size.isValid()
        or size.width() * size.height() > 12_000_000
    ):
        raise ValueError("请选择 1200 万像素以内的 PNG 或 JPEG")
    image = reader.read()
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    if image.isNull():
        raise ValueError("不能读取图片")
    scaled = image.scaled(
        768, 768, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    # A scaled QImage retains source text metadata. Only export fresh RGB pixels.
    clean = QImage(scaled.size(), QImage.Format.Format_RGB32)
    clean.fill(Qt.GlobalColor.white)
    painter = QPainter(clean)
    painter.drawImage(0, 0, scaled)
    painter.end()
    if not clean.save(out, "JPEG", 82):
        raise ValueError("不能处理图片")
    return bytes(out.data())


def _count_diff(current, previous) -> str:
    diff = current.diff(previous)
    return f"与上版相比改变了 {len(diff):,} 格。"


class Workbench(QWidget):
    def __init__(self, worker: ControllerWorker, back):
        super().__init__()
        self.worker = worker
        self.agent = Architect(worker.controller)
        self.harness = Harness(self.agent)
        self.codex = codex_preferences()
        self.seen_feed = ()
        self.project = None
        self.saving = False
        self.future = None
        self.controls = None
        self.picture = None
        self.delta = None
        self.photo_job = None
        self.last_photo = None
        self.settings = preferences()
        self.simulated = worker.controller.get_status().simulated
        self.checker = QTimer(self)
        self.checker.timeout.connect(self.poll)
        self.checker.start(65)
        self.companion_busy = False
        self._world = None
        self._world_epoch = 0
        self._render_ready = False
        self._progress_state = None
        self._diagnostics = ""
        self.icons = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        def action(text, fn, symbol):
            btn = _button(text, fn, "quiet")
            self.icons[btn] = symbol
            return btn

        header = QHBoxLayout()
        header.setSpacing(5)
        self.backend = QComboBox()
        self.backend.setAccessibleName(language("建筑后端", "Design backend"))
        self.backend.setObjectName("compact")
        for title, name in (
            ("离线设计", "offline"),
            ("经济 · API", "economy"),
            ("专业 · Codex", "codex"),
        ):
            self.backend.addItem(title, name)
        header.addWidget(self.backend)
        self.options_btn = action("建筑模型", self.backend_settings, "model")
        header.addWidget(self.options_btn)
        self.backend_note = _label("")
        self.backend_note.setMinimumWidth(0)
        self.backend_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header.addWidget(self.backend_note, 1)
        self.new_btn = action("新任务", self.new_task, "plus")
        self.tasks_btn = action("任务记录", self.resume_tasks, "task")
        self.history_btn = action("建筑档案", self.history, "archive")
        for button in (self.new_btn, self.tasks_btn, self.history_btn):
            header.addWidget(button)
        layout.addWidget(rule())
        layout.addLayout(header)

        self.entry = QWidget()
        entry = QVBoxLayout(self.entry)
        entry.setContentsMargins(0, 0, 0, 0)
        entry.setSpacing(10)
        entry.addStretch(3)
        center = Qt.AlignmentFlag.AlignHCenter
        self.emblem = QLabel()
        self.emblem.setFixedSize(68, 68)
        entry.addWidget(self.emblem, alignment=center)
        self.headline = _label("想建一座什么样的建筑？", "title")
        entry.addWidget(self.headline, alignment=center)
        entry.addSpacing(9)
        self.composer = QWidget()
        self.composer.setObjectName("composer")
        self.composer.setMaximumWidth(680)
        self.composer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        box = QVBoxLayout(self.composer)
        box.setContentsMargins(14, 12, 14, 12)
        box.setSpacing(10)
        inputs = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.setObjectName("compact")
        self.mode.setAccessibleName(language("任务类型", "Design task"))
        for title, mode in (
            ("真实建筑复刻", "landmark"),
            ("自由建筑设计", "design"),
            ("本地导入", "import"),
            ("历史建筑修改", "history"),
        ):
            self.mode.addItem(title, mode)
        inputs.addWidget(self.mode)
        self.prompt = QComboBox()
        self.prompt.setObjectName("request")
        self.prompt.setAccessibleName(language("建筑需求", "Design brief"))
        self.prompt.setEditable(True)
        self.prompt.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.prompt.setMinimumWidth(100)
        self.prompt.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.prompt.lineEdit().setMaxLength(8192)
        inputs.addWidget(self.prompt, 1)
        self.height_box = QSpinBox()
        self.height_box.setObjectName("compact")
        self.height_box.setRange(12, 384)
        self.height_box.setValue(96)
        self.height_box.setPrefix("高 ")
        self.height_box.setSuffix(" 格")
        inputs.addWidget(self.height_box)
        box.addLayout(inputs)
        box.addWidget(rule())
        options = QHBoxLayout()
        options.setSpacing(14)
        self.auto = QCheckBox("自动勘测")
        self.auto.setChecked(not self.simulated)
        self.auto.setToolTip("读取附近已加载地形并比较场地。关闭后可先做设计。")
        self.online = QCheckBox("联网查资料")
        self.online.setToolTip("下载已核准的 Commons 参考图。未知建筑名称将发送到 Wikidata。")
        self.solid = QCheckBox("填充封闭模型")
        self.photo = action("参考图", self.select_image, "photo")
        self.thumbnail = QLabel()
        self.thumbnail.setFixedSize(48, 36)
        self.thumbnail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumbnail.hide()
        for widget in (self.auto, self.online, self.solid, self.photo, self.thumbnail):
            options.addWidget(widget)
        options.addStretch()
        self.create = _button("生成蓝图", self.generate, "primary")
        options.addWidget(self.create)
        box.addLayout(options)
        boxline = QHBoxLayout()
        boxline.addStretch(1)
        boxline.addWidget(self.composer, 100)
        boxline.addStretch(1)
        entry.addLayout(boxline)
        self.guide = _label("")
        self.guide.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.guide.setWordWrap(True)
        entry.addWidget(self.guide)
        self.activity = _label("", "secondary")
        self.activity.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.activity.setMaximumHeight(76)
        entry.addWidget(self.activity)
        entry.addStretch(4)
        layout.addWidget(self.entry, 1)

        self.studio = QWidget()
        body = QHBoxLayout(self.studio)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(18)
        canvas = QVBoxLayout()
        canvas.setSpacing(8)
        body.addLayout(canvas, 1)
        self.view = Viewport(worker)
        canvas.addWidget(self.view, 1)
        self.camera_bar = CameraBar(self.view)
        canvas.addWidget(self.camera_bar)
        self.preset = self.camera_bar.preset
        self.layer = self.camera_bar.layer
        self.night = self.camera_bar.night
        self.terrain = self.camera_bar.terrain
        self.relief = self.camera_bar.relief

        self.inspector = QWidget()
        self.inspector.setFixedWidth(238)
        side = QVBoxLayout(self.inspector)
        side.setContentsMargins(0, 3, 0, 0)
        side.setSpacing(9)
        self.subtitle = _label("", "sectionTitle")
        self.version = _label("")
        self.version.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.metrics = _label("", "secondary")
        self.metrics.setWordWrap(True)
        self.reference_photo = QLabel()
        self.reference_photo.setFixedSize(226, 98)
        self.reference_photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.reference_photo.hide()
        for item in (self.subtitle, self.version, self.metrics, self.reference_photo, rule()):
            side.addWidget(item)
        self.info = QPlainTextEdit()
        self.info.setMinimumHeight(46)
        self.info.setReadOnly(True)
        self.info.setAccessibleName(language("设计与验收", "Design and inspection"))
        side.addWidget(self.info, 1)
        self.modify = _button("调整", self.revise)
        self.feedback_btn = _button("反馈", self.continue_design)
        self.more = QPushButton("更多")
        self.more.setAccessibleName("构件、导出与诊断")
        menu = QMenu(self.more)
        for title, fn in (
            ("检查与调整构件", partial(inspect_parts, self)),
            ("对比独立参考模型", self.compare),
            ("八项审美复核", self.score),
            ("材料、来源与诊断", self.details),
            ("导出 Java NBT", partial(self.export, False)),
            ("导出 Sponge v3", partial(self.export, True)),
            ("保存当前视图", self.screenshot),
        ):
            menu.addAction(title).triggered.connect(lambda checked=False, f=fn: f())
        self.more.setMenu(menu)
        edit = QHBoxLayout()
        edit.setSpacing(6)
        for button in (self.modify, self.feedback_btn, self.more):
            edit.addWidget(button)
        side.addLayout(edit)
        body.addWidget(self.inspector)
        layout.addWidget(self.studio, 1)
        layout.addWidget(rule())
        self.status = _label("", "secondary")
        self.status.setWordWrap(True)
        self.status.setMaximumHeight(48)
        self.progress = QProgressBar()
        self.progress.setMaximumHeight(5)
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)
        footer = QHBoxLayout()
        footer.setSpacing(7)
        self.scan = action("勘测选址", self.locate, "pin")
        self.sites_btn = _button("场地对比", self.sites)
        self.pause = _button("暂停", self.pause_task)
        self.cancel = _button("取消", self.cancel_task)
        self.undo = _button("回滚", partial(self.confirm, True))
        self.build = _button("审核施工", partial(self.confirm, False), "primary")
        self.diagnostics = action("诊断", self.details, "logs")
        self.world_note = _label("")
        footer.addWidget(self.world_note)
        footer.addWidget(self.status, 1)
        for btn in (
            self.diagnostics,
            self.scan,
            self.sites_btn,
            self.pause,
            self.cancel,
            self.undo,
            self.build,
        ):
            footer.addWidget(btn)
        layout.addLayout(footer)
        self.backend.currentIndexChanged.connect(self.backend_changed)
        self.mode.currentIndexChanged.connect(self.switch)
        self.prompt.currentTextChanged.connect(self.scale)
        self.prompt.currentTextChanged.connect(self.invalidate)
        self.height_box.valueChanged.connect(lambda: self.invalidate(keep_photo=True))
        self.solid.toggled.connect(self.invalidate)
        self.auto.toggled.connect(self.hints)
        self.online.toggled.connect(self.hints)
        self.theme(False)
        self.switch()
        self.update_buttons()
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.CursorShape.PointingHandCursor)

    def theme(self, light: bool) -> None:
        colors = appearance.LIGHT if light else appearance.DARK
        for button, symbol in self.icons.items():
            button.setIcon(appearance.icon(symbol, 16, colors["secondary"]))
        logo = QPixmap.fromImage(render_icon(136, tile=False, light=light))
        logo.setDevicePixelRatio(2)
        self.emblem.setPixmap(logo)
        self.camera_bar.theme(light)

    def world_state(self, busy, world):
        if (busy, world) == (self.companion_busy, self._world):
            return
        if (
            self._world is None
            or self._world.identity != world.identity
            or self.companion_busy != busy
        ):
            self._world_epoch += 1
        self.companion_busy, self._world = busy, world
        self.world_note.setText(
            "模拟模式 · 仅预览"
            if self.simulated
            else "伙伴运行中 · 施工前请停止伙伴"
            if busy
            else "发现本机世界 · 施工另需授权"
            if world.player
            else "未发现单人世界 · 可离线预览"
        )
        self.world_note.setToolTip(world.message)
        self.update_buttons()

    def backend_settings(self):
        if self.backend.currentData() == "codex":
            self.configure_codex()
        elif self.backend.currentData() == "economy":
            self.configure()
        else:
            menu = QMenu(self)
            menu.addAction("专业模式 · Codex").triggered.connect(self.configure_codex)
            menu.addAction("经济模式 · DeepSeek / API").triggered.connect(self.configure)
            menu.exec(self.options_btn.mapToGlobal(self.options_btn.rect().bottomLeft()))
            menu.deleteLater()

    def new_task(self):
        if self.future:
            return
        if self.project and self.project.reversible and "verified" not in self.project.activity:
            if not self.ask("保留未完施工", "当前批次将保留在建筑档案中。确认离开并新建设计？"):
                return
        self.invalidate()
        if self.mode.currentData() == "import" and self.backend.currentData() != "offline":
            self.mode.setCurrentIndex(1)
        self.status.setText("原方案保留在建筑档案或任务记录中。")
        self.prompt.setFocus()

    def hints(self):
        mode, backend = self.mode.currentData(), self.backend.currentData()
        note = {
            "offline": "本机处理",
            "economy": self.settings["model"]
            + (" · 预算未启用" if not self.settings["budget_usd"] else ""),
            "codex": self.codex["model"] or "请连接 ChatGPT 并选择模型",
        }[backend]
        self.backend_note.setText(
            self.backend_note.fontMetrics().elidedText(
                note, Qt.TextElideMode.ElideRight, max(self.backend_note.width(), 90)
            )
        )
        self.backend_note.setToolTip(note)
        self.guide.setText(
            "打开已保存的蓝图或施工记录，修改后需重新审批。"
            if mode == "history"
            else "支持 NBT、Schematic、GeoJSON 和三维网格。蓝图按原尺寸导入。"
            if mode == "import"
            else "联网将查询公开资料。模型调用和世界施工分别确认。"
            if self.online.isChecked() and mode == "landmark"
            else "使用内置地标资料。生成后先查看三维蓝图，再决定是否施工。"
            if backend == "offline" and mode == "landmark"
            else "离线可组合已有构件。需要自主编程设计时，可切换到专业模式。"
            if backend == "offline"
            else "每次设计与修订需确认订阅用量。生成蓝图不会自动施工。"
            if backend == "codex"
            else "默认使用 DeepSeek。请在建筑模型中配置密钥与单次预算。"
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "inspector"):
            self.inspector.setFixedWidth(218 if self.width() < 780 else 250)
            self.emblem.setVisible(self.height() >= 460)
            self.hints()

    def scale(self):
        name = self.prompt.currentText()
        if self.mode.currentData() == "landmark":
            self.height_box.setValue(
                144
                if any(k in name.casefold() for k in ("巴黎圣母院", "notre dame", "notre-dame"))
                else 96
                if "铁塔" in name
                else 48
                if "祈年殿" in name
                else 64
            )
            self.height_box.setToolTip("巴黎圣母院 120–192 格启用构件重建，较低高度保留首轮简版。")

    def switch(self):
        self.invalidate()
        self.thumbnail.hide()
        self.photo_job = None
        mode = self.mode.currentData()
        if mode == "import":
            self.backend.setCurrentIndex(0)
        self.photo.setVisible(mode == "design")
        self.online.setVisible(mode == "landmark")
        self.solid.setVisible(mode == "import")
        self.auto.setVisible(mode != "history")
        self.prompt.clear()
        self.prompt.lineEdit().setReadOnly(mode in ("import", "history"))
        self.picture = None
        if mode == "landmark":
            self.prompt.addItems([r.name for r in CATALOGUE])
        elif mode == "design":
            self.prompt.addItems(["日式别墅", "现代博物馆", "哥特教堂"])
        elif mode == "history":
            self.prompt.addItem("从建筑档案选择版本")
        else:
            self.prompt.addItem("选择本地蓝图或三维模型")
        self.create.setText({"import": "选择文件", "history": "打开档案"}.get(mode, "生成蓝图"))
        self.scale()
        self.backend_changed()

    def invalidate(self, *_args, keep_photo=False):
        if self.picture and (not keep_photo or self.project):
            self.picture = None
            self.photo.setText("参考图")
            self.thumbnail.hide()
            self.status.setText("需求已变更，已移除之前的参考图。需要时请重新选择。")
        if self.project is not None and self.future is None:
            self.project = None
            self.view.clear()
            self.info.clear()
            self.reference_photo.hide()
            self.thumbnail.hide()
            if self.photo_job:
                self.photo_job.cancel()
                self.photo_job = None
            self.status.setText("需求已变更，请重新生成蓝图。原方案可从建筑档案找回。")
            self.update_buttons()

    def _same_world(self) -> bool:
        if not self.project or not self.project.plan or self._world is None:
            return True
        return self._world.identity.rpartition("/")[2] == self.project.plan.world.world

    def update_buttons(self):
        free = self.future is None
        p = self.project
        ready = self.view.ready
        self._render_ready = ready
        self.entry.setVisible(p is None)
        self.studio.setVisible(p is not None)
        self.new_btn.setVisible(p is not None)
        self.world_note.setVisible(not p and free and not self.status.text())
        self.diagnostics.setVisible(bool(self.harness.feed or self._diagnostics) and not p)
        self.activity.setVisible(not p and not free and bool(self.activity.text()))
        for widget in (
            self.mode,
            self.create,
            self.history_btn,
            self.backend,
            self.options_btn,
            self.tasks_btn,
            self.new_btn,
            self.prompt,
            self.height_box,
            self.photo,
            self.solid,
            self.online,
        ):
            widget.setEnabled(free)
        self.auto.setEnabled(free and not self.simulated)
        for widget in (self.more, self.modify, self.camera_bar, self.feedback_btn):
            widget.setEnabled(free and bool(p))
        self.modify.setEnabled(free and bool(p and not p.meta.get("draft")))
        self.scan.setVisible(bool(p and free and not p.meta.get("draft")))
        self.sites_btn.setVisible(bool(p and free and p.survey))
        self.sites_btn.setEnabled(free and bool(p and p.survey))
        self.scan.setEnabled(free and bool(p and not p.meta.get("draft")) and not self.simulated)
        self.build.setVisible(
            bool(
                free
                and p
                and p.plan
                and not p.activity.intersection({"verified", "reverted", "rollback_start"})
            )
        )
        world_free = not self.simulated and not self.companion_busy and self._same_world()
        self.build.setEnabled(bool(free and world_free and p and p.allowed and ready))
        self.pause.setVisible(bool(self.controls))
        self.cancel.setVisible(not free and not self.saving)
        self.cancel.setEnabled(not free and not self.saving)
        self.undo.setVisible(bool(free and p and p.reversible))
        self.undo.setEnabled(bool(free and world_free and p and p.reversible and ready))
        for button in (self.undo, self.build):
            button.setToolTip(
                "请先在生存陪伴页停止伙伴，再审核计划。"
                if self.companion_busy
                else "先查看本次计划。仅在单独确认后写入世界。"
            )
        if not self._same_world() and free:
            self.status.setText("游戏已断开或世界已变，恢复连接后请重新勘测或打开原记录。")
        elif self.companion_busy and p and p.plan and free:
            self.status.setText("施工或回滚前，请先停止生存伙伴。")
        elif self.status.text() in (
            "施工或回滚前，请先停止生存伙伴。",
            "游戏已断开或世界已变，恢复连接后请重新勘测或打开原记录。",
        ):
            self.status.setText("请重新核对当前世界与施工计划。")

    def start(self, fn, *args, callback=None):
        if self.future is not None:
            return
        self.callback = callback
        self.activity.clear()
        self.seen_feed = ()
        self._progress_state = None
        self._operation = (
            "正在勘测场地与规划地基"
            if fn == self.harness.select
            else "正在恢复本地版本"
            if fn in (self.harness.recover, self.agent.reopen)
            else "正在调整设计"
            if fn == self.agent.revise
            else "正在处理"
        )
        self.future = self.worker.submit(fn, *args)
        self.status.setText(self._operation + "…")
        self.update_buttons()

    def poll(self):
        if self.delta and self.delta[1].done():
            project, job = self.delta
            self.delta = None
            if project is self.project and not job.cancelled() and not job.exception():
                self.info.appendPlainText(job.result())
        if self.photo_job and self.photo_job.done():
            job, self.photo_job = self.photo_job, None
            if not job.cancelled() and not job.exception():
                if self.project and self.project.reference:
                    self.last_photo = self.project.reference.photo, job.result()
                    self.show_image(job.result())
            else:
                self.info.appendPlainText("参考图暂不可用，资料页见来源。")
        if not self.future:
            if self._render_ready != self.view.ready:
                self.update_buttons()
            return
        if not self.future.done():
            if self.controls:
                phase, n, total = self.controls.progress
                receipt = (
                    phase,
                    n,
                    total,
                    self.controls.batches,
                    self.controls.pause,
                    self.controls.cancel,
                )
                if receipt != self._progress_state:
                    self._progress_state = receipt
                    self.progress.setRange(0, total)
                    self.progress.setValue(n)
                    suffix = (
                        " · 正在取消"
                        if self.controls.cancel
                        else " · 请求暂停"
                        if self.controls.pause
                        else ""
                    )
                    details = (
                        f" · 已确认 {self.controls.batches} 批" if self.controls.batches else ""
                    )
                    self.status.setText(f"{phase}  ·  {n:,} / {total:,} 格" + details + suffix)
            elif active := self.harness.active:
                feed = self.harness.updates
                if feed and feed != self.seen_feed:
                    self.seen_feed = feed
                    self.activity.setText("\n".join(feed[-3:-1]))
                    self.activity.setVisible(not self.project and len(feed) > 1)
                    self.status.setText(feed[-1][:100])
                elif not feed:
                    self.status.setText(STAGES.get(active.phase, self._operation) + "…")
            return
        job, self.future = self.future, None
        self.controls = None
        self.saving = False
        self.progress.hide()
        try:
            result = job.result()
            if self.callback:
                self.callback(result)
            elif isinstance(result, Project):
                self.present(result)
            else:
                self.status.setText(str(result))
        except CancelledError:
            self.status.setText("任务已取消。")
        except (ValueError, GameError, ModelError, OSError, CodexError) as exc:
            if hasattr(exc, "stats"):
                self._diagnostics = json.dumps(exc.stats, ensure_ascii=False)
            self._diagnostics = str(exc) + "\n" + self._diagnostics[:2048]
            self.status.setText(str(exc)[:110])
            self.info.appendPlainText("\n" + str(exc))
        except Exception:
            self.status.setText("操作失败。请检查文件、存档及游戏连接。")
        self.update_buttons()

    def select_image(self):
        if self.picture is not None:
            self.invalidate()
            self.status.setText("已移除参考图。")
            return
        path, _ = QFileDialog.getOpenFileName(self, "本地参考图", "", "图片 (*.jpg *.jpeg *.png)")
        if path:

            def ready(data):
                self.invalidate()
                self.picture = data
                self.photo.setText("清除参考图")
                self.show_image(data)
                self.status.setText("参考图仅在确认模型调用后上传。")

            self.start(asyncio.to_thread, _reference_image, Path(path), callback=ready)

    def show_image(self, data: bytes):
        pic = QPixmap.fromImage(QImage.fromData(data))
        target = self.reference_photo if self.project else self.thumbnail
        target.setPixmap(
            pic.scaled(
                target.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        target.show()

    def configure(self):
        dialog = ModelDialog(self, self.worker, self.settings)
        dialog.exec()
        self.settings = dialog.values
        self.hints()
        dialog.deleteLater()

    def backend_changed(self):
        name = self.backend.currentData()
        mode = self.mode.currentData()
        if not self.project and name != "offline" and mode == "import":
            self.mode.setCurrentIndex(1)
            return
        self.height_box.setVisible(mode != "history" and (name != "offline" or mode != "design"))
        self.hints()
        self.update_buttons()

    def configure_codex(self):
        dialog = CodexDialog(self, self.worker, self.codex)
        dialog.exec()
        self.codex = dialog.values
        self.hints()
        dialog.deleteLater()

    def professional(self):
        if self.simulated:
            self.status.setText("模拟模式不允许在线生成。")
            return
        if not self.codex["model"]:
            self.configure_codex()
        if not self.codex["model"]:
            return
        cfg = self.codex.copy()
        if self.ask(
            "确认使用 Codex 订阅额度",
            f"{cfg['model']} · {cfg['effort']} · 1 轮 · 最多 {cfg['max_tools']} 次建筑工具 · "
            f"{cfg['timeout']} 秒\n将需求、设计资料、所选图片、已有构件和渲染发送至官方 Codex。"
            + ("包含附近地形摘要和局部查询。" if self.auto.isChecked() else "")
            + "\n仅使用现有订阅，可随时中断。实际用量以官方为准。此操作不授权施工。",
        ):
            return CodexBackend(cfg)

    def resume_tasks(self):
        self.start(
            asyncio.to_thread, Task.recent, self.agent.archive.root, callback=self.choose_task
        )

    def choose_task(self, tasks):
        if not tasks:
            self.status.setText("暂无可恢复的建筑任务。")
            return
        labels = {
            "working": "中断待检查",
            "failed": "未完成",
            "cancelled": "已取消",
            "verified": "已验收",
            "reverted": "已回滚",
            "interrupted": "已中断",
            "draft": "草稿",
            "preview": "预览",
            "review": "待审核",
            "paused": "已暂停",
        }
        sources = {"offline": "离线", "economy": "经济模式", "codex": "Codex"}
        rows = [
            f"{sources.get(t.backend, t.backend)} · {STAGES[t.phase]} · "
            f"{labels.get(t.status, '待检查')} · {t.request[:26]} · {t.id[:6]}"
            for t in tasks
        ]
        row, ok = QInputDialog.getItem(
            self, "任务记录", "打开检查点，施工始终需要重新授权", rows, 0, False
        )
        if not ok:
            self.status.setText("未更换任务。")
            return
        task = tasks[rows.index(row)]
        self.picture = None
        self.thumbnail.hide()
        self.photo.setText("参考图")
        self.online.setChecked(False)
        self.mode.setCurrentIndex(self.mode.findData(task.mode))
        self.backend.setCurrentIndex(self.backend.findData(task.backend))
        self.prompt.setCurrentText(task.request)
        self.height_box.setValue(task.height)
        self._diagnostics = "\n".join(e["summary"] for e in task.events)
        if task.version or task.draft:
            self.start(self.harness.recover, task.id)
        elif task.backend == "codex" and task.thread:
            text, ok = QInputDialog.getMultiLineText(
                self, "继续设计", "本轮补充", "从上次中断处继续，重新检查可用工具和版本。"
            )
            if ok and text.strip() and (backend := self.professional()):
                self.start(
                    self.harness.design,
                    backend,
                    Request(task.mode, text, task.height, self.auto.isChecked(), resume=task.id),
                )
        else:
            self.status.setText("已恢复需求。请检查参数后重新生成。")

    def sites(self):
        self.start(
            asyncio.to_thread,
            heightmap,
            self.project.survey,
            self.project.choices,
            callback=self.choose_site,
        )

    def choose_site(self, image):
        dialog = SiteDialog(self, self.project, image)
        accepted = dialog.exec()
        dialog.deleteLater()
        if accepted:
            if dialog.preferences() or not self.project.choices:
                self.start(self.harness.select, self.project, None, dialog.preferences())
            else:
                plan = self.project.choices[dialog.choices.currentIndex()]
                self.start(self.harness.select, self.project, plan)
        else:
            self.status.setText("场地未变更。")

    def generate(self):
        mode = self.mode.currentData()
        if mode == "history":
            self.history()
            return
        text = self.prompt.currentText().strip()
        if mode == "import":
            text, _ = QFileDialog.getOpenFileName(self, "导入有使用权的本地资料", "", _FILES)
            if not text:
                return
        backend = DeterministicBackend()
        if self.backend.currentData() == "codex":
            backend = self.professional()
            if not backend:
                return
        elif self.backend.currentData() == "economy":
            model = self.settings.copy()
            if self.simulated or model["budget_usd"] <= 0:
                self.status.setText("模拟模式或零预算不允许在线生成。")
                return
            if not self.ask(
                "确认模型费用",
                f"将需求、公开资料、所选图片与勘测摘要发送至 {model['base_url']}\n"
                f"模型 {model['model']}，本轮预算 {model['budget_usd']} USD。确认调用？",
            ):
                return
            backend = DeepSeekBackend(model, key_for)
        self.project = None
        self.photo_job = None
        self.view.clear()
        self.info.clear()
        self.start(
            self.harness.design,
            backend,
            Request(
                mode,
                text,
                self.height_box.value(),
                self.auto.isChecked(),
                mode == "landmark" and self.online.isChecked(),
                mode == "import" and self.solid.isChecked(),
                self.picture,
            ),
        )

    def codex_revision(self, project):
        if not (project.meta.get("program") or project.meta.get("recipe") or project.reference):
            self.status.setText(
                "此版本没有可续改的程序。可用「调整」修改材料，或在任务记录中找回原稿。"
            )
            return
        text, ok = self.feedback("Codex · 修改方案", "")
        if not ok or not text.strip() or not (backend := self.professional()):
            return
        resume = project.meta.get("task_id", "") if project.meta.get("backend") == "codex" else ""
        mode = project.meta.get("mode", "design") if resume else "design"
        self.start(
            self.harness.design,
            backend,
            Request(
                mode,
                text,
                self.height_box.value(),
                self.auto.isChecked(),
                prior=project,
                resume=resume,
            ),
        )

    def feedback(self, title: str, initial: str) -> tuple[str, bool]:
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(504, 320)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(14)
        layout.addWidget(_label(title, "title"))
        bp = self.project.blueprint
        layout.addWidget(_label(f"{bp.name[:25]}   ·   版本 {bp.version[:8]}"))
        text = QPlainTextEdit(initial)
        text.setObjectName("feedback")
        text.setPlaceholderText("说明要保留和修改的部分，例如保留主体，重新设计入口。")
        layout.addWidget(text, 1)
        resurvey = QCheckBox("重新勘测并提供地形摘要")
        resurvey.setChecked(self.auto.isChecked())
        layout.addWidget(resurvey)
        actions = QHBoxLayout()
        actions.addWidget(_label("下一步确认用量，不会授权施工。"))
        actions.addStretch()
        actions.addWidget(_button("取消", dialog.reject))
        next_step = _button("下一步", dialog.accept, "primary")

        def validate():
            next_step.setEnabled(0 < len(text.toPlainText().strip()) <= 4096)

        text.textChanged.connect(validate)
        validate()
        actions.addWidget(next_step)
        layout.addLayout(actions)
        accepted = bool(dialog.exec())
        if accepted:
            self.auto.setChecked(resurvey.isChecked())
        value = text.toPlainText().strip()
        dialog.deleteLater()
        return value, accepted

    def continue_design(self):
        if self.backend.currentData() == "offline":
            self.status.setText(
                "模拟模式不允许在线反馈。"
                if self.simulated
                else "离线可用「调整」或「更多」修改构件。自然语言反馈请先选择专业或经济模式。"
            )
            return
        if self.backend.currentData() == "codex":
            self.codex_revision(self.project)
            return
        project = self.project
        prior = project.meta.get("recipe")
        ref = project.reference
        if not prior and not ref:
            self.status.setText("请选择带资料的地标或可编辑的自由设计。")
            return
        config = self.settings.copy()
        if self.simulated or config["budget_usd"] <= 0:
            self.status.setText("模拟模式或零预算不允许在线生成。")
            return
        title = "续改现有配方" if prior else "使用地标资料另行设计"
        default = (
            "请复核局部投影与尺寸，修订不连通的构件。"
            if prior
            else (f"按证据独立设计{ref.name}，总高 {project.blueprint.size[1]} 格，西面朝向 −Z。")
        )
        text, ok = self.feedback(title, default)
        if not ok or not text.strip():
            return
        contents = ["设计要求"]
        if self.auto.isChecked():
            contents.append("地形摘要")
        if ref:
            contents.append("公开建筑资料或手工尺寸")
        if prior:
            contents.append("配方摘要、所查询的局部定义与投影")
        prompt = (
            f"将{'、'.join(contents)}发送至 {config['base_url']}\n"
            f"模型 {config['model']}，本次预算 {config['budget_usd']} USD。确认调用？"
        )
        if self.ask("确认模型费用", prompt):
            self.start(self.generate_revision, project, text, config, self.auto.isChecked())

    async def generate_revision(self, project, text, config, resurvey=False):
        harness = getattr(self, "harness", None) or Harness(self.agent)
        return await harness.design(
            DeepSeekBackend(config, key_for),
            Request("design", text, project.blueprint.size[1], resurvey, prior=project),
        )

    def present(self, p: Project):
        # Archive restoration should show the active requirement and provenance.
        if p.meta.get("mode") and p.meta.get("request"):
            mode = self.mode.findData(p.meta["mode"])
            if mode >= 0 and self.mode.currentIndex() != mode:
                self.mode.setCurrentIndex(mode)
            if p.meta["mode"] != "import":
                self.prompt.setCurrentText(p.meta["request"])
            if p.meta.get("backend") in ("codex", "economy", "offline"):
                self.backend.setCurrentIndex(self.backend.findData(p.meta["backend"]))
            self.height_box.setValue(p.meta.get("requested_height", p.blueprint.size[1]))
        self.project = p
        if self.photo_job:
            self.photo_job.cancel()
        self.photo_job = None
        self.thumbnail.hide()
        bp = p.blueprint
        self.view.show_scene(
            Scene(p.preview or bp, p.plan, p.previous, survey=p.survey, original=bp)
        )
        self.camera_bar.bind(p)
        self.build.setText("审核续建" if "intent" in p.activity and p.allowed else "审核施工")
        self.undo.setText("继续回滚" if p.reversible and "rollback_start" in p.activity else "回滚")
        self.subtitle.setText(
            self.subtitle.fontMetrics().elidedText(
                bp.name, Qt.TextElideMode.ElideRight, self.inspector.width() - 4
            )
        )
        self.subtitle.setToolTip(bp.name)
        self.version.setText(f"{describe_source(p.meta, bp)}  ·  {bp.version[:8]}")
        self.version.setToolTip(bp.method + " · " + bp.version)
        self.metrics.setText(" × ".join(map(str, bp.size)) + f" 格   ·   {len(bp.blocks):,} 格")
        self.reference_photo.hide()
        lines = []
        if model := p.meta.get("model"):
            lines += [f"设计模型  {model}", ""]
        if p.meta.get("unverified_candidates"):
            lines += [
                "Wikidata 候选 · 尺寸未经核实",
                "详见更多中的来源与诊断。",
            ]
        if p.meta.get("artifacts"):
            lines.append("设计提交说明 · 场地以当前勘测为准")
            lines.append(p.meta["artifacts"].get("summary", ""))
        if ref := p.reference:
            lines += [
                f"原宽高深 {ref.width_m:g} × {ref.height_m:g} × {ref.depth_m:g} m",
                f"每格约 {1 / p.meta['scale']:.2f} m",
                p.meta["review"]["summary"],
                ref.description,
            ]
            if ref.photo and self.online.isChecked() and self.mode.currentData() == "landmark":
                if self.last_photo and self.last_photo[0] == ref.photo:
                    self.show_image(self.last_photo[1])
                else:
                    self.photo_job = self.worker.submit(asyncio.to_thread, fetch_photo, ref)
            if ref.photo and self.online.isChecked():
                lines += [ref.credit.split(" · http")[0]]
        elif self.picture and p.meta.get("recipe"):
            self.show_image(self.picture)
        if p.meta.get("edit_warning"):
            lines.append(p.meta["edit_warning"])
        if p.meta.get("parts"):
            lines += [f"{len(p.meta['parts'])} 个构件 · 更多 → 检查与调整构件"]
        if p.meta.get("assembly"):
            n = len(p.meta["assembly"]["components"])
            lines += [f"命名构件 {n} 个 · 连通分量 {p.meta['assembly']['connected_parts']}"]
        if p.plan:
            plan = p.plan
            stats = plan.stats
            lines = [
                f"场地  ·  {len(p.choices)} 个候选" if p.choices else "恢复的施工场地",
                f"起点    {plan.origin}",
                f"朝向    {plan.turns * 90}°    ·    高差 {stats.get('relief', 0)} 格",
                f"地基    {stats.get('foundation', len(plan.foundation)):,} 格"
                f"    ·    入口 {stats.get('path', len(plan.approach)):,} 格",
                f"替换    {len(plan.originals):,} 格原有方块",
                f"范围    {plan.count:,} 格变更",
                "",
                *lines,
            ]
            if not plan.world.writable:
                lines.insert(0, "服务器未授予写入权限。")
            if blocks := bp.materials.keys() - plan.world.materials - {"air"}:
                lines.insert(0, "仅限预览的材料 " + "、".join(sorted(blocks)[:6]))
        elif p.survey:
            lines.insert(0, "尚无可用场地 · 查看场地对比")
        structure = p.meta.get("structure", {})
        if "components" in structure:
            lines += [
                "结构检查",
                f"连通部分 {structure['components']} 个    ·    "
                f"待复核 {sum(structure.get('risks', {}).values())} 处",
                f"未连接底层 {structure['disconnected_cells']:,} 格",
                f"材料 {len(bp.materials)} 种    ·    "
                f"灯具 {structure.get('counts', {}).get('fixtures', 0)} 格",
            ]
        elif structure.get("summary"):
            lines.append(structure["summary"])
        if p.previous:
            lines += [
                f"上版 {p.previous.version[:8]} · 选择版本差异查看改动",
                "绿色新增，橙色修改，红色移除。",
            ]
            self.delta = (p, self.worker.submit(asyncio.to_thread, _count_diff, bp, p.previous))
        if p.meta.get("draft"):
            lines.insert(0, "未提交草稿 · 请通过反馈继续设计。")
        if p.meta.get("last_result"):
            lines += ["已有执行记录，详见材料、来源与诊断。"]
        if not p.plan:
            lines += ["", "预览操作", "拖动旋转，右键平移，滚轮缩放。", "双击模型可复位视角。"]
        self.info.setPlainText("\n".join(lines))
        self.status.setText(
            p.message
            or (
                "核对蓝图和施工范围后再授权。"
                if p.allowed
                else "仅预览 · 请勘测场地并检查材料与权限。"
            )
        )

        self.update_buttons()

    def locate(self):
        self.start(self.harness.select, self.project)

    def revise(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("另存新方案")
        form = QFormLayout(dialog)
        turns = QComboBox()
        turns.addItems(["保持朝向", "旋转 90°", "旋转 180°", "旋转 270°"])
        form.addRow("变换", turns)
        mirror = QCheckBox("沿 X 镜像")
        form.addRow(mirror)
        old, new = QComboBox(), QComboBox()
        old.addItems(list(self.project.blueprint.materials))
        new.addItems(["保持材料", *sorted(PALETTE)])
        form.addRow("原材料", old)
        form.addRow("替换为", new)
        self.buttons(dialog, form)
        if dialog.exec():
            mapping = {old.currentText(): new.currentText()} if new.currentIndex() else {}
            if mapping or turns.currentIndex() or mirror.isChecked():
                self.start(
                    self.agent.revise,
                    self.project,
                    turns.currentIndex(),
                    mirror.isChecked(),
                    mapping,
                )

    def history(self, page=0):
        def select(rows):
            self.status.setText("")
            if not rows and not page:
                self.status.setText("暂无本地建筑档案。")
                return
            dialog = ArchiveDialog(self, self.worker, self.agent.archive, rows, page)
            accepted = dialog.exec()
            dialog.deleteLater()
            if dialog.next_page is not None:
                self.history(dialog.next_page)
            elif accepted:
                _, version, parent, key, _ = rows[dialog.selected]
                self.picture = None
                self.online.setChecked(False)
                self.photo.setText("参考图")
                self.start(self.agent.reopen, version, parent, key)

        self.start(asyncio.to_thread, self.agent.archive.entries, page, callback=select)

    def compare(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择有使用权的独立参考模型或蓝图", "", _FILES)
        if not path:
            return
        turns, ok = QInputDialog.getInt(
            self, "对齐参考", "参考模型绕竖轴旋转次数（每次 90°）", 0, 0, 3
        )
        if not ok:
            return
        project = self.project
        bp = project.blueprint

        def calculate():
            from companion.architect.comparison import compare

            ref, source = imported(Path(path), bp.size[1], False)
            if (
                ref.version == bp.version
                or source.get("sha256") == project.meta.get("sha256")
                and source.get("sha256")
            ):
                raise ValueError("相同输入无法佐证还原度，请选择独立参考。")
            result = compare(bp, ref, turns)
            result["source"] = source
            self.agent.archive.record(bp.version, "comparison", result=result)
            return result

        def done(result):
            project.meta["comparison"] = result
            self.info.appendPlainText("\n" + result["summary"])
            self.status.setText("已记录几何对比。请核对来源独立性、朝向、实心或空心范围。")

        self.start(asyncio.to_thread, calculate, callback=done)

    def export(self, sponge):
        bp = self.project.blueprint
        suffix = ".schem" if sponge else ".nbt"
        name, _ = QFileDialog.getSaveFileName(
            self, "保存蓝图", bp.version[:10] + suffix, "*" + suffix
        )
        if name:
            self.saving = True
            self.start(asyncio.to_thread, lambda: atomic_save(Path(name), encode(bp, sponge)))

    def screenshot(self):
        if not self.view.ready:
            self.status.setText("请在当前视角渲染完成后保存。")
            return
        name, _ = QFileDialog.getSaveFileName(self, "保存当前视图", "architect.png", "PNG (*.png)")
        if name:
            image = self.view.frame

            def store():
                buffer = QBuffer()
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                if not image.save(buffer, "PNG"):
                    raise ValueError("视图编码失败")
                return atomic_save(Path(name), bytes(buffer.data()))

            self.saving = True
            self.start(asyncio.to_thread, store)

    @staticmethod
    def buttons(dialog, layout):
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

    def details(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("检查报告与来源")
        dialog.resize(530, 470)
        layout = QVBoxLayout(dialog)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        report = {"诊断": self._diagnostics, "当前会话工具": self.harness.feed}
        if self.project:
            report.update(
                {k: v for k, v in self.project.meta.items() if k not in ("spans", "program")}
            )
            report["材料"] = self.project.blueprint.materials
            if self.project.plan:
                report["场地"] = self.project.plan.stats

        text.setPlainText(json.dumps(report, indent=2, ensure_ascii=False))
        layout.addWidget(text)
        dialog.exec()

    def score(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("玩家审美复核")
        form = QFormLayout(dialog)
        fields = {}
        for name, tip in REVIEW.items():
            spin = QSpinBox()
            spin.setRange(0, 3)
            spin.setToolTip(tip)
            fields[name] = spin
            form.addRow(name, spin)
        self.buttons(dialog, form)
        if dialog.exec():
            report = aesthetic_review({k: v.value() for k, v in fields.items()})
            self.info.appendPlainText("已记录本次玩家审美评价。")
            self.start(
                asyncio.to_thread,
                partial(
                    self.agent.archive.record, self.project.blueprint.version, "aesthetic", **report
                ),
                callback=lambda _: self.status.setText("复核已记录。"),
            )

    def ask(self, title, text):
        dialog = QMessageBox(self)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(text)
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        return dialog.exec() == QMessageBox.StandardButton.Yes

    def confirm(self, rollback):
        p = self.project
        if not p or not p.plan or not self.view.ready or self.future:
            return
        if self.simulated or self.companion_busy or not (p.reversible if rollback else p.allowed):
            return
        if not self._same_world():
            return
        epoch = self._world_epoch
        plan = p.plan
        approval = plan.approval(rollback)
        dialog = ApprovalDialog(self, p, rollback)
        accepted = dialog.exec()
        dialog.deleteLater()
        if (
            not accepted
            or self.project is not p
            or self._world_epoch != epoch
            or not self._same_world()
            or self.future
            or self.companion_busy
            or not self.view.ready
            or p.plan.approval(rollback) != approval
            or not (p.reversible if rollback else p.allowed)
        ):
            return
        self.controls = Controls()
        self.progress.setRange(0, 0)
        self.progress.show()
        self.start(
            self.harness.execute,
            p,
            approval,
            self.controls,
            rollback,
            callback=self.finished,
        )

    def finished(self, result):
        phase = result["phase"]
        self.build.setText("继续施工" if phase == "paused" else "审核施工")
        if phase in ("verified", "reverted"):
            self.info.setPlainText(
                (
                    "直接编辑目标已恢复。自然变化可能保留。"
                    if phase == "reverted"
                    else "目标方块已验证。外观质量请在游戏内检查。"
                )
                + f"\n核对 {result['checked']:,} 格 · 差异 {result['mismatches']:,} 格"
                + f"\n承重面变化 {result['ground_changes']:,} 格\n\n"
                + self.info.toPlainText()
            )
        self.project.meta["last_result"] = result
        self.undo.setText(
            "继续回滚"
            if self.project.reversible and "rollback_start" in self.project.activity
            else "回滚"
        )
        self.status.setText(
            {
                "paused": "已暂停，继续前需重新审批。",
                "cancelled": "已取消，可回滚已提交的批次。",
                "verified": "回读完成",
                "reverted": "已回滚",
            }[phase]
            + (
                f" · 一致 {result['checked']:,} 格，地表变化 {result['ground_changes']} 格"
                if "checked" in result
                else ""
            )
        )

    def pause_task(self):
        if self.controls:
            self.controls.pause = True

    def cancel_task(self):
        if self.controls:
            self.controls.cancel = True
        elif self.future and not self.saving:
            self.future.cancel()

    def shutdown(self):
        self.cancel_task()
        self.view.clear()
        self.checker.stop()
        if self.photo_job:
            self.photo_job.cancel()
        return self.future if self.controls or self.saving else None
