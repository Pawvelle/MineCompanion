"""Native workbench. Only the dedicated confirmation dialog can dispatch an edit."""

import asyncio
import json
from concurrent.futures import CancelledError
from functools import partial
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QImage, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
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
from .architect_records import ApprovalDialog, ArchiveDialog, describe_source, method_label, rule
from .architect_settings import ModelDialog, atomic_save, key_for, preferences
from .architect_site import SiteDialog, heightmap
from .architect_text import canonical_landmark, error_summary, landmark, message
from .architect_view import Scene, Viewport
from .choice import ChoiceBox
from .discovery import world_message
from .i18n import is_english
from .i18n import language as tr
from .intro import WelcomeMark
from .worker import ControllerWorker


def _files() -> str:
    return (
        tr("建筑文件", "Building files")
        + " (*.nbt *.schem *.obj *.stl *.ply *.glb *.gltf *.geojson)"
    )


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
        raise ValueError(tr("图片上限 6 MiB", "Images must be 6 MiB or smaller."))
    reader = QImageReader(str(path))
    size = reader.size()
    if (
        bytes(reader.format()) not in (b"png", b"jpeg")
        or not size.isValid()
        or size.width() * size.height() > 12_000_000
    ):
        raise ValueError(
            tr("请选择 1200 万像素以内的 PNG 或 JPEG", "Choose a PNG or JPEG up to 12 megapixels.")
        )
    image = reader.read()
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    if image.isNull():
        raise ValueError(tr("不能读取图片", "Could not read the image."))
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
        raise ValueError(tr("不能处理图片", "Could not process the image."))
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

        self.entry = QWidget()
        entry = QVBoxLayout(self.entry)
        entry.setContentsMargins(0, 0, 0, 0)
        entry.setSpacing(0)
        center = Qt.AlignmentFlag.AlignHCenter
        self.emblem = WelcomeMark()
        entry.addWidget(self.emblem, alignment=center)
        entry.addSpacing(16)
        self.headline = _label(tr("想建什么？", "What would you like to build?"), "status")
        self.headline.setMinimumHeight(39)
        entry.addWidget(self.headline, alignment=center)
        entry.addSpacing(20)

        self.composer = QWidget()
        self.composer.setMaximumWidth(540)
        self.composer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        box = QVBoxLayout(self.composer)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(7)
        self.request_box = QWidget()
        self.request_box.setObjectName("composer")
        inputs = QHBoxLayout(self.request_box)
        inputs.setContentsMargins(5, 5, 5, 5)
        inputs.setSpacing(6)
        self.mode = ChoiceBox()
        self.mode.setObjectName("intent")
        self.mode.setAccessibleName(tr("任务类型", "Project type"))
        self.mode.addItem(tr("复刻地标", "Landmark"), "landmark")
        self.mode.addItem(tr("自由设计", "Custom"), "design")
        inputs.addWidget(self.mode)
        line = rule()
        line.setObjectName("split")
        line.setFixedSize(1, 20)
        inputs.addWidget(line)
        self.prompt = ChoiceBox()
        self.prompt.setObjectName("request")
        self.prompt.setAccessibleName(tr("建筑需求", "Design brief"))
        self.prompt.setEditable(True)
        self.prompt.setInsertPolicy(ChoiceBox.InsertPolicy.NoInsert)
        self.prompt.setMinimumWidth(110)
        self.prompt.setSizeAdjustPolicy(
            ChoiceBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.prompt.lineEdit().setMaxLength(8192)
        inputs.addWidget(self.prompt, 1)
        self.mode.setFixedWidth(114)
        self.create = _button(tr("生成蓝图", "Create blueprint"), self.generate, "design")
        inputs.addWidget(self.create)
        box.addWidget(self.request_box)

        self.backend = ChoiceBox()
        self.backend.setObjectName("intent")
        self.backend.setToolTip(tr("选择建筑模型", "Choose a design model"))
        self.backend.setAccessibleName(tr("建筑模型", "Design model"))
        self.backend.setFixedWidth(self.mode.width())
        for title, name in (
            (tr("离线设计", "Offline"), "offline"),
            (tr("经济 · API", "API"), "economy"),
            ("Codex", "codex"),
        ):
            self.backend.addItem(title, name)
        self.options_btn = action("", self.backend_settings, "model")
        self.options_btn.setAccessibleName(tr("建筑模型设置", "Design model settings"))
        self.preferences_btn = action(tr("设计选项", "Options"), self.toggle_options, "settings")
        self.preferences_btn.setCheckable(True)
        self.preferences_btn.setAutoDefault(False)
        self.photo = action(tr("参考图", "Reference"), self.select_image, "photo")
        self.thumbnail = QLabel()
        self.thumbnail.setFixedSize(38, 28)
        self.thumbnail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumbnail.hide()
        controls = QHBoxLayout()
        controls.setContentsMargins(5, 0, 5, 0)
        controls.setSpacing(1)
        controls.addStretch()
        for item in (self.photo, self.thumbnail, self.preferences_btn):
            controls.addWidget(item)
        box.addLayout(controls)

        self.preferences_box = QWidget()
        self.preferences_box.hide()
        self.height_box = QSpinBox()
        self.height_box.setObjectName("compact")
        self.height_box.setRange(12, 384)
        self.height_box.setValue(96)
        self.height_box.setPrefix(tr("高 ", "Height "))
        self.height_box.setSuffix(tr(" 格", " blocks"))
        self.auto = QCheckBox(tr("自动勘测", "Auto-survey"))
        self.auto.setChecked(not self.simulated)
        self.auto.setToolTip(
            tr(
                "读取附近已加载地形并比较场地。关闭后可先做设计。",
                "Survey loaded terrain and compare sites. Turn off to design first.",
            )
        )
        self.online = QCheckBox(tr("联网查资料", "Online research"))
        self.online.setToolTip(
            tr(
                "下载公开参考图。未知建筑名称会发送到 Wikidata。",
                "Download public reference images. Unknown names go to Wikidata.",
            )
        )
        options = QHBoxLayout(self.preferences_box)
        options.setContentsMargins(10, 1, 10, 3)
        options.setSpacing(26)
        for item in (self.height_box, self.auto, self.online):
            options.addWidget(item)
        options.addStretch()
        box.addWidget(self.preferences_box)
        wrap = QHBoxLayout()
        wrap.addStretch(1)
        wrap.addWidget(self.composer, 100)
        wrap.addStretch(1)
        entry.addLayout(wrap)
        self.guide = _label("")
        self.guide.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.guide.setWordWrap(True)
        self.guide.setFixedWidth(536)
        entry.addWidget(self.guide, alignment=center)
        self.activity = _label("", "secondary")
        self.activity.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.activity.setMaximumHeight(76)
        self.activity.setWordWrap(True)
        entry.addWidget(self.activity)
        entry.addSpacing(19)
        self.new_btn = action(tr("新任务", "New"), self.new_task, "plus")
        self.tasks_btn = action(tr("任务记录", "Task history"), self.resume_tasks, "task")
        self.history_btn = action(tr("建筑档案", "Library"), self.history, "archive")
        self.import_btn = action(tr("导入蓝图", "Import"), self.import_file, "import")
        self.import_btn.setToolTip(
            tr("导入蓝图、GeoJSON 或三维模型", "Open a blueprint, GeoJSON or 3D model")
        )
        links = QWidget()
        links.setFixedWidth(412)
        shortcuts = QVBoxLayout(links)
        shortcuts.setContentsMargins(0, 0, 0, 0)
        shortcuts.setSpacing(9)
        shortcuts.addWidget(rule())
        links_row = QHBoxLayout()
        links_row.addStretch()
        links_row.addWidget(self.import_btn)
        links_row.addStretch()
        shortcuts.addLayout(links_row)
        entry.addWidget(links, alignment=center)
        entry.addStretch(5)
        self.header = QWidget()
        bar = QHBoxLayout(self.header)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(4)
        bar.addStretch()
        bar.addWidget(self.new_btn)
        self.header.hide()
        self._entry_rows = controls, links_row
        self._studio_bar = bar
        self._in_preview = None
        self._delta_text = ""
        self._error_text = ""
        layout.addWidget(self.header)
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
        self.info.setTabChangesFocus(True)
        self.info.setReadOnly(True)
        self.info.setAccessibleName(tr("设计与验收", "Design and inspection"))
        side.addWidget(self.info, 1)
        self.modify = _button(tr("调整", "Edit"), self.revise)
        self.feedback_btn = _button(tr("反馈", "Feedback"), self.continue_design)
        self.more = QPushButton(tr("更多", "More"))
        self.more.setObjectName("more")
        self.more.setAccessibleName(tr("构件、导出与诊断", "Parts, export and diagnostics"))
        menu = QMenu(self.more)
        for title, fn in (
            (tr("检查与调整构件", "Inspect and edit parts"), partial(inspect_parts, self)),
            (tr("对比独立参考模型", "Compare with a reference model"), self.compare),
            (tr("八项审美复核", "Rate eight design criteria"), self.score),
            (tr("材料、来源与诊断", "Materials, sources and diagnostics"), self.details),
            (tr("导出 Java NBT", "Export Java NBT"), partial(self.export, False)),
            (tr("导出 Sponge v3", "Export Sponge v3"), partial(self.export, True)),
            (tr("保存当前视图", "Save current view"), self.screenshot),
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
        self.footer_rule = rule()
        layout.addWidget(self.footer_rule)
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
        self.scan = action(tr("勘测选址", "Survey"), self.locate, "pin")
        self.sites_btn = _button(tr("场地对比", "Compare sites"), self.sites)
        self.pause = _button(tr("暂停", "Pause"), self.pause_task)
        self.cancel = _button(tr("取消", "Cancel"), self.cancel_task)
        self.undo = _button(tr("回滚", "Roll back"), partial(self.confirm, True))
        self.build = _button(
            tr("审核施工", "Review build"), partial(self.confirm, False), "primary"
        )
        self.diagnostics = action(tr("诊断", "Design diagnostics"), self.details, "logs")
        self.world_note = _label("")
        self.subtitle.setProperty("i18nData", True)
        self.status.setMinimumWidth(0)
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
        self.prompt.lineEdit().returnPressed.connect(self.submit_request)
        self.auto.toggled.connect(self.hints)
        self.online.toggled.connect(self.hints)
        self.theme(False)
        self.switch()
        self.update_buttons()
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.CursorShape.PointingHandCursor)

    def submit_request(self):
        if (
            self.backend.currentData() == "offline"
            and self.create.isVisible()
            and self.create.isEnabled()
            and not self.future
        ):
            self.create.click()

    def toggle_options(self):
        self.preferences_box.setVisible(self.preferences_btn.isChecked())
        self.hints()

    def _arrange_actions(self, preview: bool) -> None:
        if preview == self._in_preview:
            return
        self._in_preview = preview
        self.header.setVisible(preview)
        controls, links = self._entry_rows
        # Reuse the controls, their state and their signal connections in both views.
        for button in (self.backend, self.options_btn, self.tasks_btn, self.history_btn):
            if button.parentWidget():
                button.parentWidget().layout().removeWidget(button)
        row = self._studio_bar if preview else controls
        row.insertWidget(0, self.backend)
        row.insertWidget(1, self.options_btn)
        for button in (self.history_btn, self.tasks_btn):
            if preview:
                self._studio_bar.addWidget(button)
            else:
                links.insertWidget(links.count() - 1, button)
            button.show()
        self.backend.show()
        self.hints()

    def theme(self, light: bool) -> None:
        colors = appearance.LIGHT if light else appearance.DARK
        for button, symbol in self.icons.items():
            button.setIcon(appearance.icon(symbol, 16, colors["secondary"]))
        self.emblem.set_theme(light, motion=True)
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
        self._world_caption()
        self.update_buttons()

    def _world_caption(self):
        world, busy = self._world, self.companion_busy
        if world is None:
            return
        self.world_note.setText(
            tr("模拟模式 · 仅预览", "Mock mode · Preview only")
            if self.simulated
            else tr("伙伴运行中 · 施工前请停止伙伴", "Stop your companion before building")
            if busy
            else tr(
                "发现本机世界 · 施工另需授权", "Local world detected · Building requires approval"
            )
            if world.player
            else tr(
                "未发现单人世界 · 可离线预览", "No local world detected · Offline preview available"
            )
        )
        self.world_note.setToolTip(world_message(world))

    def backend_settings(self):
        if self.backend.currentData() == "codex":
            self.configure_codex()
        elif self.backend.currentData() == "economy":
            self.configure()

    def new_task(self):
        if self.future:
            return
        if self.project and self.project.reversible and "verified" not in self.project.activity:
            if not self.ask(
                tr("保留未完施工", "Keep this unfinished build?"),
                tr(
                    "当前批次将保留在建筑档案中。确认离开并新建设计？",
                    "The library will keep your batch records. Leave and start a new design?",
                ),
            ):
                return
        self.invalidate()
        self.status.setText(
            tr(
                "原方案保留在建筑档案或任务记录中。",
                "Find the previous design in Library or Task history.",
            )
        )
        self.prompt.setFocus()

    def hints(self):
        mode, backend = self.mode.currentData(), self.backend.currentData()
        online = backend != "offline"
        self.options_btn.setVisible(online)
        if online:
            model = self.codex["model"] if backend == "codex" else self.settings["model"]
            text = model or tr("连接账号", "Connect")
            if backend == "economy" and not self.settings["budget_usd"]:
                text = tr("设置预算", "Set budget")
            title = self.options_btn.fontMetrics().elidedText(
                text, Qt.TextElideMode.ElideRight, 134
            )
            self.options_btn.setText(title)
            self.options_btn.setToolTip(tr("建筑模型设置", "Design model settings") + " · " + text)
        self.height_box.setVisible(online or mode == "landmark")
        self.photo.setVisible(mode == "design")
        self.online.setVisible(mode == "landmark")
        parts = []
        if self.online.isChecked() and mode == "landmark":
            parts.append(tr("联网查资料已开启", "Online research on"))
        if self.preferences_btn.isChecked():
            parts.append(
                tr(
                    "读取附近地形，施工前另行确认。",
                    "Survey nearby terrain. Building requires separate approval.",
                )
                if self.auto.isChecked()
                else tr("仅生成蓝图，可稍后勘测选址。", "Design only. Survey the site later.")
            )
        self.guide.setText(" · ".join(parts))
        self.guide.setVisible(bool(parts))
        self.preferences_btn.setToolTip(
            tr("高度、地形勘测与参考资料", "Height, site survey and references")
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "inspector"):
            self.inspector.setFixedWidth(232 if self.width() < 780 else 250)
            self.hints()

    def scale(self):
        name = canonical_landmark(self.prompt.currentText())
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
            self.height_box.setToolTip(
                tr(
                    "巴黎圣母院 120–192 格启用构件重建，较低高度保留首轮简版。",
                    "Notre-Dame uses detailed parts at 120–192 blocks, fewer below 120.",
                )
            )

    def switch(self):
        self.invalidate()
        self.thumbnail.hide()
        self.photo_job = None
        self.picture = None
        self._choices(keep=False)
        self.scale()
        self.backend_changed()

    def _choices(self, *, keep: bool) -> None:
        # Keep custom requests verbatim. Only localize an actual preset selection.
        old = self.prompt.currentText()
        index = self.prompt.currentIndex()
        selected = index >= 0 and self.prompt.itemText(index) == old
        line = self.prompt.lineEdit()
        position = line.cursorPosition()
        with QSignalBlocker(self.prompt), QSignalBlocker(line):
            self.prompt.clear()
            if self.mode.currentData() == "landmark":
                self.prompt.addItems([landmark(r.name) for r in CATALOGUE])
                self.prompt.setPlaceholderText(tr("输入建筑名称", "Enter a landmark name"))
            else:
                self.prompt.addItems(
                    [
                        tr("日式别墅", "Japanese villa"),
                        tr("现代博物馆", "Modern museum"),
                        tr("哥特教堂", "Gothic church"),
                    ]
                )
                self.prompt.setPlaceholderText(tr("描述你想要的建筑", "Describe your design"))
            if keep and not selected:
                self.prompt.setEditText(old)
                line.setCursorPosition(position)
            else:
                self.prompt.setCurrentIndex(index if keep else 0)
        line.setPlaceholderText(self.prompt.placeholderText())

    def retranslate(self) -> None:
        self._choices(keep=True)
        self._world_caption()
        self.hints()
        self._progress_state = None
        self.seen_feed = ()
        if self.project:
            self._describe(self.project, refresh=True)
            self.camera_bar.retranslate()
            self.view.update()
        if self._error_text and not self.future:
            self.status.setText(message(self._error_text)[:180])
        self.update_buttons()

    def invalidate(self, *_args, keep_photo=False):
        self._error_text = ""
        if self.picture and (not keep_photo or self.project):
            self.picture = None
            self.photo.setText(tr("参考图", "Reference"))
            self.thumbnail.hide()
            self.status.setText(
                tr(
                    "需求已变更，已移除之前的参考图。需要时请重新选择。",
                    "The brief changed. Add the reference image again if you still need it.",
                )
            )
        if self.project is not None and self.future is None:
            self.project = None
            self.view.clear()
            self.info.clear()
            self.reference_photo.hide()
            self.thumbnail.hide()
            if self.photo_job:
                self.photo_job.cancel()
                self.photo_job = None
            self.status.setText(
                tr(
                    "需求已变更，请重新生成蓝图。原方案可从建筑档案找回。",
                    "Create a new blueprint. The previous one is in the library.",
                )
            )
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
        self._arrange_actions(p is not None)
        self.footer_rule.setVisible(bool(p or not free or self.status.text()))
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
            self.import_btn,
            self.preferences_btn,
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
                tr(
                    "请先在生存陪伴页停止伙伴，再审核计划。",
                    "Stop your companion before reviewing this plan.",
                )
                if self.companion_busy
                else tr(
                    "先查看本次计划。仅在单独确认后写入世界。",
                    "Review the plan first. Editing the world requires separate approval.",
                )
            )
        if not self._same_world() and free:
            self.status.setText(
                tr(
                    "游戏已断开或世界已变，恢复连接后请重新勘测或打开原记录。",
                    "World changed or disconnected. Reconnect and survey or reopen the record.",
                )
            )
        elif self.companion_busy and p and p.plan and free:
            self.status.setText(
                tr(
                    "施工或回滚前，请先停止生存伙伴。",
                    "Stop your companion before building or rolling back.",
                )
            )
        elif self.status.text() in (
            tr(
                "施工或回滚前，请先停止生存伙伴。",
                "Stop your companion before building or rolling back.",
            ),
            tr(
                "游戏已断开或世界已变，恢复连接后请重新勘测或打开原记录。",
                "World changed or disconnected. Reconnect and survey or reopen the record.",
            ),
        ):
            self.status.setText(
                tr(
                    "请重新核对当前世界与施工计划。",
                    "Review the current world and build plan again.",
                )
            )

    def start(self, fn, *args, callback=None):
        if self.future is not None:
            return
        self.callback = callback
        self.activity.clear()
        self.seen_feed = ()
        self._progress_state = None
        self._error_text = ""
        self._operation = (
            tr("正在勘测场地与规划地基", "Surveying sites and planning the foundation")
            if fn == self.harness.select
            else tr("正在恢复本地版本", "Restoring a local version")
            if fn in (self.harness.recover, self.agent.reopen)
            else tr("正在调整设计", "Updating the design")
            if fn == self.agent.revise
            else tr("正在处理", "Working")
        )
        self.future = self.worker.submit(fn, *args)
        self.status.setText(self._operation + "…")
        self.update_buttons()

    def poll(self):
        if self.delta and self.delta[1].done():
            project, job = self.delta
            self.delta = None
            if project is self.project and not job.cancelled() and not job.exception():
                self._delta_text = job.result()
                self.info.appendPlainText(message(self._delta_text))
        if self.photo_job and self.photo_job.done():
            job, self.photo_job = self.photo_job, None
            if not job.cancelled() and not job.exception():
                if self.project and self.project.reference:
                    self.last_photo = self.project.reference.photo, job.result()
                    self.show_image(job.result())
            else:
                self.info.appendPlainText(
                    tr(
                        "参考图暂不可用，资料页见来源。",
                        "Reference image unavailable. Check Sources for the original page.",
                    )
                )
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
                        tr(" · 正在取消", " · Cancelling")
                        if self.controls.cancel
                        else tr(" · 请求暂停", " · Pause requested")
                        if self.controls.pause
                        else ""
                    )
                    details = (
                        tr(" · 已确认 {} 批", " · Batches confirmed: {}").format(
                            self.controls.batches
                        )
                        if self.controls.batches
                        else ""
                    )
                    self.status.setText(
                        f"{message(phase)}  ·  {n:,} / {total:,}"
                        + tr(" 格", " blocks")
                        + details
                        + suffix
                    )
            elif active := self.harness.active:
                feed = self.harness.updates
                if feed and feed != self.seen_feed:
                    self.seen_feed = feed
                    self.activity.setText("\n".join(message(item) for item in feed[-3:-1]))
                    self.activity.setVisible(not self.project and len(feed) > 1)
                    self.status.setText(message(feed[-1])[:150])
                elif not feed:
                    self.status.setText(message(STAGES.get(active.phase, self._operation)) + "…")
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
                self.status.setText(message(str(result)))
        except CancelledError:
            self.status.setText(tr("任务已取消。", "Task cancelled."))
        except (ValueError, GameError, ModelError, OSError, CodexError) as exc:
            if hasattr(exc, "stats"):
                self._diagnostics = json.dumps(exc.stats, ensure_ascii=False)
            self._diagnostics = str(exc) + "\n" + self._diagnostics[:2048]
            self._error_text = error_summary(exc)
            self.status.setText(message(self._error_text)[:180])
            self.info.appendPlainText("\n" + message(self._error_text))
        except Exception:
            self.status.setText(
                tr(
                    "操作失败。请检查文件、存档及游戏连接。",
                    "Check the file, world save and game connection, then try again.",
                )
            )
        self.update_buttons()

    def select_image(self):
        if self.picture is not None:
            self.invalidate()
            self.status.setText(tr("已移除参考图。", "Reference image removed."))
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("本地参考图", "Choose a reference image"),
            "",
            tr("图片 (*.jpg *.jpeg *.png)", "Images (*.jpg *.jpeg *.png)"),
        )
        if path:

            def ready(data):
                self.invalidate()
                self.picture = data
                self.photo.setText(tr("清除参考图", "Remove image"))
                self.show_image(data)
                self.status.setText(
                    tr(
                        "参考图仅在确认模型调用后上传。",
                        "The image is sent only after you approve a model request.",
                    )
                )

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
            self.status.setText(
                tr("模拟模式不允许在线生成。", "Online generation is disabled in mock mode.")
            )
            return
        if not self.codex["model"]:
            self.configure_codex()
        if not self.codex["model"]:
            return
        cfg = self.codex.copy()
        if self.ask(
            tr("确认使用 Codex 订阅额度", "Confirm Codex subscription usage"),
            tr(
                "{model} · {effort} · 1 轮 · 最多 {max_tools} 次建筑工具 · {timeout} 秒\n"
                "将需求、设计资料、所选图片、已有构件和渲染发送至官方 Codex。",
                "{model} · {effort} · 1 turn · Up to {max_tools} tool calls · {timeout} s\n"
                "Send the brief, references, selected images, parts and renders to Codex. ",
            ).format(**cfg)
            + (
                tr(
                    "包含附近地形摘要和局部查询。",
                    "This includes a terrain summary and local survey queries.",
                )
                if self.auto.isChecked()
                else ""
            )
            + tr(
                "\n仅使用现有订阅，可随时中断。实际用量以官方为准。此操作不授权施工。",
                "\nUse the current subscription only. You can interrupt the turn at any time. "
                "Codex tracks actual usage. This does not authorize construction.",
            ),
        ):
            return CodexBackend(cfg)

    def resume_tasks(self):
        self.start(
            asyncio.to_thread, Task.recent, self.agent.archive.root, callback=self.choose_task
        )

    def choose_task(self, tasks):
        if not tasks:
            self.status.setText(tr("暂无可恢复的建筑任务。", "No design tasks to resume."))
            return
        labels = {
            "working": tr("中断待检查", "Interrupted · Check status"),
            "failed": tr("未完成", "Incomplete"),
            "cancelled": tr("已取消", "Cancelled"),
            "verified": tr("已验收", "Verified"),
            "reverted": tr("已回滚", "Rolled back"),
            "interrupted": tr("已中断", "Interrupted"),
            "draft": tr("草稿", "Draft"),
            "preview": tr("预览", "Preview"),
            "review": tr("待审核", "Awaiting review"),
            "paused": tr("已暂停", "Paused"),
        }
        sources = {
            "offline": tr("离线设计", "Offline"),
            "economy": tr("经济 · API", "API"),
            "codex": "Codex",
        }
        rows = [
            f"{sources.get(t.backend, t.backend)} · {message(STAGES[t.phase])} · "
            f"{labels.get(t.status, tr('待检查', 'Check status'))} · "
            f"{(landmark(t.request) if t.mode == 'landmark' else t.request)[:26]} · "
            f"{t.id[:6]}"
            for t in tasks
        ]
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("任务记录", "Task history"))
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)
        layout.addWidget(_label(dialog.windowTitle(), "title"))
        choices = ChoiceBox()
        choices.setAccessibleName(dialog.windowTitle())
        choices.addItems(rows)
        layout.addWidget(choices)
        layout.addWidget(
            _label(
                tr(
                    "打开检查点，施工始终需要重新授权。",
                    "Open a checkpoint. Building requires fresh approval.",
                )
            )
        )
        self.buttons(dialog, layout)
        accepted = dialog.exec()
        index = choices.currentIndex()
        dialog.deleteLater()
        if not accepted or index < 0:
            self.status.setText(tr("未更换任务。", "Current task unchanged."))
            return
        task = tasks[index]
        # Matching titles and sizes are common. Never retain the previous task's plan.
        self.invalidate()
        self.picture = None
        self.thumbnail.hide()
        self.photo.setText(tr("参考图", "Reference"))
        self.online.setChecked(False)
        if task.mode != "import":
            self.mode.setCurrentIndex(self.mode.findData(task.mode))
        self.backend.setCurrentIndex(self.backend.findData(task.backend))
        if task.mode != "import":
            self.prompt.setCurrentText(
                landmark(task.request) if task.mode == "landmark" else task.request
            )
        self.height_box.setValue(task.height)
        self._diagnostics = "\n".join(e["summary"] for e in task.events)
        if task.version or task.draft:
            self.start(self.harness.recover, task.id)
        elif task.mode == "import":
            self.status.setText(
                tr(
                    "该任务没有可恢复的蓝图，请重新导入原文件。",
                    "This task has no saved blueprint. Import the original file again.",
                )
            )
        elif task.backend == "codex" and task.thread:
            text, ok = QInputDialog.getMultiLineText(
                self,
                tr("继续设计", "Resume design"),
                tr("本轮补充", "Additional instructions"),
                tr(
                    "从上次中断处继续，重新检查可用工具和版本。",
                    "Resume where you left off. Recheck the available tools and versions.",
                ),
            )
            if ok and text.strip() and (backend := self.professional()):
                self.start(
                    self.harness.design,
                    backend,
                    Request(task.mode, text, task.height, self.auto.isChecked(), resume=task.id),
                )
        else:
            self.status.setText(
                tr(
                    "已恢复需求。请检查参数后重新生成。",
                    "Brief restored. Check the options before generating again.",
                )
            )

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
            self.status.setText(tr("场地未变更。", "Site unchanged."))

    def import_file(self) -> None:
        if self.future or self.project:
            return
        filename, _ = QFileDialog.getOpenFileName(
            self,
            tr("导入有使用权的本地资料", "Import a file you have permission to use"),
            "",
            _files(),
        )
        if not filename:
            return
        ext = Path(filename).suffix.lower()
        height = self.height_box.value()
        solid = False
        if ext not in (".nbt", ".schem"):
            dialog = QDialog(self)
            dialog.setWindowTitle(tr("导入选项", "Import options"))
            form = QFormLayout(dialog)
            size = QSpinBox()
            size.setRange(12, 384)
            size.setValue(height)
            form.addRow(tr("高度（格）", "Height (blocks)"), size)
            fill = QCheckBox(tr("填充封闭模型", "Fill closed meshes"))
            if ext != ".geojson":
                form.addRow(fill)
            self.buttons(dialog, form)
            accepted = dialog.exec()
            height, solid = size.value(), fill.isChecked()
            dialog.deleteLater()
            if not accepted:
                return
        self.backend.setCurrentIndex(self.backend.findData("offline"))
        self.invalidate()
        self.start(
            self.harness.design,
            DeterministicBackend(),
            Request("import", filename, height, self.auto.isChecked(), solid=solid),
        )

    def generate(self):
        mode = self.mode.currentData()
        text = self.prompt.currentText().strip()
        if not text:
            self.status.setText(tr("请先填写建筑需求。", "Enter a design brief first."))
            self.update_buttons()
            self.prompt.setFocus()
            return
        if mode == "landmark":
            text = canonical_landmark(text)
        backend = DeterministicBackend()
        if self.backend.currentData() == "codex":
            backend = self.professional()
            if not backend:
                return
        elif self.backend.currentData() == "economy":
            model = self.settings.copy()
            if self.simulated or model["budget_usd"] <= 0:
                self.status.setText(
                    tr(
                        "模拟模式或零预算不允许在线生成。",
                        "Online generation is disabled in mock mode or when the budget is zero.",
                    )
                )
                return
            if not self.ask(
                tr("确认模型费用", "Confirm API charges"),
                tr(
                    "将需求、公开资料、所选图片与勘测摘要发送至 {base_url}\n"
                    "模型 {model}，本轮预算 {budget_usd} USD。确认调用？",
                    "Send the brief, public references, selected images and survey summary to "
                    "{base_url}\nUse {model} with a budget of USD {budget_usd} for this turn?",
                ).format(**model),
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
                False,
                self.picture,
            ),
        )

    def codex_revision(self, project):
        if not (project.meta.get("program") or project.meta.get("recipe") or project.reference):
            self.status.setText(
                tr(
                    "此版本没有可续改的程序。可用「调整」修改材料，或在任务记录中找回原稿。",
                    "No editable program. Use Edit or reopen the original in Task history.",
                )
            )
            return
        text, ok = self.feedback(tr("Codex · 修改方案", "Codex · Revise design"), "")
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
        layout.addWidget(
            _label(
                tr("{}   ·   版本 {}", "{}   ·   Version {}").format(
                    landmark(bp.name)[:25], bp.version[:8]
                )
            )
        )
        text = QPlainTextEdit(initial)
        text.setObjectName("feedback")
        text.setPlaceholderText(
            tr(
                "说明要保留和修改的部分，例如保留主体，重新设计入口。",
                "What should change? For example, keep the structure and redesign the entrance.",
            )
        )
        layout.addWidget(text, 1)
        resurvey = QCheckBox(
            tr("重新勘测并提供地形摘要", "Survey again and share a terrain summary")
        )
        resurvey.setChecked(self.auto.isChecked())
        layout.addWidget(resurvey)
        actions = QHBoxLayout()
        actions.addWidget(
            _label(
                tr(
                    "下一步确认用量，不会授权施工。",
                    "Next, confirm usage only. Building requires separate approval.",
                )
            )
        )
        actions.addStretch()
        actions.addWidget(_button(tr("取消", "Cancel"), dialog.reject))
        next_step = _button(tr("下一步", "Next"), dialog.accept, "primary")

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
                tr("模拟模式不允许在线反馈。", "Online feedback is disabled in mock mode.")
                if self.simulated
                else tr(
                    "离线可用「调整」或「更多」修改构件。自然语言反馈请先选择专业或经济模式。",
                    "Use Edit or More offline. Select Codex or API for written feedback.",
                )
            )
            return
        if self.backend.currentData() == "codex":
            self.codex_revision(self.project)
            return
        project = self.project
        prior = project.meta.get("recipe")
        ref = project.reference
        if not prior and not ref:
            self.status.setText(
                tr(
                    "请选择带资料的地标或可编辑的自由设计。",
                    "Choose a landmark with references or an editable custom design.",
                )
            )
            return
        config = self.settings.copy()
        if self.simulated or config["budget_usd"] <= 0:
            self.status.setText(
                tr(
                    "模拟模式或零预算不允许在线生成。",
                    "Online generation is disabled in mock mode or when the budget is zero.",
                )
            )
            return
        title = (
            tr("续改现有配方", "Revise the current design")
            if prior
            else tr("使用地标资料另行设计", "Create a new design from landmark references")
        )
        default = (
            tr(
                "请复核局部投影与尺寸，修订不连通的构件。",
                "Review the detail views and dimensions, then reconnect any detached parts.",
            )
            if prior
            else tr(
                "按证据独立设计{}，总高 {} 格，西面朝向 −Z。",
                "Create a new design for {} using the references. Set the height to {} blocks "
                "and face the west façade toward −Z.",
            ).format(landmark(ref.name), project.blueprint.size[1])
        )
        text, ok = self.feedback(title, default)
        if not ok or not text.strip():
            return
        contents = [tr("设计要求", "the design brief")]
        if self.auto.isChecked():
            contents.append(tr("地形摘要", "a terrain summary"))
        if ref:
            contents.append(
                tr("公开建筑资料或手工尺寸", "public building references or supplied dimensions")
            )
        if prior:
            contents.append(
                tr(
                    "配方摘要、所查询的局部定义与投影",
                    "a recipe summary, requested part definitions and projections",
                )
            )
        prompt = tr(
            "将{content}发送至 {base_url}\n模型 {model}，本次预算 {budget_usd} USD。确认调用？",
            "Send {content} to {base_url}\nUse {model} for up to USD {budget_usd}?",
        ).format(content=(", " if is_english() else "、").join(contents), **config)
        if self.ask(tr("确认模型费用", "Confirm API charges"), prompt):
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
                self.prompt.setCurrentText(
                    landmark(p.meta["request"])
                    if p.meta["mode"] == "landmark"
                    else p.meta["request"]
                )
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
        self._describe(p)
        self.update_buttons()

    def _describe(self, p: Project, refresh: bool = False) -> None:
        bp = p.blueprint
        self.build.setText(
            tr("审核续建", "Review resumption")
            if "intent" in p.activity and p.allowed
            else tr("审核施工", "Review build")
        )
        self.undo.setText(
            tr("继续回滚", "Resume rollback")
            if p.reversible and "rollback_start" in p.activity
            else tr("回滚", "Roll back")
        )
        self.subtitle.setText(
            self.subtitle.fontMetrics().elidedText(
                landmark(bp.name) if p.reference else bp.name,
                Qt.TextElideMode.ElideRight,
                self.inspector.width() - 4,
            )
        )
        self.subtitle.setToolTip(landmark(bp.name) if p.reference else bp.name)
        self.version.setText(f"{describe_source(p.meta, bp)}  ·  {bp.version[:8]}")
        self.version.setToolTip(method_label(bp.method) + " · " + bp.version)
        self.metrics.setText(
            " × ".join(map(str, bp.size))
            + tr(" 格   ·   {:,} 格", "   ·   {:,} blocks").format(len(bp.blocks))
        )
        if not refresh:
            self.reference_photo.hide()
        lines = []
        if model := p.meta.get("model"):
            lines += [tr("设计模型  {}", "Design model  {}").format(model), ""]
        if p.meta.get("unverified_candidates"):
            lines += [
                tr("Wikidata 候选 · 尺寸未经核实", "Wikidata matches · Dimensions unverified"),
                tr("详见更多中的来源与诊断。", "See sources under More."),
            ]
        if p.meta.get("artifacts"):
            lines.append(
                tr("设计提交说明 · 场地以当前勘测为准", "Design notes · Using the current survey")
            )
            lines.append(p.meta["artifacts"].get("summary", ""))
        if ref := p.reference:
            lines += [
                tr("原宽高深 ", "Original W × H × D   ")
                + f"{ref.width_m:g} × {ref.height_m:g} × {ref.depth_m:g} m",
                tr("每格约 {:.2f} m", "About {:.2f} m per block").format(1 / p.meta["scale"]),
                message(p.meta["review"]["summary"]),
                message(ref.description),
            ]
            if (
                not refresh
                and ref.photo
                and self.online.isChecked()
                and self.mode.currentData() == "landmark"
            ):
                if self.last_photo and self.last_photo[0] == ref.photo:
                    self.show_image(self.last_photo[1])
                else:
                    self.photo_job = self.worker.submit(asyncio.to_thread, fetch_photo, ref)
            if ref.photo and self.online.isChecked():
                lines += [ref.credit.split(" · http")[0]]
        elif self.picture and p.meta.get("recipe"):
            self.show_image(self.picture)
        if p.meta.get("edit_warning"):
            lines.append(message(p.meta["edit_warning"]))
        if p.meta.get("parts"):
            lines += [
                tr(
                    "{} 个构件 · 更多 → 检查与调整构件", "Parts: {} · More → Inspect and edit parts"
                ).format(len(p.meta["parts"]))
            ]
        if p.meta.get("assembly"):
            n = len(p.meta["assembly"]["components"])
            lines += [
                tr(
                    "命名构件 {} 个 · 连通分量 {}", "Named parts: {} · Connected components: {}"
                ).format(n, p.meta["assembly"]["connected_parts"])
            ]
        if p.plan:
            plan = p.plan
            stats = plan.stats
            lines = [
                tr("场地  ·  {} 个候选", "Candidate sites  ·  {}").format(len(p.choices))
                if p.choices
                else tr("恢复的施工场地", "Restored build site"),
                tr("起点    {}", "Origin    {}").format(plan.origin),
                tr(
                    "朝向    {}°    ·    高差 {} 格", "Facing    {}°    ·    Elevation range {}"
                ).format(plan.turns * 90, stats.get("relief", 0)),
                tr(
                    "地基    {:,} 格    ·    入口 {:,} 格", "Foundation  {:,}   ·   Entrance  {:,}"
                ).format(
                    stats.get("foundation", len(plan.foundation)),
                    stats.get("path", len(plan.approach)),
                ),
                tr("替换    {:,} 格原有方块", "Blocks to replace    {:,}").format(
                    len(plan.originals)
                ),
                tr("范围    {:,} 格变更", "Total edits    {:,}").format(plan.count),
                "",
                *lines,
            ]
            if not plan.world.writable:
                lines.insert(
                    0, tr("服务器未授予写入权限。", "The server has not granted build permission.")
                )
            if blocks := bp.materials.keys() - plan.world.materials - {"air"}:
                lines.insert(
                    0,
                    tr("仅限预览的材料 ", "Preview-only materials · ")
                    + (", " if is_english() else "、").join(sorted(blocks)[:6]),
                )
        elif p.survey:
            lines.insert(
                0, tr("尚无可用场地 · 查看场地对比", "No suitable site · Compare sites for details")
            )
        structure = p.meta.get("structure", {})
        if "components" in structure:
            if lines:
                lines.append("")
            lines += [
                tr("结构检查", "Structure check"),
                tr(
                    "连通部分 {} 个    ·    待复核 {} 处", "Components: {}    ·    To review: {}"
                ).format(structure["components"], sum(structure.get("risks", {}).values())),
                tr("未连接底层 {:,} 格", "Blocks disconnected from base: {:,}").format(
                    structure["disconnected_cells"]
                ),
                tr("材料 {} 种    ·    灯具 {} 格", "Materials: {}   ·   Light blocks: {}").format(
                    len(bp.materials), structure.get("counts", {}).get("fixtures", 0)
                ),
            ]
        elif structure.get("summary"):
            lines.append(message(structure["summary"]))
        if p.previous:
            lines += [
                tr("上版 {} · 选择版本差异查看改动", "Select Changes to compare with {}.").format(
                    p.previous.version[:8]
                ),
                tr("绿色新增，橙色修改，红色移除。", "Green added · Amber changed · Red removed"),
            ]
            if not refresh:
                self._delta_text = ""
                self.delta = (p, self.worker.submit(asyncio.to_thread, _count_diff, bp, p.previous))
            elif self._delta_text:
                lines.append(message(self._delta_text))
        if p.meta.get("draft"):
            lines.insert(
                0,
                tr(
                    "未提交草稿 · 请通过反馈继续设计。",
                    "Unsubmitted draft · Use Feedback to continue.",
                ),
            )
        if p.meta.get("last_result"):
            lines += [
                tr(
                    "已有执行记录，详见材料、来源与诊断。",
                    "See the build record under More → Materials, sources and diagnostics.",
                )
            ]
        self.info.setPlainText("\n".join(lines))
        if refresh and self.future:
            return
        if refresh and (last := p.meta.get("last_result")) and "phase" in last:
            if last["phase"] not in {"verified", "reverted", "paused", "cancelled"}:
                return
            self._receipt(last)
            return
        self.status.setText(
            message(p.message)
            if p.message
            else (
                tr(
                    "核对蓝图和施工范围后再授权。",
                    "Review the blueprint and bounds before approving.",
                )
                if p.allowed
                else tr(
                    "仅预览 · 请勘测场地并检查材料与权限。",
                    "Preview only · Survey the site and check materials and permissions.",
                )
            )
        )

    def locate(self):
        self.start(self.harness.select, self.project)

    def revise(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("另存新方案", "Save as a new design"))
        form = QFormLayout(dialog)
        turns = ChoiceBox()
        turns.addItems(
            [
                tr("保持朝向", "Keep orientation"),
                tr("旋转 90°", "Rotate 90°"),
                tr("旋转 180°", "Rotate 180°"),
                tr("旋转 270°", "Rotate 270°"),
            ]
        )
        form.addRow(tr("变换", "Transform"), turns)
        mirror = QCheckBox(tr("沿 X 镜像", "Mirror along X"))
        form.addRow(mirror)
        old, new = ChoiceBox(), ChoiceBox()
        old.addItems(list(self.project.blueprint.materials))
        new.addItems([tr("保持材料", "Keep material"), *sorted(PALETTE)])
        form.addRow(tr("原材料", "Original material"), old)
        form.addRow(tr("替换为", "Replace with"), new)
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
                self.status.setText(tr("暂无本地建筑档案。", "No saved blueprints yet."))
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
                self.photo.setText(tr("参考图", "Reference"))
                self.start(self.agent.reopen, version, parent, key)

        self.start(asyncio.to_thread, self.agent.archive.entries, page, callback=select)

    def compare(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr(
                "选择有使用权的独立参考模型或蓝图",
                "Choose an independent reference you have permission to use",
            ),
            "",
            _files(),
        )
        if not path:
            return
        turns, ok = QInputDialog.getInt(
            self,
            tr("对齐参考", "Align reference"),
            tr(
                "参考模型绕竖轴旋转次数（每次 90°）", "Number of 90° turns around the vertical axis"
            ),
            0,
            0,
            3,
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
                raise ValueError(
                    tr(
                        "相同输入无法佐证还原度，请选择独立参考。",
                        "Choose an independent reference to check fidelity.",
                    )
                )
            result = compare(bp, ref, turns)
            result["source"] = source
            self.agent.archive.record(bp.version, "comparison", result=result)
            return result

        def done(result):
            project.meta["comparison"] = result
            self.info.appendPlainText("\n" + message(result["summary"]))
            self.status.setText(
                tr(
                    "已记录几何对比。请核对来源独立性、朝向、实心或空心范围。",
                    "Check source independence, orientation and solid or hollow regions.",
                )
            )

        self.start(asyncio.to_thread, calculate, callback=done)

    def export(self, sponge):
        bp = self.project.blueprint
        suffix = ".schem" if sponge else ".nbt"
        name, _ = QFileDialog.getSaveFileName(
            self, tr("保存蓝图", "Save blueprint"), bp.version[:10] + suffix, "*" + suffix
        )
        if name:
            self.saving = True
            self.start(asyncio.to_thread, lambda: atomic_save(Path(name), encode(bp, sponge)))

    def screenshot(self):
        if not self.view.ready:
            self.status.setText(
                tr(
                    "请在当前视角渲染完成后保存。",
                    "Wait for the current view to finish rendering before saving.",
                )
            )
            return
        name, _ = QFileDialog.getSaveFileName(
            self, tr("保存当前视图", "Save current view"), "architect.png", "PNG (*.png)"
        )
        if name:
            image = self.view.frame

            def store():
                buffer = QBuffer()
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                if not image.save(buffer, "PNG"):
                    raise ValueError(tr("视图编码失败", "Could not encode this view."))
                return atomic_save(Path(name), bytes(buffer.data()))

            self.saving = True
            self.start(asyncio.to_thread, store)

    @staticmethod
    def buttons(dialog, layout):
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("确定", "OK"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("取消", "Cancel"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

    def details(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("检查报告与来源", "Inspection report and sources"))
        dialog.resize(530, 470)
        layout = QVBoxLayout(dialog)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        report = {
            tr("诊断", "Design diagnostics"): self._diagnostics,
            tr("当前会话工具", "Session tools"): self.harness.feed,
        }
        if self.project:
            report.update(
                {k: v for k, v in self.project.meta.items() if k not in ("spans", "program")}
            )
            report[tr("材料", "Materials")] = self.project.blueprint.materials
            if self.project.plan:
                report[tr("场地", "Site")] = self.project.plan.stats

        text.setPlainText(json.dumps(report, indent=2, ensure_ascii=False))
        layout.addWidget(text)
        dialog.exec()

    def score(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("玩家审美复核", "Rate the design"))
        form = QFormLayout(dialog)
        fields = {}
        for name, tip in REVIEW.items():
            spin = QSpinBox()
            spin.setRange(0, 3)
            spin.setToolTip(message(tip))
            fields[name] = spin
            form.addRow(message(name), spin)
        self.buttons(dialog, form)
        if dialog.exec():
            report = aesthetic_review({k: v.value() for k, v in fields.items()})
            self.info.appendPlainText(tr("已记录本次玩家审美评价。", "Design rating recorded."))
            self.start(
                asyncio.to_thread,
                partial(
                    self.agent.archive.record, self.project.blueprint.version, "aesthetic", **report
                ),
                callback=lambda _: self.status.setText(tr("复核已记录。", "Review recorded.")),
            )

    def ask(self, title, text):
        dialog = QMessageBox(self)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(text)
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.button(QMessageBox.StandardButton.Yes).setText(tr("确认", "Confirm"))
        dialog.button(QMessageBox.StandardButton.No).setText(tr("取消", "Cancel"))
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
        self.project.meta["last_result"] = result
        self._describe(self.project, refresh=True)

    def _receipt(self, result):
        phase = result["phase"]
        self.build.setText(
            tr("继续施工", "Resume build") if phase == "paused" else tr("审核施工", "Review build")
        )
        if phase in ("verified", "reverted"):
            self.info.setPlainText(
                (
                    tr(
                        "直接编辑目标已恢复。自然变化可能保留。",
                        "Directly edited blocks restored. Natural changes may remain.",
                    )
                    if phase == "reverted"
                    else tr(
                        "目标方块已验证。外观质量请在游戏内检查。",
                        "Target blocks verified. Check the appearance in game.",
                    )
                )
                + tr(
                    "\n核对 {checked:,} 格 · 差异 {mismatches:,} 格\n"
                    "承重面变化 {ground_changes:,} 格\n\n",
                    "\nChecked: {checked:,} · Mismatches: {mismatches:,}\n"
                    "Changed support blocks: {ground_changes:,}\n\n",
                ).format(**result)
                + self.info.toPlainText()
            )
        self.undo.setText(
            tr("继续回滚", "Resume rollback")
            if self.project.reversible and "rollback_start" in self.project.activity
            else tr("回滚", "Roll back")
        )
        self.status.setText(
            {
                "paused": tr(
                    "已暂停，继续前需重新审批。", "Paused. Review and approve again to resume."
                ),
                "cancelled": tr(
                    "已取消，可回滚已提交的批次。",
                    "Cancelled. Completed batches can be rolled back.",
                ),
                "verified": tr("回读完成", "World verification complete"),
                "reverted": tr("已回滚", "Rolled back"),
            }[phase]
            + (
                tr(
                    " · 一致 {checked:,} 格，地表变化 {ground_changes} 格",
                    " · {checked:,} blocks match · {ground_changes} surface changes",
                ).format(**result)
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
