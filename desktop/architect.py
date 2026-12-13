"""Native workbench. Only the dedicated confirmation dialog can dispatch an edit."""

import asyncio
import json
import math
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
    QSlider,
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

from .architect_codex import CodexDialog
from .architect_codex import preferences as codex_preferences
from .architect_parts import inspect_parts
from .architect_settings import ModelDialog, atomic_save, key_for, preferences
from .architect_site import SiteDialog, changes, heightmap
from .architect_view import Camera, Scene, Viewport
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
        self.waiting_frame = False
        self.photo_job = None
        self.settings = preferences()
        self.simulated = worker.controller.get_status().simulated
        self.checker = QTimer(self)
        self.checker.timeout.connect(self.poll)
        self.checker.start(65)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        def row():
            line = QHBoxLayout()
            line.setSpacing(7)
            layout.addLayout(line)
            return line

        header = row()
        header.addWidget(_button("‹  主页", back, "quiet"))
        header.addWidget(_label("建筑工作台", "title"))
        if self.simulated:
            header.addWidget(_label("模拟模式"))
        header.addStretch()
        self.history_btn = _button("建筑档案", self.history, "quiet")
        self.backend = QComboBox()
        for title, name in (
            ("离线模式", "offline"),
            ("经济 · API", "economy"),
            ("专业 · Codex", "codex"),
        ):
            self.backend.addItem(title, name)
        self.backend.setToolTip("经济模式默认 DeepSeek，可在 API 设置中切换服务商。")
        header.addWidget(self.backend)
        self.tasks_btn = _button("任务", self.resume_tasks, "quiet")
        self.codex_btn = _button("Codex 设置", self.configure_codex, "quiet")
        header.addWidget(self.tasks_btn)
        header.addWidget(self.history_btn)
        header.addWidget(self.codex_btn)
        header.addWidget(_button("API 设置", self.configure, "quiet"))
        inputs = row()
        self.mode = QComboBox()
        for title, mode in (
            ("真实建筑复刻", "landmark"),
            ("自由建筑设计", "design"),
            ("本地导入", "import"),
        ):
            self.mode.addItem(title, mode)
        inputs.addWidget(self.mode)
        self.prompt = QComboBox()
        self.prompt.setEditable(True)
        self.prompt.setMinimumWidth(100)
        self.prompt.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.prompt.lineEdit().setMaxLength(8192)
        inputs.addWidget(self.prompt, 1)
        self.height_box = QSpinBox()
        self.height_box.setRange(12, 384)
        self.height_box.setValue(96)
        self.height_box.setPrefix("高 ")
        self.height_box.setSuffix(" 格")
        inputs.addWidget(self.height_box)
        self.create = _button("生成蓝图", self.generate, "primary")
        inputs.addWidget(self.create)
        options = row()
        self.auto = QCheckBox("自动勘测")
        self.auto.setChecked(not self.simulated)
        self.auto.setEnabled(not self.simulated)
        self.online = QCheckBox("联网查资料与参考图")
        self.online.setToolTip("下载已核准的 Commons 参考图。未知建筑名称将发送到 Wikidata。")
        self.paid = QCheckBox("调用建筑模型")
        self.solid = QCheckBox("填充封闭模型")
        self.photo = _button("参考图", self.select_image, "quiet")
        for widget in (self.auto, self.online, self.paid, self.solid, self.photo):
            options.addWidget(widget)
        options.addStretch()
        self.modify = _button("调整方案", self.revise)
        self.more = QPushButton("更多")
        menu = QMenu(self.more)
        for title, fn in (
            ("检查与调整构件", partial(inspect_parts, self)),
            ("模型另行设计或续改", self.continue_design),
            ("导出 Java NBT", partial(self.export, False)),
            ("导出 Sponge v3", partial(self.export, True)),
            ("保存当前视图", self.screenshot),
            ("对比独立参考模型", self.compare),
            ("八项审美复核", self.score),
            ("检查报告与来源", self.details),
        ):
            menu.addAction(title).triggered.connect(lambda checked=False, f=fn: f())
        self.more.setMenu(menu)
        options.addWidget(self.modify)
        options.addWidget(self.more)
        body = row()
        layout.setStretchFactor(body, 1)
        self.view = Viewport(worker)
        body.addWidget(self.view, 1)
        side = QVBoxLayout()
        body.addLayout(side)
        self.subtitle = _label("设计与验收", "group")
        side.addWidget(self.subtitle)
        self.thumbnail = QLabel()
        self.thumbnail.setFixedSize(238, 134)
        self.thumbnail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumbnail.hide()
        side.addWidget(self.thumbnail)
        self.info = QPlainTextEdit()
        self.info.setFixedWidth(238)
        self.info.setMinimumHeight(74)
        self.info.setReadOnly(True)
        side.addWidget(self.info, 1)
        views = row()
        self.preset = QComboBox()
        self.preset.addItems(
            ["外观", "正面", "侧面", "俯视", "楼层平面", "剖面", "版本差异", "背面"]
        )
        self.preset.currentIndexChanged.connect(self.angle)
        views.addWidget(self.preset)
        self.layer = QSlider(Qt.Orientation.Horizontal)
        self.layer.setMinimum(0)
        self.layer.valueChanged.connect(self.clip)
        views.addWidget(self.layer, 1)
        self.level = _label("全部")
        views.addWidget(self.level)
        self.relief = QCheckBox("光影")
        self.relief.toggled.connect(lambda value: self.view.change(relief=value))
        views.addWidget(self.relief)
        self.night = QCheckBox("夜景")
        self.terrain = QCheckBox("地形")
        self.night.toggled.connect(lambda v: self.view.change(night=v))
        self.terrain.toggled.connect(lambda v: self.view.change(terrain=v))
        views.addWidget(self.night)
        views.addWidget(self.terrain)
        views.addWidget(_button("复位", self.reset, "quiet"))
        self.status = _label("先生成蓝图，再核对场地和授权范围。", "secondary")
        self.status.setWordWrap(True)
        self.status.setMaximumHeight(42)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setMaximumHeight(5)
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)
        footer = row()
        self.scan = _button("勘测选址", self.locate)
        self.pause = _button("暂停", self.pause_task)
        self.cancel = _button("取消", self.cancel_task)
        self.undo = _button("回滚", partial(self.confirm, True))
        self.build = _button("授权施工", partial(self.confirm, False), "primary")
        footer.addWidget(self.scan)
        self.sites_btn = _button("场地对比", self.sites)
        footer.addWidget(self.sites_btn)
        self.feedback_btn = _button("反馈", self.continue_design)
        footer.addWidget(self.feedback_btn)
        footer.addStretch()
        for btn in (self.pause, self.cancel, self.undo, self.build):
            footer.addWidget(btn)
        self.backend.currentIndexChanged.connect(self.backend_changed)
        self.mode.currentIndexChanged.connect(self.switch)
        self.paid.toggled.connect(
            lambda on: (
                self.backend.setCurrentIndex(1 if on else 0)
                if self.backend.currentData() != "codex"
                else None
            )
        )
        self.prompt.currentTextChanged.connect(self.scale)
        self.prompt.currentTextChanged.connect(self.invalidate)
        self.height_box.valueChanged.connect(self.invalidate)
        self.solid.toggled.connect(self.invalidate)
        self.switch()
        self.update_buttons()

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
        self.paid.setVisible(mode == "design" and self.backend.currentData() != "codex")
        self.photo.setVisible(mode == "design")
        self.online.setVisible(mode == "landmark")
        self.solid.setVisible(mode == "import")
        self.prompt.clear()
        self.prompt.lineEdit().setReadOnly(mode == "import")
        self.picture = None
        if mode == "landmark":
            self.prompt.addItems([r.name for r in CATALOGUE])
        elif mode == "design":
            self.prompt.addItems(["日式别墅", "现代博物馆", "哥特教堂"])
        else:
            self.prompt.addItem("选择本地蓝图或三维模型")
        self.height_box.setVisible(mode != "design" or self.backend.currentData() == "codex")
        self.create.setText("选择文件" if mode == "import" else "生成蓝图")
        self.scale()

    def invalidate(self):
        if self.picture:
            self.picture = None
            self.photo.setText("参考图")
            self.thumbnail.hide()
        if self.project is not None and self.future is None:
            self.project = None
            self.view.scene = self.view.frame = None
            self.view.update()
            self.info.clear()
            self.thumbnail.hide()
            self.photo_job = None
            self.subtitle.setText("设计与验收")
            self.status.setText("需求已变更，请重新生成蓝图。原方案可从建筑档案找回。")
            self.update_buttons()

    def update_buttons(self):
        free = self.future is None
        p = self.project
        for widget in (
            self.mode,
            self.create,
            self.history_btn,
            self.backend,
            self.tasks_btn,
            self.codex_btn,
            self.prompt,
            self.height_box,
            self.photo,
            self.solid,
            self.paid,
            self.online,
        ):
            widget.setEnabled(free)
        self.auto.setEnabled(free and not self.simulated)
        for widget in (self.more, self.modify, self.preset, self.layer):
            widget.setEnabled(free and bool(p))
        self.feedback_btn.setEnabled(free and bool(p))
        self.sites_btn.setEnabled(free and bool(p and p.survey))
        self.scan.setEnabled(free and bool(p and not p.meta.get("draft")) and not self.simulated)
        self.build.setEnabled(free and bool(p and p.allowed and self.view.frame is not None))
        self.pause.setEnabled(bool(self.controls))
        self.cancel.setEnabled(not free and not self.saving)
        self.undo.setEnabled(free and bool(p and p.reversible and self.view.frame))
        self.terrain.setEnabled(bool(p and p.plan))

    def start(self, fn, *args, callback=None):
        if self.future is not None:
            return
        self.callback = callback
        self.future = self.worker.submit(fn, *args)
        self.status.setText("正在处理…")
        self.update_buttons()

    def poll(self):
        if self.photo_job and self.photo_job.done():
            job, self.photo_job = self.photo_job, None
            if not job.cancelled() and not job.exception():
                self.show_image(job.result())
            else:
                self.info.appendPlainText("参考图暂不可用，资料页见来源。")
        if not self.future:
            if self.waiting_frame and self.view.frame is not None:
                self.waiting_frame = False
                self.update_buttons()
            return
        if not self.future.done():
            if self.controls:
                phase, n, total = self.controls.progress
                self.progress.setRange(0, total)
                self.progress.setValue(n)
                self.status.setText(f"{phase}  ·  {n:,} / {total:,}")
            else:
                self.status.setText(self.agent.phase + "…")
                feed = self.harness.feed
                if feed and self.harness.active and feed != self.seen_feed:
                    self.seen_feed = feed
                    self.info.setPlainText("\n".join(feed))
                    bar = self.info.verticalScrollBar()
                    bar.setValue(bar.maximum())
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
                self.info.appendPlainText(json.dumps(exc.stats, ensure_ascii=False))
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
        self.thumbnail.setPixmap(
            pic.scaled(
                self.thumbnail.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.thumbnail.show()

    def configure(self):
        dialog = ModelDialog(self, self.worker, self.settings)
        dialog.exec()
        self.settings = dialog.values

    def backend_changed(self):
        name = self.backend.currentData()
        if name != "offline" and self.mode.currentData() == "import":
            self.mode.setCurrentIndex(1)
        self.paid.setChecked(name == "economy")
        self.paid.setVisible(name != "codex" and self.mode.currentData() == "design")
        self.height_box.setVisible(name == "codex" or self.mode.currentData() != "design")
        self.update_buttons()

    def configure_codex(self):
        dialog = CodexDialog(self, self.worker, self.codex)
        dialog.exec()
        self.codex = dialog.values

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
        rows = [
            f"{t.backend} · {STAGES[t.phase]} · {t.status} · {t.request[:26]} · {t.id[:6]}"
            for t in tasks
        ]
        row, ok = QInputDialog.getItem(
            self, "任务记录", "打开检查点，施工始终需要重新授权", rows, 0, False
        )
        if not ok:
            return
        task = tasks[rows.index(row)]
        self.mode.setCurrentIndex(self.mode.findData(task.mode))
        self.backend.setCurrentIndex(self.backend.findData(task.backend))
        self.prompt.setCurrentText(task.request)
        self.height_box.setValue(task.height)
        self.info.setPlainText("\n".join(e["summary"] for e in task.events))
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
        self.start(asyncio.to_thread, heightmap, self.project.survey, callback=self.choose_site)

    def choose_site(self, image):
        dialog = SiteDialog(self, self.project, image)
        if dialog.exec():
            if dialog.preferences() or not self.project.choices:
                self.start(self.harness.select, self.project, None, dialog.preferences())
            else:
                plan = self.project.choices[dialog.choices.currentIndex()]
                self.start(self.harness.select, self.project, plan)

    def generate(self):
        mode = self.mode.currentData()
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
        elif self.backend.currentData() == "economy" or (
            mode == "design" and self.paid.isChecked()
        ):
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
        self.view.scene = self.view.frame = None
        self.view.update()
        self.info.clear()
        self.thumbnail.hide()
        self.start(
            self.harness.design,
            backend,
            Request(
                mode,
                text,
                self.height_box.value(),
                self.auto.isChecked(),
                self.online.isChecked(),
                self.solid.isChecked(),
                self.picture,
            ),
        )

    def codex_revision(self, project):
        text, ok = QInputDialog.getMultiLineText(
            self, "Codex · 修改方案", "说明要保留和修改的部分", ""
        )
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

    def continue_design(self):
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
        text, ok = QInputDialog.getMultiLineText(self, title, "设计要求", default)
        if not ok or not text.strip():
            return
        contents = ["设计要求"]
        if ref:
            contents.append("公开建筑资料或手工尺寸")
        if prior:
            contents.append("配方摘要、所查询的局部定义与投影")
        prompt = (
            f"将{'、'.join(contents)}发送至 {config['base_url']}\n"
            f"模型 {config['model']}，本次预算 {config['budget_usd']} USD。确认调用？"
        )
        if self.ask("确认模型费用", prompt):
            self.start(self.generate_revision, project, text, config)

    async def generate_revision(self, project, text, config):
        harness = getattr(self, "harness", None) or Harness(self.agent)
        return await harness.design(
            DeepSeekBackend(config, key_for),
            Request("design", text, project.blueprint.size[1], False, prior=project),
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
        self.photo_job = None
        self.thumbnail.hide()
        bp = p.blueprint
        self.view.show_scene(
            Scene(p.preview or bp, p.plan, p.previous, survey=p.survey, original=bp)
        )
        self.relief.setChecked(bool(p.meta.get("parts") or p.meta.get("route")))
        self.waiting_frame = True
        self.layer.setMaximum((p.preview or bp).size[1] - 1)
        self.reset()
        if p.survey and p.plan:
            self.terrain.setChecked(True)
            self.view.change(yaw=0.55 + p.plan.turns * math.pi / 2)
        self.build.setText("继续施工" if "intent" in p.activity and p.allowed else "授权施工")
        self.undo.setText("继续回滚" if p.reversible and "rollback_start" in p.activity else "回滚")
        self.subtitle.setText(f"{bp.name[:14]}  ·  {bp.version[:7]}")
        lines = [bp.method, " × ".join(map(str, bp.size)) + f" 格   ·   {len(bp.blocks):,} 格"]
        if p.meta.get("backend"):
            lines.insert(
                0,
                f"{p.meta['backend']} · "
                f"{p.meta.get('model') or p.meta.get('provider') or bp.method}",
            )
        if p.meta.get("unverified_candidates"):
            lines += [
                "Wikidata 候选 · 尺寸未经核实",
                json.dumps(p.meta["unverified_candidates"], ensure_ascii=False),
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
            if ref.photo and self.online.isChecked():
                self.photo_job = self.worker.submit(asyncio.to_thread, fetch_photo, ref)
            if ref.photo:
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
        if p.meta.get("requested_height", bp.size[1]) != bp.size[1]:
            lines += [f"原定 {p.meta['requested_height']} 格，场地适配为 {bp.size[1]} 格。"]
        if p.plan:
            plan = p.plan
            lines += [
                f"选址  {plan.origin}",
                f"已读 {plan.stats['known']:,} 列，未知 {plan.stats['unknown']:,} 列",
                changes(plan),
            ]
            if not plan.world.writable:
                lines += ["服务器未授予写入权限。"]
            if blocks := bp.materials.keys() - plan.world.materials - {"air"}:
                lines += ["仅限预览的材料 " + "、".join(sorted(blocks)[:6])]
        if p.meta.get("source"):
            lines += [
                p.meta["source"],
                p.meta.get("license", ""),
                p.meta.get("description", ""),
                *p.meta.get("estimates", []),
            ]
        lines += [p.meta["structure"]["summary"]]
        if p.previous:
            lines += [
                f"对比 {p.previous.version[:8]} 改变 {len(bp.diff(p.previous)):,} 格",
                "绿色新增，橙色修改，红色移除。",
            ]
        if p.meta.get("last_result"):
            lines += [str(p.meta["last_result"])]
        if p.meta.get("usage"):
            lines += [str(p.meta["usage"])]
        lines += ["\n材料清单", *(f"{b}    {n:,}" for b, n in bp.materials.items())]
        for topic, advice in p.meta.get("guides", {}).items():
            lines.extend(["\n" + topic, *advice])
        if ref:
            lines += [
                "\n依据与估计",
                *ref.facts,
                *ref.estimates,
                *ref.sources,
                ref.credit,
                ref.photo,
            ]
        self.info.setPlainText("\n".join(lines))
        self.status.setText(
            p.message
            or (
                "核对蓝图和施工范围后再授权。"
                if p.allowed
                else "仅预览 · 请勘测场地并检查材料与权限。"
            )
        )

    def locate(self):
        self.start(self.harness.select, self.project)

    def reset(self):
        self.preset.setCurrentIndex(0)
        self.layer.setValue(self.layer.maximum())
        self.night.setChecked(False)
        self.terrain.setChecked(False)
        self.view.reset()
        self.view.change(relief=self.relief.isChecked())

    def clip(self):
        single = self.preset.currentIndex() == 4
        y = self.layer.value()
        top = not single and y == self.layer.maximum()
        self.level.setText("全部" if top else f"Y {y}")
        self.view.change(layer=-1 if top else y, floor=single)

    def angle(self, index):
        yaw, pitch = {
            1: (0, 0),
            2: (math.pi / 2, 0),
            3: (0, math.pi / 2),
            4: (0, math.pi / 2),
            5: (0.22, 0.21),
            7: (math.pi, 0),
        }.get(index, (0.55, 0.32))
        self.view.camera = Camera(
            yaw=yaw
            + (
                self.project.plan.turns * math.pi / 2
                if self.project and self.project.plan and index != 6
                else 0
            ),
            pitch=pitch,
            cut=index == 5,
            relief=self.relief.isChecked(),
            changes=index == 6,
            night=self.night.isChecked(),
            terrain=self.terrain.isChecked(),
        )
        self.clip()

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
            if not rows:
                self.status.setText("暂无本地建筑档案。")
                return
            titles = [
                f"{i}. {n[:24]}   {v[:8]}   {(key or '')[:7]} {phase if key else '蓝图'}"
                for i, (n, v, _, key, phase) in enumerate(rows, 1)
            ]
            if page:
                titles.append("上一页")
            if len(rows) == 200:
                titles.append("下一页")
            title, ok = QInputDialog.getItem(
                self, "建筑档案", "选择蓝图或施工记录", titles, 0, False
            )
            self.status.setText("")
            if ok:
                if title in ("上一页", "下一页"):
                    self.history(page + (1 if title == "下一页" else -1))
                    return
                _, version, parent, key, _ = rows[titles.index(title)]
                self.picture = None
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
        if self.view.frame is None:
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
        report = {k: v for k, v in self.project.meta.items() if k != "spans"}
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
            self.info.appendPlainText(str(report))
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
        if not p or not p.plan or not self.view.frame or self.future:
            return
        if self.simulated or not (p.reversible if rollback else p.allowed):
            return
        plan = p.plan
        bp = p.blueprint
        action = "回滚" if rollback else "施工"
        title = " ".join(bp.name.split())[:64]
        summary = (
            f"确认{action}「{title}」？\n{bp.method} · 蓝图 {bp.version[:12]}\n"
            f"世界 {plan.world.world}\n{plan.world.dimension} · 范围 {plan.bounds}\n"
            f"建筑 {bp.size} · {len(bp.blocks):,} 格 · 总变更 {plan.count:,} 格"
            f" · 每批最多 256 格 · 计划 {plan.key[:12]}\n"
        )
        if p.meta.get("scale"):
            summary += f"每格约 {1 / p.meta['scale']:.2f} m\n"
        summary += (
            "只撤回本计划已放置且状态相同的方块。\n"
            if rollback
            else changes(plan) + "\n保护对象、未知格或状态冲突会中止。\n"
        )
        summary += (
            "将向存档写入身份标记，签名施工记录保存在本机。\n"
            "回滚无法恢复草地自然变化或其他玩家的编辑。建议先独立备份。"
        )
        if not self.ask("确认" + action, summary):
            return
        self.controls = Controls()
        self.progress.show()
        self.start(
            self.harness.execute,
            p,
            plan.approval(rollback),
            self.controls,
            rollback,
            callback=self.finished,
        )

    def finished(self, result):
        phase = result["phase"]
        self.build.setText("继续施工" if phase == "paused" else "授权施工")
        self.info.appendPlainText("\n" + json.dumps(result, ensure_ascii=False, indent=2))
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
        if self.photo_job:
            self.photo_job.cancel()
        return self.future if self.controls or self.saving else None
