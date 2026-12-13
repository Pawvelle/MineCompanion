"""Non-blocking official login and model catalogue, separate from API-key settings."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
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

from .architect_settings import atomic_save, effort_name
from .architect_text import error_summary, message
from .choice import ChoiceBox
from .i18n import language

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
        return text + language("独立环境未登录 ChatGPT", "Architect is signed out of ChatGPT")
    text += language("ChatGPT 已登录", "Signed in to ChatGPT")
    limits = status.get("limits") or {}
    for field in ("primary", "secondary"):
        window = limits.get(field)
        if window and "usedPercent" in window:
            minutes = window.get("windowDurationMins")
            duration = (
                language("本周期", "current window")
                if not minutes
                else language("{} 天内", "{}d window").format(minutes // 1440)
                if minutes % 1440 == 0
                else language("{} 小时内", "{}h window").format(minutes // 60)
                if minutes % 60 == 0
                else language("{} 分钟内", "{} min window").format(minutes)
            )
            text += language(" · {}已用 {}%", " · {} · {}% used").format(
                duration, window["usedPercent"]
            )
    if not limits:
        text += language(" · 用量未知", " · Usage unavailable")
    from companion.architect.codex_turn import allowed_usage

    if not allowed_usage(limits):
        text += language(
            "\n暂不能确认可仅使用订阅内额度，已暂停设计。",
            "\nDesign paused. Codex could not confirm subscription-only usage.",
        )
    return text


async def status_for(path: str, action: str, show, expected: str = "") -> dict:
    binary = find_codex(path)
    if not binary:
        raise CodexError(
            "missing",
            language(
                "未检测到官方 Codex，请选择可信的本机可执行文件",
                "Codex CLI was not found. Choose a trusted official executable.",
            ),
        )
    await asyncio.to_thread(verify_trust, binary, expected)
    with tempfile.TemporaryDirectory(prefix="architect-connection-") as tmp:
        async with CodexClient(binary, Path(tmp)) as client:
            if action == "login":
                show(await client.login())
                if not await client.wait_login():
                    reasons = {
                        "keyring": language(
                            "系统无法保存登录信息。请检查默认钥匙串并解锁，再重新登录。",
                            "Could not save sign-in details. Check and unlock the default "
                            "keychain, then sign in again.",
                        ),
                        "network": language(
                            "无法连接登录服务。请检查网络后重试。",
                            "Cannot reach the sign-in service. Check your connection and try "
                            "again.",
                        ),
                        "callback": language(
                            "登录回调未匹配。请关闭旧标签页后重新登录。",
                            "Sign-in callback mismatch. Close earlier sign-in tabs and try again.",
                        ),
                        "cancelled": language("登录已取消。", "Sign-in canceled."),
                        "denied": language(
                            "请检查账号与工作区授权。",
                            "Check your account and workspace permissions.",
                        ),
                        "timeout": language(
                            "登录已超时，请重试。", "Sign-in timed out. Try again."
                        ),
                    }
                    raise ValueError(
                        reasons.get(
                            client.login_error,
                            language(
                                "官方登录未完成，请重新检测连接。",
                                "Sign-in did not complete. Check the connection again.",
                            ),
                        )
                    )
            if action == "logout":
                await client.logout()
            return await client.status()


class CodexDialog(QDialog):
    def __init__(self, parent, worker, settings: dict):
        super().__init__(parent)
        self.setObjectName("content")
        self.setWindowTitle(language("专业模式 · Codex", "Architect · Codex"))
        self.setFixedWidth(540)
        self.worker, self.values = worker, settings
        self.trust = settings.get("fingerprint", "")
        self.job = None
        self.catalog = {}
        self.url = None
        layout = QVBoxLayout(self)
        self.detected = None
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        title = QLabel(language("专业模式 · Codex", "Architect · Codex"))
        title.setObjectName("title")
        layout.addWidget(title)
        self.note = QLabel()
        self.note.setObjectName("secondary")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row = QHBoxLayout()
        self.path = QLineEdit(settings["path"])
        self.path.setPlaceholderText(
            language("自动查找官方 Codex 0.177.x", "Auto-detect Codex CLI 0.177.x")
        )
        self.path.setToolTip(
            settings["path"]
            or find_codex()
            or language("选择可信的本机程序", "Choose a trusted local executable")
        )
        self.path.setReadOnly(True)
        self.pick = QPushButton(language("选择程序", "Choose CLI…"))
        self.pick.clicked.connect(self.choose)
        self.pick.setAutoDefault(False)
        row.addWidget(self.path)
        row.addWidget(self.pick)
        line = QHBoxLayout()
        layout.addLayout(line)
        self.actions = []
        for name, action in (
            (language("检测连接", "Check connection"), "status"),
            (language("登录 ChatGPT", "Sign in to ChatGPT"), "login"),
            (language("退出独立账号", "Sign out"), "logout"),
        ):
            button = QPushButton(name)
            button.clicked.connect(lambda _, a=action: self.connect_to(a))
            self.actions.append(button)
            if action != "status":
                button.hide()
            line.addWidget(button)
        self.actions[0].setToolTip(
            language(
                "只检查连接和可用模型，不发起设计。",
                "Check the connection and available models without starting a design.",
            )
        )
        self.actions[0].setObjectName("quiet")
        self.actions[2].setObjectName("quiet")
        form = QFormLayout()
        layout.addLayout(form)
        self.model = ChoiceBox()
        self.model.currentTextChanged.connect(self.efforts)
        self.effort = ChoiceBox()
        self.seconds = QSpinBox()
        self.seconds.setRange(60, 3600)
        self.seconds.setValue(settings["timeout"])
        self.cap = QSpinBox()
        self.cap.setRange(1, 40)
        self.cap.setValue(settings["max_tools"])
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setVerticalSpacing(11)
        form.addRow(language("建筑模型", "Design model"), self.model)
        self.advanced = QCheckBox(language("高级设置", "Advanced settings"))
        form.addRow(self.advanced)
        self.diagnostic = QLabel()
        self.diagnostic.setObjectName("caption")
        self.diagnostic.setTextFormat(Qt.TextFormat.PlainText)
        self.diagnostic.setWordWrap(True)
        form.addRow(self.diagnostic)
        self.diagnostic.hide()
        self.advanced.toggled.connect(
            lambda on: self.diagnostic.setVisible(on and bool(self.diagnostic.text()))
        )
        form.addRow(language("本机程序", "Codex CLI"), row)
        form.setRowVisible(row, False)
        self.advanced.toggled.connect(lambda enabled: form.setRowVisible(row, enabled))
        self.seconds.setSuffix(language(" 秒", " s"))
        self.cap.setSuffix(language(" 次", " calls"))
        self.cap.setSpecialValueText(language("1 次", "1 call"))
        self.cap.setToolTip(
            language(
                "仅预览至少 3 次，含选址至少 4 次。复杂设计需要更多调用。",
                "Preview requires at least 3 calls, or 4 with site selection. Complex "
                "designs need more.",
            )
        )
        for name, widget in (
            (language("推理强度", "Reasoning effort"), self.effort),
            (language("单轮超时", "Turn timeout"), self.seconds),
            (language("工具调用上限", "Tool call limit"), self.cap),
        ):
            form.addRow(name, widget)
            form.setRowVisible(widget, False)
            self.advanced.toggled.connect(lambda on, w=widget: form.setRowVisible(w, on))
        self.advanced.toggled.connect(lambda _: QTimer.singleShot(0, self.adjustSize))
        hint = QLabel(
            language(
                "此账号仅用于建筑工作台。设计与修订逐次确认用量，施工另行审批。",
                "This account is for Architect only. Confirm subscription use for each "
                "design or revision. Building requires separate approval.",
            )
        )
        hint.setObjectName("caption")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        actions = QHBoxLayout()
        self.save = QPushButton(language("保存设置", "Save settings"))
        self.save.setObjectName("primary")
        self.save.clicked.connect(self.store)
        cancel = QPushButton(language("关闭", "Close"))
        cancel.clicked.connect(self.reject)
        actions.addStretch()
        actions.addWidget(cancel)
        actions.addWidget(self.save)
        layout.addLayout(actions)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.check)
        self.connect_to("status")

    def choose(self):
        file, _ = QFileDialog.getOpenFileName(
            self, language("选择可信的官方 Codex", "Choose a trusted official Codex executable")
        )
        if not file:
            return
        binary = find_codex(file)
        if not binary:
            self.note.setText(
                language(
                    "请选择本机原生可执行文件", "Choose a native executable for this computer."
                )
            )
            return
        self.path.setText(binary)
        self.path.setToolTip(binary)
        if sys.platform == "darwin":
            self.connect_to("status")
        else:
            self.trust = ""
            self.note.setText(
                language("正在计算所选程序的 SHA-256…", "Calculating the executable’s SHA-256…")
            )
            for widget in [self.pick, self.save, *self.actions]:
                widget.setEnabled(False)
            self.job = self.worker.submit(asyncio.to_thread, fingerprint, binary)
            self.poll.start(80)

    def _confirm(self, title: str, details: str, action: str) -> bool:
        dialog = QMessageBox(self)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(details)
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.button(QMessageBox.StandardButton.Yes).setText(action)
        dialog.button(QMessageBox.StandardButton.No).setText(language("取消", "Cancel"))
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        return dialog.exec() == QMessageBox.StandardButton.Yes

    def connect_to(self, action):
        if self.job:
            return
        if action == "logout" and not self._confirm(
            language("退出建筑账号", "Sign out of Architect"),
            language(
                "退出工作台的 ChatGPT 账号？本地建筑档案会保留。",
                "Sign out of ChatGPT in Architect? Your local Library will be kept.",
            ),
            language("退出独立账号", "Sign out"),
        ):
            return
        self.detected = None
        self.catalog.clear()
        self.diagnostic.clear()
        self.diagnostic.hide()
        self.model.clear()
        for w in [self.pick, self.save, *self.actions]:
            w.setEnabled(False)
        self.note.setText(language("正在连接本机 Codex…", "Connecting to Codex CLI…"))
        self.job = self.worker.submit(
            status_for, self.path.text(), action, lambda url: setattr(self, "url", url), self.trust
        )
        self.poll.start(80)

    def efforts(self, model):
        record = self.catalog.get(model, {})
        self.effort.clear()
        for item in record.get("efforts", []):
            self.effort.addItem(effort_name(item), item)
        self.effort.setCurrentIndex(max(0, self.effort.findData(record.get("default", ""))))

    def check(self):
        if self.url:
            url, self.url = self.url, None
            self.note.setText(
                language(
                    "请在官方页面完成登录。关闭此窗口可取消。",
                    "Finish signing in on the official page. Close this window to cancel.",
                )
            )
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
                if self._confirm(
                    language("核对官方程序", "Verify Codex CLI"),
                    language(
                        "请与官方发布的 SHA-256 核对。该程序将处理官方账号登录。\n",
                        "Check the SHA-256 against the official release. This program "
                        "will handle sign-in.\n",
                    )
                    + self.path.text()
                    + "\n"
                    + status,
                    language("确认并信任", "Trust this CLI"),
                ):
                    self.trust = status
                    self.connect_to("status")
                return
            self.detected = status
            self.note.setText(describe(status))
            self.actions[1].setVisible(not status["logged_in"])
            self.actions[2].setVisible(status["logged_in"])
            self.catalog = {item["id"]: item for item in status["models"]}
            self.model.addItems(list(self.catalog))
            self.model.setCurrentText(self.values["model"])
            if self.model.currentText() == self.values["model"]:
                if (index := self.effort.findData(self.values["effort"])) >= 0:
                    self.effort.setCurrentIndex(index)
            self.save.setEnabled(bool(self.catalog and status["logged_in"]))
            if not self.catalog and status["logged_in"]:
                self.note.setText(
                    self.note.text()
                    + language(
                        "\n未找到可用模型，请重新检测连接。",
                        "\nNo models available. Check the connection again.",
                    )
                )
            elif self.values["model"] and self.values["model"] not in self.catalog:
                self.note.setText(
                    self.note.text()
                    + language(
                        "\n上次的模型不可用，请重新选择。",
                        "\nThe previous model is unavailable. Choose another model.",
                    )
                )
        except (CodexError, ValueError) as exc:
            self.actions[1].show()
            self.actions[2].hide()
            summary = error_summary(exc)
            self.note.setText(message(summary))
            if summary != str(exc):
                self.diagnostic.setText(message(str(exc)))
                self.diagnostic.setVisible(self.advanced.isChecked())
            if isinstance(exc, CodexError) and exc.code in {"version", "missing", "signature"}:
                self.advanced.setChecked(True)
        except Exception:
            self.note.setText(
                language(
                    "连接中断，请核对程序版本、钥匙串和网络。",
                    "Connection lost. Check the CLI version, keychain and network.",
                )
            )

    def store(self):
        if self.job or not self.detected or not self.detected["logged_in"]:
            return
        root = user_paths().config
        values = dict(
            path=self.path.text(),
            fingerprint=self.trust,
            model=self.model.currentText(),
            effort=self.effort.currentData() or "",
            timeout=self.seconds.value(),
            max_tools=self.cap.value(),
        )
        try:
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            atomic_save(root / "architect-codex.json", json.dumps(values).encode())
        except OSError:
            self.note.setText(language("无法保存本机设置", "Could not save local settings."))
            return
        self.values = values
        self.accept()

    def reject(self):
        self.poll.stop()
        if self.job:
            self.job.cancel()
        self.url = None
        super().reject()
