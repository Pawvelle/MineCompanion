"""Local model controls. Disk and network tasks share the controller's background loop."""

import asyncio
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from companion.model_store import ModelStore, State
from companion.paths import user_paths

from .i18n import caption, language
from .worker import ControllerWorker

STATUS = {
    State.MISSING: ("未下载", "Not downloaded"),
    State.QUEUED: ("等待下载", "Queued"),
    State.DOWNLOADING: ("下载中", "Downloading"),
    State.PAUSED: ("已暂停", "Paused"),
    State.VERIFYING: ("校验中", "Verifying"),
    State.INSTALLED: ("已安装", "Installed"),
    State.FAILED: ("操作失败", "Failed"),
    State.CORRUPT: ("文件损坏", "Corrupt file"),
    State.INCOMPATIBLE: ("不兼容", "Incompatible"),
    State.DELETING: ("正在删除", "Deleting"),
}

ERRORS = {
    "busy": ("另一进程正在操作模型", "Model in use by another process"),
    "disk": ("磁盘空间不足", "Insufficient free space"),
    "network": ("网络中断，请检查代理或重试", "Check your connection or proxy and retry"),
    "response": ("下载源响应异常，请重试", "Unexpected download response. Try again."),
    "checksum": ("完整性校验失败", "File integrity check failed"),
    "incompatible": ("请选择兼容的 GGUF 文件", "Choose a compatible GGUF file"),
    "unmanaged": ("请保留原文件并选择其他目录", "Keep the original and choose another folder"),
    "unsafe": ("请选择安全的本地目录", "Choose a safe local folder"),
    "io": ("请检查文件和目录权限", "Check file and folder permissions"),
}


class ModelPanel(QWidget):
    selected = Signal(str)
    directory_changed = Signal(str)

    def __init__(self, worker: ControllerWorker, directory: str):
        super().__init__()
        self.worker = worker
        folder = (
            Path(directory) if directory and Path(directory).is_absolute() else user_paths().models
        )
        self.store = ModelStore(folder)
        self.job = None
        self._check = None
        self._next_check = 0.0
        self.operation = ""
        self.note = ""
        self.active = False
        self.previous = None
        self.closing = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        spec = self.store.spec
        title = QLabel(f"Qwen3.5-4B   ·   GGUF   ·   Q4_K_M   ·   {spec.size / 1e9:.2f} GB")
        title.setObjectName("group")
        layout.addWidget(title)
        summary = QLabel(
            language(
                "推荐本地对话与任务规划。建议 16 GB 内存，下载后可离线使用。",
                "Chat and planning, offline after download. 16 GB RAM recommended.",
            )
        )
        summary.setWordWrap(True)
        summary.setObjectName("secondary")
        layout.addWidget(summary)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        layout.addWidget(self.progress)
        self.status = QLabel()
        self.status.setObjectName("field")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.primary = QPushButton()
        self.primary.setObjectName("primary")
        self.primary.clicked.connect(self.perform)
        actions.addWidget(self.primary)
        self.secondary = QPushButton()
        self.secondary.clicked.connect(self.secondary_action)
        actions.addWidget(self.secondary)
        self.remove = QPushButton(language("删除", "Delete"))
        self.remove.clicked.connect(self.delete)
        actions.addWidget(self.remove)
        actions.addStretch()
        self.open_folder = QPushButton(language("打开目录", "Show folder"))
        self.open_folder.clicked.connect(self.show_folder)
        actions.addWidget(self.open_folder)
        self.change_folder = QPushButton(language("更改目录", "Move…"))
        self.change_folder.clicked.connect(self.move)
        actions.addWidget(self.change_folder)
        self.location = QLabel()
        self.location.setProperty("i18nData", True)
        self.location.setObjectName("caption")
        self.location.setTextFormat(Qt.TextFormat.PlainText)
        self.location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.location.setWordWrap(True)
        layout.addWidget(self.location)
        self.link = link = QLabel(
            f'<a href="https://huggingface.co/{spec.repo}/tree/{spec.revision}">'
            f"Hugging Face · {spec.repo}</a>  ·  "
            '<a href="https://www.apache.org/licenses/LICENSE-2.0">Apache-2.0</a>'
        )
        link.setObjectName("caption")
        link.setOpenExternalLinks(True)
        layout.addWidget(link)
        self.start("scan")

    def theme(self, color: str) -> None:
        self.link.setText(
            f"<style>a {{color:{color}}}</style>" + self.link.text().split("</style>")[-1]
        )

    def start(self, operation: str, *args) -> None:
        if self.job or self.closing:
            return
        self.operation = operation
        self.note = ""
        self.job = self.worker.submit(asyncio.to_thread, getattr(self.store, operation), *args)
        self.refresh(self.active)

    def perform(self) -> None:
        if self.job:
            self.store.pause()
        elif self.store.snapshot.state == State.INSTALLED:
            self.start("select")
        else:
            self.start("download")

    def secondary_action(self) -> None:
        if self.job:
            self.store.cancel()
        elif self.store.snapshot.state == State.PAUSED or self.store.snapshot.can_discard:
            self.start("discard")
        else:
            self.start("verify")

    def delete(self) -> None:
        if self.active or self.job or not self.store.snapshot.managed:
            return
        question = language("删除已下载的模型？", "Delete the downloaded model?")
        if (
            QMessageBox.question(
                self,
                "MineCompanion",
                f"{question}\n{self.store.target}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.start("remove")

    def show_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.directory)))

    def move(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, language("更改模型目录", "Choose a model folder"), str(self.store.directory)
        )
        if folder and Path(folder) != self.store.directory:
            self.start("migrate", Path(folder))

    def ready(self) -> bool:
        return self.store.is_verified()

    def shutdown(self) -> None:
        self.closing = True
        if self.job:
            self.store.pause()

    def _complete(self) -> None:
        finished, self.job = self.job, None
        try:
            result = finished.result()
            if self.operation == "import_model":
                self.selected.emit(str(result))
                self.note = language(
                    "已引用原文件，不会复制或删除。", "Linked in place. Original kept."
                )
            elif self.operation == "migrate" and not result.error:
                self.directory_changed.emit(str(self.store.directory))
                if result.state == State.INSTALLED:
                    self.selected.emit(str(self.store.target))
                    self.note = language("已保留原文件。", "Original file retained.")
            elif self.operation in {"download", "select"} and result.state == State.INSTALLED:
                self.selected.emit(str(self.store.target))
        except (OSError, ValueError, RuntimeError) as exc:
            self.note = language(*ERRORS.get(str(exc), ERRORS["io"]))
        self.operation = ""

    def _check_file(self) -> None:
        """Observe external edits without polling slow removable drives on the Qt thread."""
        if self.closing or self.job:
            return
        if self._check is not None:
            previous, future = self._check
            if not future.done():
                return
            self._check = None
            if previous is self.store.snapshot and not future.result():
                self.start("scan")
                return
        if self.store.snapshot.state == State.INSTALLED and monotonic() >= self._next_check:
            self._next_check = monotonic() + 1
            self._check = (
                self.store.snapshot,
                self.worker.submit(asyncio.to_thread, self.store.is_verified),
            )

    def retranslate(self) -> None:
        self.note = caption(self.note)
        self.previous = None
        self._render()

    def refresh(self, active: bool) -> None:
        self.active = active
        if self.job and self.job.done():
            self._complete()
        self._check_file()
        self._render()

    def _render(self) -> None:
        active = self.active
        snap = self.store.snapshot
        key = (snap, self.operation, active, self.note, self.store.directory)
        if key == self.previous:
            return
        self.previous = key
        busy = self.job is not None
        downloading = self.operation == "download"
        installed = snap.state == State.INSTALLED
        paused = snap.state == State.PAUSED or snap.can_discard
        self.location.setText(str(self.store.directory))
        self.open_folder.setEnabled(installed or paused or busy or snap.completed > 0)
        self.change_folder.setEnabled(not (busy or active))
        self.remove.setVisible(snap.managed and not busy)
        self.remove.setEnabled(not active)
        self.secondary.setVisible(downloading or paused or (not busy and installed))
        self.secondary.setText(
            language("取消", "Cancel") if downloading or paused else language("重新校验", "Verify")
        )
        self.secondary.setEnabled(not busy or downloading)
        self.primary.setEnabled(not busy or downloading)
        if downloading:
            action = language("暂停", "Pause")
        elif installed:
            action = language("使用此模型", "Use model")
        elif paused:
            action = language("继续下载", "Resume")
        else:
            action = language("下载默认模型", "Download model")
        self.primary.setText(action)
        state = language(*STATUS[snap.state])
        progress = paused or snap.state in (State.DOWNLOADING, State.VERIFYING)
        self.progress.setVisible(progress)
        if progress:
            percent = snap.completed * 100 / max(1, snap.total)
            self.progress.setValue(int(percent * 10))
            received = (
                f"{snap.completed / 1e6:.1f} MB"
                if snap.completed < 100_000_000
                else f"{snap.completed / 1e9:.2f} GB"
            )
            state += f"   {percent:.1f}%   ·   {received} / {snap.total / 1e9:.2f} GB"
            if snap.speed > 0 and snap.state == State.DOWNLOADING:
                state += f"   ·   {snap.speed / 1e6:.1f} MB/s"
                if snap.eta is not None:
                    mins, secs = divmod(int(snap.eta), 60)
                    state += f"   ·   {mins}:{secs:02d} " + language("剩余", "left")
        if snap.error:
            state += "   ·   " + language(*ERRORS.get(snap.error, ERRORS["io"]))
        self.status.setText("   ·   ".join(filter(None, (state, self.note))))
