"""Architect-only endpoint preferences. Never pass keys via profiles, URLs or logs."""

import asyncio
import json
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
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
from companion.providers import PROVIDER_PRESETS, validate_base_url

from .architect_text import message
from .choice import ChoiceBox
from .i18n import is_english, language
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
        raise OSError(
            language(
                "保存失败，请检查可用空间和文件权限",
                "Could not save. Check free space and file permissions.",
            )
        )
    return language("已保存 {}", "Saved {}").format(path.name)


def _store(values: dict, key: str) -> bool:
    root = user_paths().config
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / "architect-model.json"
    atomic_save(path, json.dumps(values, allow_nan=False).encode())
    return not key or store_api_key("architect-" + values["provider"], key, values["base_url"])


def effort_name(value: str) -> str:
    names = {
        "none": ("无", "None"),
        "minimal": ("最低", "Minimal"),
        "low": ("低", "Low"),
        "medium": ("中", "Medium"),
        "high": ("高", "High"),
        "xhigh": ("很高", "Extra high"),
        "max": ("最高", "Maximum"),
    }
    return language(*names[value]) if value in names else value


def _probe_result(text: str) -> str:
    # The shared model client returns a fixed summary with provider-supplied model IDs.
    # Only translate the fixed fragments, never the IDs.
    if not is_english():
        return text
    missing = "所选模型未列出，可用模型为 "
    if text.startswith(missing):
        models = text.removeprefix(missing)
        return "Selected model unavailable. Available models · " + (
            "none" if models == "无" else models
        )
    models, marker, details = text.rpartition("。当前模型支持")
    if not marker:
        return text
    for zh, en in (
        ("文字，未确认图片支持", "Text input. Image support unconfirmed"),
        ("文字和图片", "Text and image input"),
        ("。推理等级 ", ". Reasoning effort · "),
        ("未知", "unknown"),
        ("文档支持结构化输出和工具", "Structured outputs and tools supported per documentation"),
        ("未验证工具和结构化输出", "Tools and structured outputs unverified"),
    ):
        details = details.replace(zh, en)
    return models + "\n" + details.rstrip("。").replace("。", ". ") + "."


class ModelDialog(QDialog):
    def __init__(self, parent, worker: ControllerWorker, settings: dict):
        super().__init__(parent)
        self.setObjectName("content")
        self.setWindowTitle(language("建筑模型", "Design model"))
        self.setFixedWidth(540)
        self.worker = worker
        self.values = settings
        self.job = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        title = QLabel(language("经济模式 · 建筑模型", "Architect · API settings"))
        title.setObjectName("title")
        layout.addWidget(title)
        scope = QLabel(
            language(
                "仅用于建筑设计和修订，独立于生存伙伴的模型与密钥。",
                "Architect uses a separate model and API key from Companion.",
            )
        )
        scope.setWordWrap(True)
        scope.setObjectName("secondary")
        layout.addWidget(scope)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setVerticalSpacing(11)
        layout.addLayout(form)

        def choice(label: str, key: str, items: dict[str, str]) -> ChoiceBox:
            box = ChoiceBox()
            for code, caption in items.items():
                box.addItem(caption, code)
            box.setCurrentIndex(max(0, box.findData(settings[key])))
            form.addRow(label, box)
            return box

        self.provider = choice(
            language("模型供应商", "Model provider"),
            "provider",
            {
                "deepseek": "DeepSeek",
                "openai": "OpenAI",
                "openai_compatible": language("OpenAI 兼容接口", "OpenAI-compatible"),
            },
        )
        self.base = QLineEdit(settings["base_url"])
        self.model = ChoiceBox()
        self.model.setEditable(True)
        self._models()
        self.model.setCurrentText(settings["model"])
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(
            language("留空沿用此地址的系统凭据", "Leave blank to use this URL’s saved key")
        )
        self.base.textChanged.connect(self.key.clear)
        self.provider.currentIndexChanged.connect(self._provider_changed)
        form.addRow(language("服务地址", "API base URL"), self.base)
        form.addRow(language("模型 ID", "Model ID"), self.model)
        form.addRow(language("API 密钥", "API key"), self.key)

        def price(key: str, title: str) -> QDoubleSpinBox:
            spin = QDoubleSpinBox()
            spin.setDecimals(4)
            spin.setRange(0, 1000)
            spin.setSingleStep(0.01)
            spin.setValue(settings.get(key, 0.0))
            form.addRow(title, spin)
            return spin

        self.prices = {
            "budget_usd": price("budget_usd", language("单次预算 · USD", "Task budget · USD"))
        }
        self.advanced = QCheckBox(language("高级设置", "Advanced settings"))
        form.addRow(self.advanced)
        self.protocol = choice(
            language("协议", "Protocol"),
            "protocol",
            {"responses": "Responses", "chat": "Chat Completions"},
        )
        self.effort = choice(
            language("推理强度", "Reasoning effort"),
            "effort",
            {v: effort_name(v) for v in ("none", "low", "high", "max")},
        )
        for key, title in (
            ("input_usd_per_million", language("输入单价 · USD / 百万", "Input · USD / 1M tokens")),
            (
                "output_usd_per_million",
                language("输出单价 · USD / 百万", "Output · USD / 1M tokens"),
            ),
        ):
            self.prices[key] = price(key, title)
        for widget in (
            self.protocol,
            self.effort,
            self.prices["input_usd_per_million"],
            self.prices["output_usd_per_million"],
        ):
            form.setRowVisible(widget, False)
            self.advanced.toggled.connect(lambda on, w=widget: form.setRowVisible(w, on))
        self.advanced.toggled.connect(lambda _: QTimer.singleShot(0, self.adjustSize))
        for field in (
            self.base.textChanged,
            self.provider.currentTextChanged,
            self.model.currentTextChanged,
        ):
            field.connect(self.reset_rates)
        self.rates_note = QLabel(
            language(
                "内置模型单价留零使用估算值，自填单价不低于内置值。自定义服务需填写两项单价。",
                "Leave both rates at zero for built-in estimates. Lower rates are rounded up "
                "to the built-in rates. Custom services require both rates.",
            )
        )
        self.rates_note.setWordWrap(True)
        self.rates_note.setObjectName("caption")
        self.rates_note.hide()
        self.advanced.toggled.connect(self.rates_note.setVisible)
        layout.addWidget(self.rates_note)
        self.note = QLabel(
            language(
                "预算为 0 时禁止生成。检测模型只读取可用目录。",
                "A zero budget disables generation. Checking models only fetches the list.",
            )
        )
        self.note.setWordWrap(True)
        self.note.setObjectName("caption")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        self.test = QPushButton(language("检测模型", "Check models"))
        self.save = QPushButton(language("保存", "Save"))
        self.save.setObjectName("primary")
        self.test.clicked.connect(lambda: self.submit(False))
        self.save.clicked.connect(lambda: self.submit(True))
        buttons.addWidget(self.test)
        buttons.addStretch()
        close = QPushButton(language("关闭", "Close"))
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        buttons.addWidget(self.save)
        layout.addLayout(buttons)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.completed)

    def _models(self) -> None:
        self.model.clear()
        provider = self.provider.currentData()
        if provider == "deepseek":
            self.model.addItems(["deepseek-flash", "deepseek-v4-pro"])
        elif provider == "openai":
            self.model.addItem(PROVIDER_PRESETS["openai"].default_model)

    def _provider_changed(self) -> None:
        # Never carry a credential or an existing budget across providers.
        self.key.clear()
        provider = self.provider.currentData()
        self.base.setText(
            DEFAULTS["base_url"]
            if provider == "deepseek"
            else PROVIDER_PRESETS[provider].default_base_url
        )
        self._models()
        self.prices["budget_usd"].setValue(0.0)

    def reject(self):
        if self.job and self.saving:
            self.note.setText(language("正在保存，请稍候。", "Saving settings…"))
            return
        self.poll.stop()
        if self.job:
            self.job.cancel()
        self.key.clear()
        super().reject()

    def reset_rates(self):
        for name, spin in self.prices.items():
            if name != "budget_usd":
                spin.setValue(0.0)

    def submit(self, save: bool):
        try:
            base = str(
                validate_base_url(
                    self.base.text().strip(),
                    allow_empty_message=language("请填写服务地址", "Enter an API base URL."),
                )
            )
        except ValueError as exc:
            self.note.setText(message(str(exc)))
            return
        values = dict(
            provider=self.provider.currentData(),
            model=self.model.currentText().strip(),
            protocol=self.protocol.currentData(),
            base_url=base,
            effort=self.effort.currentData(),
        )
        values.update(
            {k: v.value() for k, v in self.prices.items() if v.value() or k == "budget_usd"}
        )
        self.pending = values
        self.saving = save
        self.save.setEnabled(False)
        self.test.setEnabled(False)
        for field in (
            self.base,
            self.provider,
            self.model,
            self.key,
            self.protocol,
            self.effort,
            *self.prices.values(),
        ):
            field.setEnabled(False)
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
        job, self.job = self.job, None
        self.save.setEnabled(True)
        self.test.setEnabled(True)
        for field in (
            self.base,
            self.provider,
            self.model,
            self.key,
            self.protocol,
            self.effort,
            *self.prices.values(),
        ):
            field.setEnabled(True)
        try:
            result = job.result()
            if self.saving:
                self.values = self.pending
                if not result:
                    self.note.setText(
                        language(
                            "系统凭据库不可用，密钥仅保存在当前进程。设置已保存。",
                            "Settings saved. Secure storage is unavailable, so the API key "
                            "is kept only for this session.",
                        )
                    )
                    self.key.clear()
                else:
                    self.accept()
            else:
                self.note.setText(_probe_result(result))
        except Exception:
            self.note.setText(
                language(
                    "无法保存或验证模型，请核对服务地址、模型、密钥及单价。",
                    "Could not save or verify the model. Check the URL, model ID, API key "
                    "and token rates.",
                )
            )
