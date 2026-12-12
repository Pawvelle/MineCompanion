"""MineCompanion Launcher — lightweight PySide6 configurator, lifecycle manager, and diagnostics."""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import signal
import sys
import time
from contextlib import AsyncExitStack
from dataclasses import replace
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from PySide6.QtCore import QLockFile, QSize, Qt, QTimer
from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from companion.client_api import serve_client
from companion.client_discovery import active_client_pointer
from companion.config import ROOT, Settings, load_settings
from companion.controller import ApplicationController
from companion.events import EventJournal
from companion.mock_controller import MockController
from companion.persona import STYLE_INSTRUCTIONS
from companion.providers import PROVIDER_PRESETS, ConnectionCheckResult, check_model_connection

from .appearance import STYLE, icon
from .discovery import World, check_bridge, detect_local, discover_world, valid_file
from .prism import TARGET, inventory, review
from .profiles import LauncherProfile, build_settings, home_config_dir, load_profile, save_profile
from .secrets import load_api_key, store_api_key
from .worker import ControllerWorker


def label(text: str, style: str = "") -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    return widget


def divider() -> QWidget:
    line = QWidget()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


class Window(QMainWindow):
    """Lightweight external launcher for configuring, probing, and running MineCompanion."""

    def __init__(self, controller: ApplicationController, config: Settings | None = None):
        super().__init__()
        self.parent_pid = int(os.getenv("MINECOMPANION_WRAPPER", "0"))
        self.worker = ControllerWorker(controller)
        self.config = config
        self.simulated = controller.get_status().simulated
        self.refreshing = None
        self.command = None
        self.model_check_future = None
        self.closing = None
        self.closed = False
        self._dirty_while_running = False
        self._loading_form = False
        self._session_lock = asyncio.Lock()
        self._watcher: asyncio.Task | None = None
        self._probe: asyncio.Task | None = None
        self._client_endpoint_text = "游戏内客户端接口：未启动"
        self.profile = load_profile()

        self.live_config = None
        self.setWindowTitle("MineCompanion")
        self.resize(856, 614)
        self.setMinimumSize(750, 510)
        detect_local(self.profile)
        self.local_files_ok = False
        self.model_paths = None
        self.world = World("正在查找游戏…")
        self.bound_world = None
        self.issue = ""
        self.scan = None
        self.next_scan = 0
        self.bridge_error = check_bridge() if not self.simulated else ""
        self.plan = None
        self.update_job = None
        if not self.simulated:
            self.update_job = self.worker.submit(asyncio.to_thread, review)

        root = QWidget()
        root.setObjectName("content")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.pages = QStackedWidget()
        self.tabs = QStackedWidget()
        self._build_sidebar(shell)
        workspace = QWidget()
        shell.addWidget(workspace, 1)
        column = QVBoxLayout(workspace)
        column.setContentsMargins(36, 30, 36, 26)
        column.setSpacing(14)
        self.dirty_banner = label("配置已修改，重启伙伴后生效。", "dirtyBanner")
        self.dirty_banner.hide()
        column.addWidget(self.dirty_banner)
        column.addWidget(self.pages, 1)
        self._build_home()
        self._build_settings()
        self._build_logs_tab()
        self.pages.currentChanged.connect(self._sync_navigation)
        self.tabs.currentChanged.connect(self._sync_navigation)
        self._sync_navigation()
        self.setStyleSheet(STYLE)

        self._apply_profile_to_form(self.profile)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(150)
        self.render(controller.get_status(), [])

    def _build_sidebar(self, shell: QHBoxLayout) -> None:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(198)
        shell.addWidget(sidebar)
        menu = QVBoxLayout(sidebar)
        menu.setContentsMargins(12, 24, 12, 18)
        menu.setSpacing(3)
        brand = QHBoxLayout()
        brand.setContentsMargins(9, 0, 0, 0)
        mark = QLabel()
        mark.setPixmap(icon("cube", 21, "#eee").pixmap(21, 21))
        brand.addWidget(mark)
        brand.addWidget(label("MineCompanion", "brand"), 1)
        menu.addLayout(brand)
        menu.addSpacing(23)
        self.navigation = QButtonGroup(self)
        for index, (symbol, title) in enumerate(
            (
                ("home", "主页"),
                ("logs", "运行日志"),
                ("model", "模型配置"),
                ("game", "游戏与伙伴"),
                ("mod", "客户端 Mod"),
            )
        ):
            if index == 2:
                menu.addSpacing(22)
                section = label("设置", "caption")
                section.setIndent(11)
                menu.addWidget(section)
                menu.addSpacing(4)
            button = QPushButton(icon(symbol), "  " + title)
            button.setObjectName("nav")
            button.setAccessibleName(title)
            button.setIconSize(QSize(17, 17))
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.navigation.addButton(button, index)
            menu.addWidget(button)
        self.navigation.idClicked.connect(self._navigate)
        menu.addStretch()
        version = label("模拟模式  ·  3.0.1" if self.simulated else "v3.0.1", "mode")
        version.setIndent(11)
        menu.addWidget(version)

    def _navigate(self, index: int) -> None:
        if index >= 2:
            self.tabs.setCurrentIndex(index - 2)
            self.pages.setCurrentIndex(1)
        else:
            self.pages.setCurrentIndex(2 if index else 0)

    def _sync_navigation(self) -> None:
        section = self.tabs.currentIndex()
        selected = (0, 2 + section, 1)[self.pages.currentIndex()]
        self.navigation.button(selected).setChecked(True)
        if self.navigation.button(selected).isVisible():
            self.navigation.button(selected).setFocus()
        self.settings_title.setText(("模型配置", "游戏与伙伴", "客户端 Mod")[section])
        self.save_profile_button.setVisible(section != 2)

    def _build_home(self) -> None:
        self.home = QWidget()
        self.pages.addWidget(self.home)
        layout = QHBoxLayout(self.home)
        layout.setContentsMargins(0, 0, 0, 0)
        center = QWidget()
        center.setMaximumWidth(434)
        layout.addWidget(center)
        body = QVBoxLayout(center)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addStretch(4)
        mascot = QLabel()
        mascot.setPixmap(icon("companion", 60).pixmap(60, 60))
        body.addWidget(mascot, alignment=Qt.AlignmentFlag.AlignHCenter)
        body.addSpacing(12)
        self.status = label("", "status")
        self.details = label("", "secondary")
        for item in (self.status, self.details):
            item.setAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setWordWrap(True)
            body.addWidget(item)
            body.addSpacing(9)
        body.addSpacing(15)
        self.connect_button = QPushButton(icon("play", 14, "#222"), "  启动伙伴")
        self.disconnect_button = QPushButton(icon("stop", 14), "  停止伙伴")
        self.connect_button.setObjectName("primary")
        self.connect_button.clicked.connect(self._on_connect_clicked)
        self.disconnect_button.clicked.connect(self._on_disconnect_clicked)
        for button in (self.connect_button, self.disconnect_button):
            button.setIconSize(QSize(14, 14))
            button.setFixedWidth(142)
            button.setMinimumHeight(24)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            body.addWidget(button, alignment=Qt.AlignmentFlag.AlignHCenter)
        body.addSpacing(38)
        self.model_info, self.connection, self.player = label(""), label(""), label("")
        for symbol, title, value in (
            ("model", "模型", self.model_info),
            ("game", "Minecraft", self.connection),
            ("player", "当前玩家", self.player),
        ):
            body.addWidget(divider())
            row = QHBoxLayout()
            row.setSpacing(9)
            row.setContentsMargins(1, 13, 1, 13)
            glyph = QLabel()
            glyph.setPixmap(icon(symbol, 16, "#999").pixmap(16, 16))
            row.addWidget(glyph)
            row.addWidget(label(title, "secondary"))
            value.setWordWrap(True)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(value, 1)
            body.addLayout(row)
        body.addStretch(5)

    def _build_settings(self) -> None:
        settings = QWidget()
        self.pages.addWidget(settings)
        layout = QVBoxLayout(settings)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)
        self.settings_title = label("", "title")
        layout.addWidget(self.settings_title)
        layout.addWidget(divider())
        layout.addWidget(self.tabs, 1)
        self._build_model_tab()
        self._build_game_tab()
        self._build_mod_tab()
        self.restart_button = QPushButton("重启并应用")
        self.restart_button.setEnabled(False)
        self.restart_button.clicked.connect(self._on_restart_clicked)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.restart_button)
        self.save_profile_button.setObjectName("primary")
        actions.addWidget(self.save_profile_button)
        layout.addLayout(actions)

    def _new_form(self) -> QFormLayout:
        tab = QWidget()
        tab.setObjectName("form")
        form = QFormLayout(tab)
        form.setContentsMargins(0, 3, 10, 8)
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(15)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(tab)
        self.tabs.addWidget(scroll)
        return form

    def _build_model_tab(self) -> None:
        self.model_form = form = self._new_form()
        self.provider_combo = QComboBox()
        for kind, preset in PROVIDER_PRESETS.items():
            self.provider_combo.addItem(preset.label, kind)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow("模型供应商", self.provider_combo)

        self.model_edit = QLineEdit()
        self.model_edit.textChanged.connect(self._mark_dirty)
        form.addRow("模型名称", self.model_edit)

        self.base_url_edit = QLineEdit()
        self.base_url_edit.textChanged.connect(self._mark_dirty)
        form.addRow("Base URL", self.base_url_edit)

        self.cognitive_combo = QComboBox()
        self.cognitive_combo.addItem("轻量混合 · 适合本地小模型", "lightweight")
        self.cognitive_combo.addItem("高级自主 · 多轮深度思考", "advanced")
        self.cognitive_combo.currentIndexChanged.connect(self._mark_dirty)
        form.addRow("认知模式", self.cognitive_combo)

        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("保存在系统钥匙串中")
        self.api_key_edit.textChanged.connect(self._mark_dirty)
        form.addRow("API Key", self.api_key_edit)

        self.gguf_row = gguf_row = QHBoxLayout()
        self.gguf_edit = QLineEdit()
        self.gguf_edit.setToolTip("本地 GGUF 模型文件")
        self.gguf_edit.textChanged.connect(self._mark_dirty)
        gguf_btn = QPushButton("浏览…")
        gguf_btn.clicked.connect(self._browse_gguf)
        gguf_row.setSpacing(8)
        gguf_row.addWidget(self.gguf_edit, stretch=1)
        gguf_row.addWidget(gguf_btn)
        form.addRow("GGUF 文件", gguf_row)

        self.llama_row = llama_row = QHBoxLayout()
        self.llama_server_edit = QLineEdit()
        self.llama_server_edit.setPlaceholderText("留空则自动探测 runtime/llama-server")
        self.llama_server_edit.textChanged.connect(self._mark_dirty)
        llama_btn = QPushButton("浏览…")
        llama_btn.clicked.connect(self._browse_llama_server)
        llama_row.setSpacing(8)
        llama_row.addWidget(self.llama_server_edit, stretch=1)
        llama_row.addWidget(llama_btn)
        form.addRow("llama-server", llama_row)

        probe_row = QHBoxLayout()
        self.test_model_button = QPushButton("测试模型连接")
        self.test_model_button.clicked.connect(self._on_test_model_clicked)
        self.save_profile_button = QPushButton("保存配置")
        self.save_profile_button.clicked.connect(self._save_settings)
        self.test_result_label = label("", "secondary")
        self.test_result_label.setWordWrap(True)
        probe_row.addWidget(self.test_model_button)

        probe_row.addWidget(self.test_result_label, stretch=1)
        form.addRow("连接检查", probe_row)

        self.cost_note = label("", "secondary")
        self.cost_note.setWordWrap(True)
        form.addRow("", self.cost_note)

    def _build_game_tab(self) -> None:
        form = self._new_form()
        self.manual = QCheckBox("手动填写服务器和玩家信息")
        self.manual.toggled.connect(self._mark_dirty)
        form.addRow("连接方式", self.manual)
        self.mc_host_edit = QLineEdit()
        self.mc_host_edit.textChanged.connect(self._mark_dirty)
        form.addRow("Minecraft 地址", self.mc_host_edit)

        self.mc_port_spin = QSpinBox()
        self.mc_port_spin.setRange(1, 65535)
        self.mc_port_spin.valueChanged.connect(self._mark_dirty)
        form.addRow("LAN 端口", self.mc_port_spin)

        self.auth_combo = QComboBox()
        self.auth_combo.addItem("离线局域网", "offline")
        self.auth_combo.addItem("微软账号", "microsoft")
        self.auth_combo.currentIndexChanged.connect(self._mark_dirty)
        form.addRow("账号认证", self.auth_combo)

        self.owner_edit = QLineEdit()
        self.owner_edit.setPlaceholderText("Minecraft 玩家名")
        self.owner_edit.textChanged.connect(self._mark_dirty)
        form.addRow("主玩家名", self.owner_edit)

        self.bot_edit = QLineEdit()
        self.bot_edit.textChanged.connect(self._mark_dirty)
        form.addRow("伙伴名称", self.bot_edit)

        self.persona_combo = QComboBox()
        names = {"companion": "自然友好", "concise": "简短直接", "cheerful": "轻快积极"}
        for preset_name, desc in STYLE_INSTRUCTIONS.items():
            self.persona_combo.addItem(names.get(preset_name, desc), preset_name)
        self.persona_combo.currentIndexChanged.connect(self._mark_dirty)
        form.addRow("人格预设", self.persona_combo)

        self.persona_style_edit = QLineEdit()
        self.persona_style_edit.setPlaceholderText("可选，例如「搭档」")
        self.persona_style_edit.textChanged.connect(self._mark_dirty)
        form.addRow("主玩家称呼", self.persona_style_edit)

        self.max_steps_spin = QSpinBox()
        self.max_steps_spin.setRange(1, 30)
        self.max_steps_spin.valueChanged.connect(self._mark_dirty)
        form.addRow("最大任务步数", self.max_steps_spin)

        self.eat_threshold_spin = QDoubleSpinBox()
        self.eat_threshold_spin.setRange(1.0, 19.0)
        self.eat_threshold_spin.setSingleStep(1.0)
        self.eat_threshold_spin.valueChanged.connect(self._mark_dirty)
        form.addRow("自动进食阈值", self.eat_threshold_spin)

        flags_row = QHBoxLayout()
        self.auto_follow_check = QCheckBox("空闲自动跟随主玩家")
        self.native_chat_check = QCheckBox("同步至游戏聊天栏")
        self.auto_follow_check.stateChanged.connect(self._mark_dirty)
        self.native_chat_check.stateChanged.connect(self._mark_dirty)
        flags_row.addWidget(self.auto_follow_check)
        flags_row.addWidget(self.native_chat_check)
        form.addRow("交互选项", flags_row)

        def show_manual(checked: bool) -> None:
            for field in (self.owner_edit, self.mc_host_edit, self.mc_port_spin):
                form.setRowVisible(field, checked)

        self.manual.toggled.connect(show_manual)
        show_manual(False)

    def _build_mod_tab(self) -> None:
        mod = QWidget()
        panel = QVBoxLayout(mod)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.setSpacing(12)
        panel.addWidget(label(TARGET))
        self.mod_status = label("正在检查…" if not self.simulated else "模拟模式", "secondary")
        self.mod_status.setWordWrap(True)
        panel.addWidget(self.mod_status)
        self.update_button = QPushButton("检查更新")
        self.update_button.clicked.connect(self._update_mod)
        self.update_button.setIcon(icon("download", 16))
        panel.addWidget(self.update_button, alignment=Qt.AlignmentFlag.AlignLeft)
        panel.addSpacing(18)
        self.instances = QTreeWidget()
        self.instances.setRootIsDecorated(False)
        self.instances.setSelectionMode(QTreeWidget.SelectionMode.NoSelection)
        self.instances.setHeaderLabels(["Prism 实例", "Minecraft", "Fabric Loader"])
        header = self.instances.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.resizeSection(1, 105)
        header.resizeSection(2, 105)
        panel.addWidget(self.instances)
        self.inventory_job = None
        if not self.simulated:
            self.inventory_job = self.worker.submit(asyncio.to_thread, inventory)
        self.tabs.addWidget(mod)

    def _update_mod(self) -> None:
        if self.update_job or self.simulated:
            return
        self.mod_status.setText("正在检查文件…")
        self.update_job = self.worker.submit(asyncio.to_thread, review, self.plan)

    def _save_settings(self) -> None:
        if self._save_current_profile():
            self.pages.setCurrentIndex(0)
            self.issue = ""
            self.statusBar().showMessage("已保存", 2500)

    def _build_logs_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        header = QHBoxLayout()
        header.addWidget(label("运行日志", "title"), 1)
        self.cancel_button = QPushButton("停止任务")
        self.cancel_button.clicked.connect(lambda: self.call(self.worker.controller.cancel_task))
        header.addWidget(self.cancel_button)
        layout.addLayout(header)
        self.client_info_label = label(self._client_endpoint_text, "secondary")
        self.client_info_label.setWordWrap(True)
        layout.addWidget(self.client_info_label)
        self.output = QPlainTextEdit(readOnly=True)
        self.output.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.output.setPlaceholderText("启动伙伴后，聊天记录和运行日志会显示在这里。")
        layout.addWidget(self.output, stretch=1)
        self.pages.addWidget(tab)

    def _apply_profile_to_form(self, profile: LauncherProfile) -> None:
        self._loading_form = True
        try:
            idx = self.provider_combo.findData(profile.provider)
            if idx >= 0:
                self.provider_combo.setCurrentIndex(idx)
            self.model_edit.setText(profile.model)
            self.base_url_edit.setText(profile.base_url)
            c_idx = self.cognitive_combo.findData(profile.cognitive_mode)
            if c_idx >= 0:
                self.cognitive_combo.setCurrentIndex(c_idx)
            self.api_key_edit.setText(
                "" if profile.provider == "local" else load_api_key(profile.provider)
            )
            self.saved_key = self.api_key_edit.text()
            self.gguf_edit.setText(profile.gguf_path)
            self.llama_server_edit.setText(profile.llama_server_path)
            self.manual.setChecked(profile.manual)
            self.mc_host_edit.setText(profile.mc_host)
            self.mc_port_spin.setValue(profile.mc_port)
            a_idx = self.auth_combo.findData(profile.auth)
            if a_idx >= 0:
                self.auth_combo.setCurrentIndex(a_idx)
            self.owner_edit.setText(profile.owner_username)
            self.bot_edit.setText(profile.bot_username)
            p_idx = self.persona_combo.findData(profile.persona_preset)
            if p_idx >= 0:
                self.persona_combo.setCurrentIndex(p_idx)
            self.persona_style_edit.setText(profile.persona_style)
            self.max_steps_spin.setValue(profile.max_steps)
            self.eat_threshold_spin.setValue(profile.eat_threshold)
            self.auto_follow_check.setChecked(profile.auto_follow)
            self.native_chat_check.setChecked(profile.native_chat)
            self._update_provider_field_states()
        finally:
            self._loading_form = False

    def _on_provider_changed(self) -> None:
        kind = self.provider_combo.currentData()
        if not kind:
            return
        preset = PROVIDER_PRESETS[kind]
        if not self._loading_form:
            self._loading_form = True
            try:
                self.model_edit.setText(preset.default_model)
                self.base_url_edit.setText(preset.default_base_url)
                c_idx = self.cognitive_combo.findData(preset.default_cognitive_mode)
                if c_idx >= 0:
                    self.cognitive_combo.setCurrentIndex(c_idx)
                self.api_key_edit.setText("" if kind == "local" else load_api_key(kind))
                self.saved_key = self.api_key_edit.text()
            finally:
                self._loading_form = False
            self._mark_dirty()
        self._update_provider_field_states()

    def _update_provider_field_states(self) -> None:
        kind = self.provider_combo.currentData() or "local"
        is_local = kind == "local"
        for field in (self.api_key_edit, self.model_edit, self.base_url_edit):
            self.model_form.setRowVisible(field, not is_local)
        for row in (self.gguf_row, self.llama_row):
            self.model_form.setRowVisible(row, is_local)
        self.cost_note.setText(
            "启动时会自动检查本地模型，无需提前测试。"
            if is_local
            else "测试和使用在线模型可能产生费用。"
        )
        self.test_result_label.clear()

    def _collect_profile(self) -> LauncherProfile:
        return LauncherProfile(
            provider=str(self.provider_combo.currentData() or "local"),
            model=self.model_edit.text().strip(),
            base_url=self.base_url_edit.text().strip(),
            cognitive_mode=self.cognitive_combo.currentData() or "lightweight",
            gguf_path=self.gguf_edit.text().strip() or "models/Qwen3.5-4B-Q4_K_M.gguf",
            llama_server_path=self.llama_server_edit.text().strip(),
            manual=self.manual.isChecked(),
            client_port=self.profile.client_port,
            mc_version=self.profile.mc_version,
            mc_host=self.mc_host_edit.text().strip() or "127.0.0.1",
            mc_port=int(self.mc_port_spin.value()),
            auth=self.auth_combo.currentData() or "offline",
            owner_username=self.owner_edit.text().strip(),
            bot_username=self.bot_edit.text().strip() or "MineCompanion",
            persona_preset=str(self.persona_combo.currentData() or "companion"),
            persona_style=self.persona_style_edit.text().strip(),
            auto_follow=self.auto_follow_check.isChecked(),
            native_chat=self.native_chat_check.isChecked(),
            max_steps=int(self.max_steps_spin.value()),
            eat_threshold=float(self.eat_threshold_spin.value()),
        )

    def _save_current_profile(self) -> LauncherProfile | None:
        profile = self._collect_profile()
        try:
            if profile.provider == "local":
                if not profile.llama_server_path:
                    detect_local(profile)
                if not valid_file(profile.gguf_path) or not valid_file(
                    profile.llama_server_path, True
                ):
                    raise ValueError("请选择有效的 GGUF 和 llama-server")
                self.llama_server_edit.setText(profile.llama_server_path)
            build_settings(profile)
            save_profile(profile)
        except (OSError, ValueError) as exc:
            self.model_paths = None
            self.test_result_label.setText(f"配置无法保存：{exc}")
            self.pages.setCurrentIndex(1)
            self.tabs.setCurrentIndex(0)
            return None
        if (
            profile.provider != "local"
            and self.api_key_edit.text() != self.saved_key
            and not store_api_key(profile.provider, self.api_key_edit.text())
        ):
            self.statusBar().showMessage("钥匙串不可用，密钥更改仅在本次运行中生效。")
        else:
            self.saved_key = self.api_key_edit.text()
        self.profile = profile
        return profile

    def _mark_dirty(self) -> None:
        if self._loading_form or self.simulated:
            return
        lifecycle = self.worker.controller.get_status().lifecycle
        if lifecycle in {"running", "starting"}:
            self._dirty_while_running = True
            self.dirty_banner.setVisible(True)
            self.restart_button.setEnabled(True)

    def _browse_gguf(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "选择本地 GGUF 模型", str(ROOT / "models"), "GGUF (*.gguf);;All (*)"
        )
        if selected:
            self.gguf_edit.setText(selected)

    def _browse_llama_server(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "选择 llama-server 可执行文件", str(ROOT), "All (*)"
        )
        if selected:
            self.llama_server_edit.setText(selected)

    def _on_test_model_clicked(self) -> None:
        profile = self._save_current_profile()
        if profile is None:
            return
        key = self.api_key_edit.text().strip()
        try:
            cfg = build_settings(profile, api_key_value=key or None)
        except ValueError as exc:
            self.test_result_label.setText(f"配置错误：{exc}")
            return
        self.test_model_button.setEnabled(False)
        self.test_result_label.setText("正在测试模型连接...")
        self.model_check_future = self.worker.submit(self._check_model, cfg, key)

    async def _check_model(self, cfg: Settings, key: str) -> ConnectionCheckResult:
        if self._probe or self._watcher or self.closing is not None or self._session_lock.locked():
            raise ValueError("请先停止当前会话。")
        self._probe = asyncio.current_task()
        try:
            return await check_model_connection(
                cfg, api_key_override=key or None, timeout=90 if cfg.provider == "local" else 15
            )
        finally:
            self._probe = None

    def _on_connect_clicked(self) -> None:
        if self.simulated:
            self.call(self.worker.controller.start, self.config)
        elif self.config is not None:
            self.call(self._start_managed_session, self.config)
        else:
            self._launch(False)

    def _launch(self, restart: bool) -> None:
        if self.command or self.model_check_future:
            return
        self.issue = ""
        profile = self._save_current_profile()
        if profile is None:
            return
        world = None
        if not profile.manual:
            world = discover_world()
            if not world.port:
                self.issue = world.message
                return
            profile = replace(
                profile,
                mc_host="127.0.0.1",
                mc_port=world.port,
                owner_username=world.player,
                mc_version="26.1",
            )
        if not profile.owner_username:
            self.issue = "请在「游戏与伙伴」中填写主玩家名。"
            return
        try:
            cfg = build_settings(profile, api_key_value=self.api_key_edit.text().strip() or None)
        except ValueError as exc:
            self.issue = str(exc)
            return
        self.world = world or self.world
        self._dirty_while_running = False
        self.dirty_banner.hide()
        self.pages.setCurrentIndex(0)
        operation = self._restart_managed_session if restart else self._start_managed_session
        self.call(operation, cfg, world)

    def _on_disconnect_clicked(self) -> None:
        if self.simulated:
            self.call(self.worker.controller.stop_agent)
            return
        self._dirty_while_running = False
        self.dirty_banner.setVisible(False)
        self.restart_button.setEnabled(False)
        self.call(self._stop_managed_session)

    def _on_restart_clicked(self) -> None:
        self._launch(True)

    async def _start_managed_session(self, cfg: Settings, world: World | None = None) -> None:
        async with self._session_lock:
            controller = self.worker.controller
            if (
                self.closing is not None
                or self._probe
                or (self._watcher and not self._watcher.done())
            ):
                raise ValueError("会话正在运行或模型测试尚未结束。")
            if controller.runner and not controller.runner.done():
                raise ValueError("Agent 已在启动或运行。")
            controller.events = EventJournal(controller._redact)
            async with AsyncExitStack() as exits:
                token = secrets.token_urlsafe(32)
                port = await exits.enter_async_context(
                    serve_client(controller, token, self.profile.client_port)
                )
                exits.enter_context(
                    active_client_pointer(
                        port=port,
                        token=token,
                        session=controller.events.session,
                        bot_username=cfg.game.bot_username,
                        owner_username=cfg.game.owner_username,
                        provider=cfg.provider,
                        model=cfg.model.model or "",
                    )
                )
                if world and discover_world() != world:
                    raise ValueError("游戏已切换，请重新启动伙伴")
                await controller.start(cfg)
                self.bound_world = world
                self.live_config = cfg
                self._client_endpoint_text = (
                    f"游戏内客户端接口已启动：127.0.0.1:{port}（按 G 打开）"
                )
                self._watcher = asyncio.create_task(self._watch_session(exits.pop_all()))

    async def _watch_session(self, exits: AsyncExitStack) -> None:
        try:
            await self.worker.controller.wait()
        finally:
            try:
                await exits.aclose()
            finally:
                self._client_endpoint_text = "游戏内客户端接口：未启动"
                self.bound_world = None
                self.live_config = None
                self._watcher = None

    async def _stop_managed_session(self) -> None:
        async with self._session_lock:
            watcher = self._watcher
            await self.worker.controller.stop_agent()
            if watcher:
                _, pending = await asyncio.wait({watcher}, timeout=10)
                if pending:
                    raise TimeoutError("客户端连接仍在关闭。")
                if not watcher.cancelled():
                    watcher.result()

    async def _shutdown(self) -> None:
        if self._probe:
            probe = self._probe
            probe.cancel()
            _, pending = await asyncio.wait({probe}, timeout=12)
            if pending:
                raise TimeoutError("模型连接测试仍在退出。")
        await self._stop_managed_session()

    async def _restart_managed_session(self, cfg: Settings, world: World | None) -> None:
        await self._stop_managed_session()
        await self._start_managed_session(cfg, world)

    def call(self, operation, *args: Any) -> None:
        if self.command is None or self.command.done():
            self.command = self.worker.submit(operation, *args)

    def refresh(self) -> None:
        if self.parent_pid and os.getppid() != self.parent_pid and not self.closing:
            self.close()
        if self.inventory_job and self.inventory_job.done():
            if not self.inventory_job.exception():
                for row in self.inventory_job.result():
                    QTreeWidgetItem(self.instances, row.rsplit("  ·  ", 2))
            self.inventory_job = None
        if self.update_job and self.update_job.done():
            try:
                message, self.plan = self.update_job.result()
                self.mod_status.setText(message)
            except Exception as exc:
                self.mod_status.setText(f"检查失败：{exc}")
                self.plan = None
            self.update_button.setText("备份并更新" if self.plan else "重新检查")
            self.navigation.button(4).setText(
                "  客户端 Mod  ·  有更新" if self.plan else "  客户端 Mod"
            )
            self.update_job = None
        if self.closing is not None:
            if (
                not self.update_job
                and self.closing.done()
                and (self.refreshing is None or self.refreshing.done())
            ):
                if error := self.closing.exception():
                    self.output.appendPlainText(str(error))
                    self.closing = None
                    self.setEnabled(True)
                    self.pages.setCurrentIndex(2)
                    return
                self.timer.stop()
                self.worker.close()
                self.closed = True
                self.close()
            return
        if self.scan and self.scan.done():
            self.world = self.scan.result()
            self.scan = None
        if not self.scan and time.monotonic() >= self.next_scan and not self.simulated:
            self.scan = self.worker.submit(discover_world)
            self.next_scan = time.monotonic() + 1
        if self.model_check_future and self.model_check_future.done():
            self.test_model_button.setEnabled(True)
            err = self.model_check_future.exception()
            if err:
                self.test_result_label.setText(f"测试异常：{err}")
            else:
                res: ConnectionCheckResult = self.model_check_future.result()
                prefix = "通过" if res.ok else "失败"
                self.test_result_label.setText(f"[{prefix}] {res.message}")
            self.model_check_future = None
        if self.command and self.command.done():
            error = self.command.exception()
            if error:
                self.issue = str(error)
                self.output.appendPlainText(self.issue)
            self.command = None
        if self.refreshing and self.refreshing.done():
            self.render(*self.refreshing.result())
            self.refreshing = None
        if self.refreshing is None:
            controller = self.worker.controller
            self.refreshing = self.worker.submit(
                lambda: (controller.get_status(), controller.get_logs())
            )

    def render(self, status, logs) -> None:
        names = {
            "idle": "未连接",
            "starting": "正在启动",
            "running": "已连接",
            "stopping": "正在退出",
            "error": "运行失败",
        }
        running = status.lifecycle in {"running", "starting"}
        if running and self.bound_world and self.world != self.bound_world and not self.command:
            if discover_world() != self.bound_world:
                self.issue = "世界、玩家或 LAN 端口已变化，已请求停止"
                self._on_disconnect_clicked()
        title = names[status.lifecycle]
        if status.lifecycle == "starting":
            title = "正在加载模型" if status.model == "loading" else "正在加入 Minecraft"
        if status.lifecycle == "running":
            title = "伙伴已加入" if status.game and status.game.connected else "正在重新连接"
        if status.lifecycle == "idle" and not self.simulated:
            title = (
                "准备启动"
                if self.world.port or self.manual.isChecked() or self.config
                else "等待游戏"
            )
        self.status.setText(title)
        self.connect_button.setVisible(not running and status.lifecycle != "stopping")
        self.disconnect_button.setVisible(running or status.lifecycle == "stopping")
        self.restart_button.setVisible(self._dirty_while_running)
        idle = (
            status.lifecycle in {"idle", "error"}
            and not self.command
            and not self.model_check_future
        )
        self.update_button.setEnabled(idle and not self.update_job and not self.simulated)
        manual = self.manual.isChecked()
        ready = manual or self.world.port or self.config or self.simulated
        self.connect_button.setEnabled(
            bool(
                idle and ready and not self.update_job and (self.simulated or not self.bridge_error)
            )
        )
        self.test_model_button.setEnabled(idle and not self.simulated and self.config is None)
        self.disconnect_button.setEnabled(status.lifecycle in {"running", "starting"})
        self.cancel_button.setEnabled(status.lifecycle == "running")
        self.restart_button.setEnabled(
            self.config is None
            and self._dirty_while_running
            and status.lifecycle in {"running", "starting"}
        )
        self.client_info_label.setText(self._client_endpoint_text)
        model = {
            "idle": "空闲",
            "loading": "加载中",
            "configured": "已配置",
            "ready": "就绪",
            "error": "错误",
        }[status.model]
        profile = self._collect_profile()
        label = profile.model
        hint = "启动后回到 Minecraft，按 G 开始交流。"
        if profile.provider == "local":
            label = Path(profile.gguf_path).stem
            paths = (profile.gguf_path, profile.llama_server_path)
            if paths != self.model_paths:
                self.model_paths = paths
                self.local_files_ok = valid_file(paths[0]) and valid_file(paths[1], True)
            if not self.local_files_ok:
                model = "待配置"
                hint = "请在「模型配置」中选择 GGUF 文件和 llama-server。"
            elif idle and model == "空闲":
                model = "已配置"
        else:
            hint = "在线模型可能产生费用"
        world = self.world
        if self.config:
            label = self.config.model.model or self.config.provider
            world = World(
                f"{self.config.game.host}:{self.config.game.port}", self.config.game.owner_username
            )
        elif manual:
            world = World(f"手动 · {profile.mc_host}:{profile.mc_port}", profile.owner_username)
        elif not ready and model != "待配置":
            hint = (
                "请先在「客户端 Mod」中更新，再进入游戏。"
                if self.plan
                else "进入单人世界，在暂停菜单中对局域网开放。"
            )
        if running and self.live_config:
            cfg = self.live_config
            label = Path(cfg.model.model_path).stem if cfg.provider == "local" else cfg.model.model
            world = self.bound_world or World(
                f"{cfg.game.host}:{cfg.game.port}", cfg.game.owner_username
            )
            model = {"loading": "加载中", "ready": "就绪", "configured": "已配置"}.get(
                status.model, model
            )
        if running:
            hint = "回到 Minecraft，按 G 交流" if status.auth == "connected" else "等待游戏连接…"
            if status.auth == "device_login":
                hint = "微软首次登录需通过 CLI 完成设备验证"
        if self.simulated:
            hint = "模拟模式 · 不连接真实游戏"
            if game := status.game:
                action = game.action.name if game.action else "空闲"
                hint = f"模拟模式 · 生命 {game.health} · 饥饿 {game.food} · 任务 {action}"
                world = World("模拟连接", game.username)
        self.model_info.setText(f"{label}   ·   {model}")
        self.connection.setText(
            "未连接" if self.plan and world.message.startswith("等待游戏") else world.message
        )
        self.player.setText(world.player or "—")
        self.details.setText(status.error or self.issue or self.bridge_error or hint)
        entries = "\n".join(f"{entry.player or entry.kind}  {entry.text}" for entry in logs)
        if entries and self.output.toPlainText() != entries:
            self.output.setPlainText(entries)
            scrollbar = self.output.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

    def closeEvent(self, event) -> None:
        if self.closed:
            event.accept()
            return
        event.ignore()
        if self.closing is None:
            self.setEnabled(False)
            self.closing = self.worker.submit(self._shutdown)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true")
    mode.add_argument("--config", type=Path, help="Start a real session from a settings file")
    parser.add_argument("--edition", choices=("full", "lite"), default="full")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    config = load_settings(args.edition, args.config, {}) if args.config else None
    app = QApplication(sys.argv[:1])
    app.setApplicationName("MineCompanion")
    if icon := os.getenv("MINECOMPANION_ICON"):
        app.setWindowIcon(QIcon(icon))
    if not args.mock:
        home = home_config_dir()
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = QLockFile(str(home / "launcher.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            print("启动器已运行或无法锁定配置目录。", file=sys.stderr)
            return 1
    controller = MockController() if args.mock else ApplicationController()
    window = Window(controller, config)
    window.show()

    def focus(*_args):
        window.showNormal()
        window.raise_()
        window.activateWindow()

    if hasattr(signal, "SIGUSR1"):
        signal.signal(signal.SIGUSR1, focus)
    signal.signal(signal.SIGTERM, lambda *_: window.close())
    focus()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
