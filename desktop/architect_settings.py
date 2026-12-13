"""Architect-only endpoint preferences. Never pass keys via profiles, URLs or logs."""

import asyncio
import json
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from companion.paths import user_paths
from companion.providers import validate_base_url

from .secrets import load_api_key, store_api_key
from .worker import ControllerWorker

DEFAULTS = dict(
    provider="deepseek",
    base_url="https://api.deepseek.com",
    model="deepseek-flash",
    effort="none",
    protocol="responses",
    budget_usd=0.0,
)


def preferences() -> dict:
    try:
        settings = json.loads((user_paths().config / "architect-model.json").read_text("utf-8"))
        if not isinstance(settings, dict):
            return DEFAULTS.copy()
        return {
            **DEFAULTS,
            **{
                k: v
                for k, v in settings.items()
                if k in (*DEFAULTS, "input_usd_per_million", "output_usd_per_million")
                and type(v) is type(DEFAULTS.get(k, 0.0))
            },
        }
    except (OSError, ValueError, RecursionError):
        return DEFAULTS.copy()


def key_for(values: dict) -> str:
    return load_api_key("architect-" + values["provider"], values["base_url"])


def atomic_save(path: Path, data: bytes) -> str:
    out = QSaveFile(str(path))
    if (
        not out.open(QIODevice.OpenModeFlag.WriteOnly)
        or out.write(data) != len(data)
        or not out.commit()
    ):
        raise OSError("保存失败，请检查可用空间和文件权限")
    return f"已保存 {path.name}"


def _store(values: dict, key: str) -> bool:
    root = user_paths().config
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / "architect-model.json"
    atomic_save(path, json.dumps(values, allow_nan=False).encode())
    return not key or store_api_key("architect-" + values["provider"], key, values["base_url"])


class ModelDialog(QDialog):
    def __init__(self, parent, worker: ControllerWorker, settings: dict):
        super().__init__(parent)
        self.setObjectName("content")
        self.setWindowTitle("建筑模型")
        self.setMinimumWidth(450)
        self.worker = worker
        self.values = settings
        self.job = None
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)

        def choice(label, key, items):
            box = QComboBox()
            box.addItems(items)
            box.setCurrentText(settings[key])
            form.addRow(label, box)
            return box

        self.provider = choice("供应商", "provider", ["deepseek", "openai", "openai_compatible"])
        self.protocol = choice("协议", "protocol", ["responses", "chat"])
        self.base = QLineEdit(settings["base_url"])
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItems(["deepseek-flash", "deepseek-v4-pro"])
        self.model.setCurrentText(settings["model"])
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("留空沿用此地址的系统凭据")
        self.base.textChanged.connect(self.key.clear)
        self.provider.currentTextChanged.connect(self.key.clear)
        form.addRow("服务地址", self.base)
        form.addRow("模型 ID", self.model)
        form.addRow("API Key", self.key)
        self.effort = choice("推理强度", "effort", ["none", "low", "high", "max"])
        self.prices = {}
        for key, title in (
            ("budget_usd", "单次任务预算 · USD"),
            ("input_usd_per_million", "输入单价 · USD / 百万"),
            ("output_usd_per_million", "输出单价 · USD / 百万"),
        ):
            spin = QDoubleSpinBox()
            spin.setDecimals(4)
            spin.setRange(0, 1000)
            spin.setSingleStep(0.01)
            spin.setValue(settings.get(key, 0.0))
            form.addRow(title, spin)
            self.prices[key] = spin
        for field in (
            self.base.textChanged,
            self.provider.currentTextChanged,
            self.model.currentTextChanged,
        ):
            field.connect(self.reset_rates)
        self.note = QLabel(
            "预算为 0 时禁止生成。官方模型单价留零使用内置估算，自填单价不低于内置值。"
            "自定义服务需填写单价。"
            "模型仅用于主动选择的自由设计。"
        )
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        self.test = QPushButton("检测模型")
        self.save = QPushButton("保存")
        self.save.setObjectName("primary")
        self.test.clicked.connect(lambda: self.submit(False))
        self.save.clicked.connect(lambda: self.submit(True))
        buttons.addWidget(self.test)
        buttons.addStretch()
        buttons.addWidget(self.save)
        layout.addLayout(buttons)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.completed)

    def reset_rates(self):
        for name, spin in self.prices.items():
            if name != "budget_usd":
                spin.setValue(0.0)

    def submit(self, save: bool):
        try:
            base = str(
                validate_base_url(self.base.text().strip(), allow_empty_message="请填写服务地址")
            )
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        values = dict(
            provider=self.provider.currentText(),
            model=self.model.currentText().strip(),
            protocol=self.protocol.currentText(),
            base_url=base,
            effort=self.effort.currentText(),
        )
        values.update(
            {k: v.value() for k, v in self.prices.items() if v.value() or k == "budget_usd"}
        )
        self.pending = values
        self.saving = save
        self.save.setEnabled(False)
        self.test.setEnabled(False)
        self.job = self.worker.submit(self.request, values, self.key.text().strip(), save)
        self.poll.start(80)

    @staticmethod
    async def request(values, key, save):
        from companion.architect.model import ModelConfig, probe

        config = ModelConfig(**values)
        config.validate()
        if save:
            return await asyncio.to_thread(_store, values, key)
        return await probe(config, key or await asyncio.to_thread(key_for, values))

    def completed(self):
        if not self.job.done():
            return
        self.poll.stop()
        self.save.setEnabled(True)
        self.test.setEnabled(True)
        try:
            result = self.job.result()
            if self.saving:
                self.values = self.pending
                if not result:
                    self.note.setText("系统凭据库不可用，密钥仅保存在当前进程。设置已保存。")
                    self.key.clear()
                else:
                    self.accept()
            else:
                self.note.setText(result)
        except Exception:
            self.note.setText("无法保存或验证模型，请核对服务地址、模型、密钥及单价。")
