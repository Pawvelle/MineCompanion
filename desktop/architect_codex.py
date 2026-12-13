"""Non-blocking official login and model catalogue, separate from API-key settings."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from companion.architect.codex import CodexClient, CodexError, find_codex
from companion.architect.codex_rpc import fingerprint, verify_trust
from companion.paths import user_paths

from .architect_settings import atomic_save

DEFAULT = dict(fingerprint="", path="", model="", effort="medium", timeout=600, max_tools=32)


def preferences() -> dict:
    try:
        raw = json.loads((user_paths().config / "architect-codex.json").read_bytes())
        return {
            key: raw[key] if type(raw.get(key)) is type(value) else value
            for key, value in DEFAULT.items()
        }
    except (OSError, ValueError, AttributeError, RecursionError):
        return DEFAULT.copy()


def describe(status: dict) -> str:
    text = "Codex " + status["version"] + " · "
    if not status["logged_in"]:
        return text + "独立环境未登录 ChatGPT"
    text += "ChatGPT 已登录"
    limits = status.get("limits") or {}
    for field in ("primary", "secondary"):
        window = limits.get(field)
        if window and "usedPercent" in window:
            text += (
                f" · {window.get('windowDurationMins', '?')} 分钟内已用 {window['usedPercent']}%"
            )
    if not limits:
        text += " · 用量未知"
    from companion.architect.codex_turn import allowed_usage

    if not allowed_usage(limits):
        text += "\n暂不能确认可仅使用订阅内额度，已暂停设计。"
    return text


async def status_for(path: str, action: str, show, expected: str = "") -> dict:
    binary = find_codex(path)
    if not binary:
        raise ValueError("未检测到官方 Codex，请选择可信的本机可执行文件")
    await asyncio.to_thread(verify_trust, binary, expected)
    with tempfile.TemporaryDirectory(prefix="architect-connection-") as tmp:
        async with CodexClient(binary, Path(tmp)) as client:
            if action == "login":
                show(await client.login())
                if not await client.wait_login():
                    raise ValueError("官方登录未完成 · " + client.login_error)
            if action == "logout":
                await client.logout()
            return await client.status()


class CodexDialog(QDialog):
    def __init__(self, parent, worker, settings: dict):
        super().__init__(parent)
        self.setObjectName("content")
        self.setWindowTitle("专业模式 · Codex")
        self.setMinimumWidth(495)
        self.worker, self.values = worker, settings
        self.trust = settings.get("fingerprint", "")
        self.job = None
        self.catalog = {}
        self.url = None
        layout = QVBoxLayout(self)
        self.note = QLabel("仅使用官方 ChatGPT 登录。独立配置，不继承宿主的 MCP 和脚本。")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row = QHBoxLayout()
        self.path = QLineEdit(settings["path"])
        self.path.setPlaceholderText(find_codex() or "选择官方 Codex 程序")
        self.path.setReadOnly(True)
        self.pick = QPushButton("选择程序")
        self.pick.clicked.connect(self.choose)
        row.addWidget(self.path)
        row.addWidget(self.pick)
        layout.addLayout(row)
        line = QHBoxLayout()
        layout.addLayout(line)
        self.actions = []
        for name, action in (
            ("检测连接", "status"),
            ("登录 ChatGPT", "login"),
            ("退出独立账号", "logout"),
        ):
            button = QPushButton(name)
            button.clicked.connect(lambda _, a=action: self.connect_to(a))
            self.actions.append(button)
            line.addWidget(button)
        form = QFormLayout()
        layout.addLayout(form)
        self.model = QComboBox()
        self.model.currentTextChanged.connect(self.efforts)
        self.effort = QComboBox()
        self.seconds = QSpinBox()
        self.seconds.setRange(60, 3600)
        self.seconds.setValue(settings["timeout"])
        self.cap = QSpinBox()
        self.cap.setRange(1, 40)
        self.cap.setValue(settings["max_tools"])
        for label, widget in (
            ("模型", self.model),
            ("推理强度", self.effort),
            ("单轮秒数", self.seconds),
            ("建筑工具调用上限", self.cap),
        ):
            form.addRow(label, widget)
        hint = QLabel(
            "每次生成或反馈只启动一轮。以服务端报告的用量为准。"
            "支持受控 Python 绘图语言，禁止任意脚本。取消将中断当前操作。"
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.save = QPushButton("保存")
        self.save.setObjectName("primary")
        self.save.clicked.connect(self.store)
        layout.addWidget(self.save)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.check)
        self.connect_to("status")

    def choose(self):
        file, _ = QFileDialog.getOpenFileName(self, "选择可信的官方 Codex")
        if not file:
            return
        binary = find_codex(file)
        if not binary:
            self.note.setText("请选择本机原生可执行文件")
            return
        self.path.setText(binary)
        if sys.platform == "darwin":
            self.connect_to("status")
        else:
            self.trust = ""
            self.note.setText("正在计算所选程序的 SHA-256…")
            for widget in [self.pick, self.save, *self.actions]:
                widget.setEnabled(False)
            self.job = self.worker.submit(asyncio.to_thread, fingerprint, binary)
            self.poll.start(80)

    def connect_to(self, action):
        if self.job:
            return
        for w in [self.pick, self.save, *self.actions]:
            w.setEnabled(False)
        self.note.setText("正在连接本机 Codex…")
        self.job = self.worker.submit(
            status_for, self.path.text(), action, lambda url: setattr(self, "url", url), self.trust
        )
        self.poll.start(80)

    def efforts(self, model):
        record = self.catalog.get(model, {})
        self.effort.clear()
        self.effort.addItems(record.get("efforts", []))
        self.effort.setCurrentText(record.get("default", ""))

    def check(self):
        if self.url:
            url, self.url = self.url, None
            self.note.setText("请在官方页面完成登录。关闭此窗口可取消。")
            if not QDesktopServices.openUrl(QUrl(url)):
                self.job.cancel()
        if not self.job.done():
            return
        self.poll.stop()
        job, self.job = self.job, None
        for w in [self.pick, *self.actions]:
            w.setEnabled(True)
        self.model.clear()
        try:
            status = job.result()
            if isinstance(status, str):
                if (
                    QMessageBox.question(
                        self,
                        "核对官方程序",
                        "请与官方发布的 SHA-256 核对。该程序将处理官方账号登录。\n"
                        + self.path.text()
                        + "\n"
                        + status,
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    == QMessageBox.StandardButton.Yes
                ):
                    self.trust = status
                    self.connect_to("status")
                return
            self.note.setText(describe(status))
            self.catalog = {item["id"]: item for item in status["models"]}
            self.model.addItems(list(self.catalog))
            self.model.setCurrentText(self.values["model"])
            if self.model.currentText() == self.values["model"]:
                self.effort.setCurrentText(self.values["effort"])
            self.save.setEnabled(bool(self.catalog))
        except (CodexError, ValueError) as exc:
            self.note.setText(str(exc))
        except Exception:
            self.note.setText("连接中断，请核对程序版本、钥匙串和网络。")

    def store(self):
        root = user_paths().config
        values = dict(
            path=self.path.text(),
            fingerprint=self.trust,
            model=self.model.currentText(),
            effort=self.effort.currentText(),
            timeout=self.seconds.value(),
            max_tools=self.cap.value(),
        )
        try:
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            atomic_save(root / "architect-codex.json", json.dumps(values).encode())
        except OSError:
            self.note.setText("无法保存本机设置")
            return
        self.values = values
        self.accept()

    def reject(self):
        self.poll.stop()
        if self.job:
            self.job.cancel()
        self.url = None
        super().reject()
