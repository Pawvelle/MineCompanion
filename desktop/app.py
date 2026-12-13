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
from PySide6.QtCore import QEvent, QLockFile, QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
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
from companion.paths import frozen, model_path
from companion.persona import STYLE_INSTRUCTIONS
from companion.providers import (
    LOCAL_PROBE_TIMEOUT,
    PROVIDER_PRESETS,
    ConnectionCheckResult,
    check_model_connection,
)

from . import appearance, i18n
from .appearance import icon
from .brand import APP_VERSION, render_icon
from .choice import ChoiceBox
from .discovery import World, check_bridge, detect_local, discover_world, valid_file, world_message
from .i18n import language
from .intro import StartupOverlay, WelcomeMark, reduced_motion
from .launch_view import brief, message_text, model_name, overview
from .model_panel import ModelPanel
from .prism import inventory, mod_message, review
from .profiles import LauncherProfile, build_settings, home_config_dir, load_profile, save_profile
from .secrets import key_account, load_api_key, pending_api_key, store_api_key
from .skin_panel import SkinPanel
from .skins import skin_session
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

    device_login = Signal(str)

    def __init__(self, controller: ApplicationController, config: Settings | None = None):
        super().__init__()
        i18n.load_language()
        self.parent_pid = 0 if frozen() else int(os.getenv("MINECOMPANION_WRAPPER", "0"))
        self.worker = ControllerWorker(controller)
        self.config = config
        self.simulated = controller.get_status().simulated
        self.refreshing = None
        self.command = None
        self.model_check_future = None
        self.closing = None
        self.closed = False
        self._last_status = controller.get_status()
        self._logs = []
        self._log_error = ""
        self._dirty_while_running = False
        self._loading_form = False
        self._session_lock = asyncio.Lock()
        self._watcher: asyncio.Task | None = None
        self._probe: asyncio.Task | None = None
        self._client_endpoint_text = "游戏面板尚未启动"
        self.profile = load_profile()

        self.live_config = None
        self.setWindowTitle("MineCompanion")
        self.resize(830, 628)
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
        self.inventory_job = None
        self.prism_checked = False

        root = QWidget()
        root.setObjectName("content")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.pages = QStackedWidget()
        self.workbench = None
        self.mode_page = 0
        self.tabs = QStackedWidget()
        self.icon_buttons: dict[QPushButton, str] = {}
        self.field_icons: dict[QLabel, str] = {}
        self._build_sidebar(shell)
        workspace = QWidget()
        shell.addWidget(workspace, 1)
        self.column = column = QVBoxLayout(workspace)
        column.setContentsMargins(36, 30, 36, 26)
        column.setSpacing(14)
        self.dirty_banner = label(
            language(
                "配置已修改，重启伙伴后生效。", "Restart your companion to apply your changes."
            ),
            "dirtyBanner",
        )
        self.dirty_banner.hide()
        column.addWidget(self.dirty_banner)
        column.addWidget(self.pages, 1)
        self._build_home()
        self.device_login.connect(self._display_device_code, Qt.ConnectionType.QueuedConnection)
        controller.device_prompt = self.device_login.emit
        self._build_settings()
        self._build_logs_tab()
        self.pages.currentChanged.connect(self._sync_navigation)
        self.tabs.currentChanged.connect(self._sync_navigation)
        self._sync_navigation()
        self._apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(self._system_theme_changed)

        self._apply_profile_to_form(self.profile)
        for control in self.findChildren(QPushButton):
            control.setCursor(Qt.CursorShape.PointingHandCursor)
        QShortcut(QKeySequence.StandardKey.Preferences, self, activated=lambda: self._navigate(2))
        QShortcut(QKeySequence("Escape"), self, activated=self._back)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=lambda: self._navigate(1))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(150)
        self.render(controller.get_status(), [])
        self.home.setFocus()
        self.opening = StartupOverlay(self, self.mark)
        self.opening.deadline.timeout.connect(self._slow_start)
        self.opening.begin(
            self.light,
            (appearance.LIGHT if self.light else appearance.DARK)["bg"],
            not reduced_motion() and not self.bridge_error,
        )

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self.opening.done and self.refreshing is None:
            self.refresh()

    def hideEvent(self, event) -> None:
        self.opening.dismiss()
        super().hideEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "opening"):
            if self.isMinimized():
                self.opening.dismiss()
            self.mark.reschedule()
            if self.workbench:
                self.workbench.emblem.reschedule()

    def _slow_start(self) -> None:
        if self.opening.loaded:
            return
        self.status.setText(language("正在检查运行环境", "Checking your setup"))
        self.details.setText(
            language(
                "检查时间较长。可以先打开设置或查看运行日志。",
                "This is taking longer than usual. You can open Settings or check Logs.",
            )
        )

    def _build_sidebar(self, shell: QHBoxLayout) -> None:
        self.sidebar = sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(202 if i18n.is_english() else 186)
        shell.addWidget(sidebar)
        menu = QVBoxLayout(sidebar)
        menu.setContentsMargins(12, 21, 12, 20)
        menu.setSpacing(3)
        self.navigation = QButtonGroup(self)
        for index, symbol, title in (
            (0, "back", language("返回主页", "Back home")),
            (2, "model", language("伙伴模型", "Companion model")),
            (3, "game", language("游戏连接", "Game connection")),
            (5, "persona", language("伙伴人格", "Personality")),
            (8, "cube", language("伙伴外观", "Companion skin")),
            (7, "language", language("界面设置", "Appearance")),
            (6, "advanced", language("高级选项", "Advanced options")),
            (4, "mod", language("客户端 Mod", "Client mod")),
            (1, "logs", language("运行日志", "Activity log")),
        ):
            if index in (2, 4):
                menu.addSpacing(19)
                section = label(
                    language("设置", "Settings") if index == 2 else language("维护", "Maintenance"),
                    "caption",
                )
                section.setIndent(11)
                menu.addWidget(section)
                menu.addSpacing(3)
            button = QPushButton("  " + title)
            self.icon_buttons[button] = symbol
            button.setObjectName("nav")
            button.setAccessibleName(title)
            button.setIconSize(QSize(17, 17))
            button.setCheckable(True)
            self.navigation.addButton(button, index)
            menu.addWidget(button)
        self.navigation.idClicked.connect(self._sidebar_click)
        menu.addStretch()
        version = self.version_label = label(self._version_label(), "mode")
        version.setIndent(11)
        menu.addWidget(version)

    def _version_label(self) -> str:
        name = language("模拟模式", "Mock mode") if self.simulated else "MineCompanion"
        return f"{name}\n{APP_VERSION}"

    def _sidebar_click(self, index: int) -> None:
        self._navigate(index or self.mode_page)

    def _back(self) -> None:
        self._navigate(self.mode_page if self.pages.currentIndex() in (1, 2) else 0)

    def _navigate(self, index: int) -> None:
        self.opening.dismiss()
        if index == 9:
            if self.workbench is None:
                from .architect import Workbench

                self.workbench = Workbench(self.worker, lambda: self._navigate(0))
                self.workbench.theme(self.light)
                self.pages.addWidget(self.workbench)
                self._align_home_marks()
            self._sync_world_access()
            self.pages.setCurrentWidget(self.workbench)
        elif index >= 2:
            self.tabs.setCurrentIndex(index - 2)
            self.pages.setCurrentIndex(1)
        else:
            self.pages.setCurrentIndex(2 if index else 0)

    def _sync_navigation(self) -> None:
        section = self.tabs.currentIndex()
        page = self.pages.currentIndex()
        self.sidebar.setVisible(page in (1, 2))
        self.mode_header.setVisible(page in (0, 3))
        if page in (0, 3):
            self.mode_page = 9 if page == 3 else 0
            self.modes.button(self.mode_page).setChecked(True)
            self.navigation.button(0).setText(
                language("  返回建筑工作台", "  Back to Architect")
                if page == 3
                else language("  返回主页", "  Back home")
            )
        self.column.setSpacing(10 if page in (0, 3) else 14)
        if page == 3:
            self.column.setContentsMargins(22, 16, 22, 16)
            return
        # The update badge is only visible in settings. Keep JAR inspection off the
        # normal home → launch → exit path, including very short launcher sessions.
        if page == 1 and not self.simulated and not self.prism_checked:
            self.prism_checked = True
            self.update_button.setEnabled(False)
            self.inventory_job = self.worker.submit(asyncio.to_thread, inventory)
            self.update_job = self.worker.submit(asyncio.to_thread, review)
        if page:
            self.column.setContentsMargins(36, 32, 36, 28)
        else:
            self.column.setContentsMargins(22, 16, 22, 22)
        selected = (0, 2 + section, 1)[page]
        self.navigation.button(selected).setChecked(True)
        if page:
            self.navigation.button(selected).setFocus()
        self.settings_title.setText(self.navigation.button(2 + section).accessibleName())
        self.save_profile_button.setVisible(section not in (2, 5, 6))

    def _display_device_code(self, code: str) -> None:
        if self.worker.controller.get_status().auth != "device_login" or self.closing:
            return
        self.sign_in.setText(
            language(
                '<a href="https://www.microsoft.com/link">Microsoft · 设备登录</a>'
                "　{code}　仅用于你发起的登录",
                '<a href="https://www.microsoft.com/link">Microsoft device sign-in</a>'
                "　{code}　Use only for a sign-in you started.",
            ).format(code=code)
        )
        self.sign_in.show()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._align_home_marks()

    def _align_home_marks(self) -> None:
        # Both pages start below the same header. Never distribute space above
        # the mark based on the forms, translated text or footer below it.
        inset = max(0, (self.height() - 500) * 2 // 5)
        self.home.layout().setContentsMargins(0, inset, 0, 0)
        if self.workbench:
            self.workbench.entry.layout().setContentsMargins(0, inset, 0, 0)

    def _build_home(self) -> None:
        self.home = QWidget()
        self.pages.addWidget(self.home)
        layout = QVBoxLayout(self.home)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.mode_header = QWidget()
        self.column.insertWidget(0, self.mode_header)
        header = QHBoxLayout(self.mode_header)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)
        identity = QHBoxLayout()
        header.addLayout(identity, 1)
        identity.addWidget(label("MineCompanion", "brand"))
        if self.simulated:
            identity.addWidget(label(language("  模拟模式", "  Mock mode"), "caption"))
        self.building_note = label(language("建筑任务进行中", "Architect active"), "accent")
        self.building_note.hide()
        identity.addWidget(self.building_note)
        identity.addStretch()
        modes = QWidget()
        modes.setObjectName("modes")
        switch = QHBoxLayout(modes)
        switch.setContentsMargins(3, 3, 3, 3)
        switch.setSpacing(2)
        self.modes = QButtonGroup(self)
        for page, symbol, text, accessible in (
            (0, "persona", language("生存陪伴", "Companion"), language("生存陪伴", "Companion")),
            (
                9,
                "cube",
                language("创造建筑", "Architect"),
                language("建筑工作台", "Architect workspace"),
            ),
        ):
            button = QPushButton("  " + text)
            button.setObjectName("switch")
            button.setCheckable(True)
            button.setAccessibleName(accessible)
            button.setIconSize(QSize(18, 18))
            self.icon_buttons[button] = symbol
            self.modes.addButton(button, page)
            switch.addWidget(button)
        self.modes.idClicked.connect(self._navigate)
        self.modes.button(0).setChecked(True)
        header.addWidget(modes)
        actions = QHBoxLayout()
        header.addLayout(actions, 1)
        actions.addStretch()
        for symbol, title, page in (
            ("logs", language("日志", "Logs"), 1),
            ("settings", language("设置", "Settings"), 2),
        ):
            button = QPushButton(" " + title)
            button.setObjectName("quiet")
            button.setAccessibleName(title)
            button.setIconSize(QSize(17, 17))
            button.clicked.connect(lambda checked=False, dest=page: self._navigate(dest))
            self.icon_buttons[button] = symbol
            actions.addWidget(button)
        center = Qt.AlignmentFlag.AlignHCenter
        self.mark = WelcomeMark(self.home)
        layout.addWidget(self.mark, alignment=center)
        layout.addSpacing(16)
        self.status = label("", "status")
        self.details = label("", "details")
        for item in (self.status, self.details):
            item.setAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setWordWrap(item == self.details)
            item.setFixedWidth(552)
            item.setMinimumHeight(39 if item == self.status else 24)
            layout.addWidget(item, alignment=center)
            layout.addSpacing(5 if item == self.status else 22)
        self.sign_in = QLabel()
        self.sign_in.setOpenExternalLinks(True)
        self.sign_in.hide()
        layout.addWidget(self.sign_in, alignment=center)
        self.connect_button = QPushButton(language("  启动伙伴", "  Start companion"))
        self.disconnect_button = QPushButton(language("  停止伙伴", "  Stop companion"))
        self.resolve = QPushButton()
        self.resolve.clicked.connect(lambda: self._navigate(self.resolution))
        self.connect_button.clicked.connect(self._on_connect_clicked)
        self.disconnect_button.clicked.connect(self._on_disconnect_clicked)
        for button, name, symbol in (
            (self.connect_button, "launch", "play"),
            (self.disconnect_button, "halt", "stop"),
            (self.resolve, "resolve", "arrow"),
        ):
            self.icon_buttons[button] = symbol
            button.setObjectName(name)
            button.setIconSize(QSize(16, 16))
            button.setFixedSize(204 if i18n.is_english() else 170, 44)
            layout.addWidget(button, alignment=center)

        layout.addSpacing(24)
        layout.addStretch(1)
        self.summary = QWidget()
        self.summary.setFixedWidth(376)
        rows = QVBoxLayout(self.summary)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        rows.addWidget(divider())
        rows.addSpacing(10)
        self.model_info, self.connection, self.player = label(""), label(""), label("")
        for value in (self.model_info, self.player, self.connection):
            value.setProperty("i18nData", True)
        self.model_title = label(language("模型", "Model"), "field")
        self.model_dot = label("●", "dot")
        self.game_dot = label("●", "dot")
        for symbol, title, value, dot in (
            ("model", self.model_title, self.model_info, self.model_dot),
            ("game", label("Minecraft", "field"), self.connection, self.game_dot),
            ("player", label(language("当前玩家", "Player"), "field"), self.player, None),
        ):
            row = QHBoxLayout()
            row.setContentsMargins(2, 0, 2, 0)
            row.setSpacing(9)
            glyph = QLabel()
            glyph.setFixedSize(17, 17)
            self.field_icons[glyph] = symbol
            row.addWidget(glyph)
            title.setFixedHeight(36)
            row.addWidget(title)
            value.setObjectName("value")
            value.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
            row.addStretch()
            if dot is not None:
                row.addWidget(dot)
            row.addWidget(value)
            rows.addLayout(row)
        layout.addWidget(self.summary, alignment=center)
        layout.addStretch(5)

    def _system_theme_changed(self, *_args) -> None:
        if self.theme_combo.currentData() == "system":
            self._apply_theme()

    def _size_modes(self) -> None:
        buttons = self.modes.buttons()
        width = max(button.sizeHint().width() for button in buttons)
        for button in buttons:
            button.setFixedWidth(width)

    def _apply_theme(self) -> None:
        mode = self.theme_combo.currentData()
        light = mode == "light" or (
            mode == "system" and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Light
        )
        colors = appearance.LIGHT if light else appearance.DARK
        self.setStyleSheet(appearance.stylesheet(light))
        self.local_models.theme(colors["accent"])
        for button, symbol in self.icon_buttons.items():
            primary = button in (self.connect_button, self.resolve)
            color = colors["ink" if primary else "secondary"]
            size = button.iconSize().width()
            glyph = icon(symbol, size, color)
            disabled = icon(symbol, size, colors["dim"]).pixmap(QSize(size, size), 2.0)
            glyph.addPixmap(disabled, QIcon.Mode.Disabled)
            button.setIcon(glyph)
        for glyph, symbol in self.field_icons.items():
            glyph.setPixmap(icon(symbol, 17, colors["secondary"]).pixmap(QSize(17, 17), 2.0))
        self.light = light
        if self.workbench:
            self.workbench.theme(light)
        self._size_modes()
        self.mark.set_theme(light, motion=True)
        if hasattr(self, "opening"):
            self.opening.set_theme(light, colors["bg"])

    def _appearance_changed(self) -> None:
        self._apply_theme()
        try:
            appearance.save_preferences(
                self.theme_combo.currentData(), self.skin_combo.currentData()
            )
        except OSError:
            self.visual_note.setText(
                language(
                    "无法保存外观设置，请检查本机配置目录是否可写。",
                    "Couldn’t save appearance settings. Check your folder permissions.",
                )
            )
        else:
            self.visual_note.setText(
                language(
                    "外观已保存。下次打开游戏聊天面板时更新头像。",
                    "Saved. Your avatar will update next time you open in-game chat.",
                )
            )

    def _change_language(self) -> None:
        """Refresh captions without reloading unsaved input or restarting tasks."""
        code = self.language_combo.currentData()
        previous = "en" if i18n.is_english() else "zh"
        if previous == code:
            return
        try:
            i18n.save_language(code)
        except OSError:
            with QSignalBlocker(self.language_combo):
                self.language_combo.setCurrentIndex(self.language_combo.findData(previous))
            self.visual_note.setText(
                language(
                    "无法保存语言设置，请检查配置目录权限。",
                    "Couldn’t save your language. Check the configuration folder permissions.",
                )
            )
            return
        i18n.retranslate(self)
        self._size_modes()
        self.sidebar.setFixedWidth(202 if i18n.is_english() else 186)
        self.version_label.setText(self._version_label())
        for button in (self.connect_button, self.disconnect_button, self.resolve):
            button.setFixedWidth(204 if i18n.is_english() else 170)
        self.visual_note.setText(language("更改会自动保存。", "Changes are saved automatically."))
        self.local_models.retranslate()
        if self.workbench:
            self.workbench.retranslate()
        if self._mod_report and not self.update_job:
            self.mod_status.setText(mod_message(self._mod_report))
        for row in range(self.instances.topLevelItemCount()):
            item = self.instances.topLevelItem(row)
            item.setText(2, i18n.caption(item.text(2)))
        self._render_logs()
        self.render(self._last_status, self._logs, translating=True)

    def _build_appearance_tab(self) -> None:
        form = self._new_form()
        mode, game_skin = appearance.preferences()
        form.addRow(label(language("启动器", "Launcher"), "group"))
        self.language_combo = ChoiceBox()
        self.language_combo.setProperty("i18nData", True)
        self.language_combo.setAccessibleName(language("界面语言", "Language"))
        self.language_combo.addItem("简体中文", "zh")
        self.language_combo.addItem("English", "en")
        self.language_combo.setCurrentIndex(
            self.language_combo.findData("en" if i18n.is_english() else "zh")
        )
        form.addRow(language("界面语言", "Language"), self.language_combo)
        self.language_combo.currentIndexChanged.connect(self._change_language)
        self.theme_combo = ChoiceBox()
        for title, code in (
            (language("深色", "Dark"), "dark"),
            (language("浅色", "Light"), "light"),
            (language("跟随系统", "Match system"), "system"),
        ):
            self.theme_combo.addItem(title, code)
        self.theme_combo.setCurrentIndex(self.theme_combo.findData(mode))
        form.addRow(language("界面主题", "Theme"), self.theme_combo)
        form.addRow(divider())
        form.addRow(label(language("游戏内聊天", "In-game chat"), "group"))
        self.skin_combo = ChoiceBox()
        self.skin_combo.addItem(language("MineCompanion 线条方块", "MineCompanion cube"), False)
        self.skin_combo.addItem(
            language("伙伴的 Minecraft 皮肤", "Companion’s Minecraft skin"), True
        )
        self.skin_combo.setCurrentIndex(int(game_skin))
        form.addRow(language("伙伴头像", "Avatar"), self.skin_combo)
        note = label(
            language(
                "仅改变聊天头像。游戏未提供伙伴皮肤时使用方块标识。"
                "游戏内的深浅主题可在 G 面板的设置里切换。",
                "Only affects the chat avatar. If the skin is unavailable, you’ll see the cube. "
                "Press G in Minecraft to change the chat theme in Settings.",
            ),
            "secondary",
        )
        note.setWordWrap(True)
        form.addRow("", note)
        self.visual_note = label(
            language("更改会自动保存。", "Changes are saved automatically."), "caption"
        )
        self.visual_note.setWordWrap(True)
        form.addRow("", self.visual_note)
        self.theme_combo.currentIndexChanged.connect(self._appearance_changed)
        self.skin_combo.currentIndexChanged.connect(self._appearance_changed)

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
        self._build_persona_tab()
        self._build_advanced_tab()
        self._build_appearance_tab()
        self.outfit = SkinPanel()
        self.tabs.addWidget(self.outfit)
        self.restart_button = QPushButton(language("重启并应用", "Restart to apply"))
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
        self.model_note = label("", "info")
        self.model_note.setWordWrap(True)
        form.addRow(self.model_note)
        self.provider_combo = ChoiceBox()
        names = {
            "local": language("本地 llama.cpp", "Local llama.cpp"),
            "openai_compatible": language("OpenAI 兼容接口", "OpenAI-compatible"),
        }
        for kind, preset in PROVIDER_PRESETS.items():
            self.provider_combo.addItem(names.get(kind, preset.label), kind)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow(language("模型供应商", "Model provider"), self.provider_combo)

        self.model_edit = QLineEdit()
        self.model_edit.textChanged.connect(self._mark_dirty)
        form.addRow(language("模型名称", "Model name"), self.model_edit)

        self.base_url_edit = QLineEdit()
        self.base_url_edit.textChanged.connect(self._on_base_url_changed)
        self.base_url_edit.editingFinished.connect(self._sync_api_key)
        form.addRow("Base URL", self.base_url_edit)

        self._key_account: str | None = None
        self._key_pending = False
        self._credential_saved = True
        self.saved_key = ""
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText(
            language("保存在系统钥匙串中", "Stored in your system keychain")
        )
        self.api_key_edit.textChanged.connect(self._mark_dirty)
        form.addRow("API Key", self.api_key_edit)

        self.local_models = ModelPanel(self.worker, self.profile.model_directory)
        self.local_models.selected.connect(self._select_model)
        self.local_models.directory_changed.connect(self._model_directory)
        form.addRow(self.local_models)

        self.gguf_row = gguf_row = QHBoxLayout()
        self.gguf_edit = QLineEdit()
        self.gguf_edit.setReadOnly(True)
        self.gguf_edit.setToolTip(language("本地 GGUF 模型文件", "Local GGUF file"))
        self.gguf_edit.textChanged.connect(self._mark_dirty)
        self.import_button = gguf_btn = QPushButton(language("导入…", "Import…"))
        gguf_btn.clicked.connect(self._browse_gguf)
        gguf_row.setSpacing(8)
        gguf_row.addWidget(self.gguf_edit, stretch=1)
        gguf_row.addWidget(gguf_btn)
        form.addRow(language("本地文件", "GGUF file"), gguf_row)

        self.llama_row = llama_row = QHBoxLayout()
        self.llama_server_edit = QLineEdit()
        self.llama_server_edit.setPlaceholderText(
            language("留空使用内置引擎", "Built-in engine by default")
        )
        self.llama_server_edit.textChanged.connect(self._mark_dirty)
        llama_btn = QPushButton(language("浏览…", "Browse files…"))
        llama_btn.clicked.connect(self._browse_llama_server)
        llama_row.setSpacing(8)
        llama_row.addWidget(self.llama_server_edit, stretch=1)
        llama_row.addWidget(llama_btn)
        form.addRow(language("外部引擎（可选）", "Engine (optional)"), llama_row)

        probe_row = QHBoxLayout()
        self.test_model_button = QPushButton(language("测试模型连接", "Test connection"))
        self.test_model_button.clicked.connect(self._on_test_model_clicked)
        self.save_profile_button = QPushButton(language("保存并返回", "Save and return"))
        self.save_profile_button.clicked.connect(self._save_settings)
        self.test_result_label = label("", "secondary")
        self.test_result_label.setWordWrap(True)
        probe_row.addWidget(self.test_model_button)

        probe_row.addWidget(self.test_result_label, stretch=1)
        form.addRow(divider())
        form.addRow(language("连接检查", "Connection"), probe_row)

        self.cost_note = label("", "secondary")
        self.cost_note.setWordWrap(True)
        form.addRow("", self.cost_note)

    def _build_game_tab(self) -> None:
        form = self._new_form()
        self.connection_note = label("", "info")
        self.connection_note.setWordWrap(True)
        form.addRow(self.connection_note)
        self.manual = QCheckBox(
            language("手动填写服务器和玩家信息", "Enter server and player details manually")
        )
        self.manual.toggled.connect(self._mark_dirty)
        form.addRow(language("连接方式", "Setup"), self.manual)
        self.mc_host_edit = QLineEdit()
        self.mc_host_edit.textChanged.connect(self._mark_dirty)
        form.addRow(language("Minecraft 地址", "Server address"), self.mc_host_edit)

        self.mc_port_spin = QSpinBox()
        self.mc_port_spin.setRange(1, 65535)
        self.mc_port_spin.valueChanged.connect(self._mark_dirty)
        form.addRow(language("LAN 端口", "LAN port"), self.mc_port_spin)

        self.auth_combo = ChoiceBox()
        self.auth_combo.addItem(language("离线局域网", "Offline LAN"), "offline")
        self.auth_combo.addItem(language("微软账号", "Microsoft account"), "microsoft")
        self.auth_combo.currentIndexChanged.connect(self._mark_dirty)
        form.addRow(language("账号认证", "Authentication"), self.auth_combo)

        self.owner_edit = QLineEdit()
        self.owner_edit.setPlaceholderText(language("Minecraft 玩家名", "Minecraft username"))
        self.owner_edit.textChanged.connect(self._mark_dirty)
        form.addRow(language("主玩家名", "Your username"), self.owner_edit)

        def show_manual(checked: bool) -> None:
            for field in (self.owner_edit, self.mc_host_edit, self.mc_port_spin):
                form.setRowVisible(field, checked)

        self.manual.toggled.connect(show_manual)
        show_manual(False)

    def _build_persona_tab(self) -> None:
        form = self._new_form()
        form.addRow(
            label(
                language(
                    "选择伙伴与你交流的方式。", "Choose how your companion interacts with you."
                ),
                "secondary",
            )
        )
        self.bot_edit = QLineEdit()
        self.bot_edit.textChanged.connect(self._mark_dirty)
        form.addRow(language("伙伴名称", "Companion name"), self.bot_edit)

        self.persona_combo = ChoiceBox()
        names = {
            "companion": language("自然友好", "Warm and friendly"),
            "concise": language("简短直接", "Brief and direct"),
            "cheerful": language("轻快积极", "Cheerful and upbeat"),
        }
        for preset_name, desc in STYLE_INSTRUCTIONS.items():
            self.persona_combo.addItem(names.get(preset_name, desc), preset_name)
        self.persona_combo.currentIndexChanged.connect(self._mark_dirty)
        form.addRow(language("人格预设", "Style"), self.persona_combo)

        self.persona_style_edit = QLineEdit()
        self.persona_style_edit.setPlaceholderText(
            language("可选，例如「搭档」", "Optional, e.g. “Buddy”")
        )
        self.persona_style_edit.textChanged.connect(self._mark_dirty)
        form.addRow(language("主玩家称呼", "Call me"), self.persona_style_edit)

        flags_row = QHBoxLayout()
        self.auto_follow_check = QCheckBox(language("空闲自动跟随主玩家", "Follow me when idle"))
        self.native_chat_check = QCheckBox(language("同步至游戏聊天栏", "Mirror in game chat"))
        self.auto_follow_check.stateChanged.connect(self._mark_dirty)
        self.native_chat_check.stateChanged.connect(self._mark_dirty)
        flags_row.addWidget(self.auto_follow_check)
        flags_row.addWidget(self.native_chat_check)
        form.addRow(divider())
        form.addRow(language("交互选项", "Interaction"), flags_row)

    def _build_advanced_tab(self) -> None:
        form = self._new_form()
        form.addRow(
            label(
                language(
                    "通常保留默认值即可。修改后在下次启动伙伴时生效。",
                    "Changes apply the next time you start your companion.",
                ),
                "secondary",
            )
        )
        self.cognitive_combo = ChoiceBox()
        self.cognitive_combo.addItem(
            language("轻量混合 · 适合本地小模型", "Hybrid · For small local models"), "lightweight"
        )
        self.cognitive_combo.addItem(
            language("高级自主 · 多轮深度思考", "Autonomous · Multi-step reasoning"), "advanced"
        )
        self.cognitive_combo.currentIndexChanged.connect(self._mark_dirty)
        form.addRow(language("认知模式", "Reasoning"), self.cognitive_combo)

        self.max_steps_spin = QSpinBox()
        self.max_steps_spin.setRange(1, 30)
        self.max_steps_spin.valueChanged.connect(self._mark_dirty)
        form.addRow(language("最大任务步数", "Max steps per task"), self.max_steps_spin)

        self.eat_threshold_spin = QDoubleSpinBox()
        self.eat_threshold_spin.setRange(1.0, 19.0)
        self.eat_threshold_spin.setSingleStep(1.0)
        self.eat_threshold_spin.valueChanged.connect(self._mark_dirty)
        form.addRow(language("自动进食阈值", "Auto-eat below"), self.eat_threshold_spin)

        form.addRow(
            label(
                language(
                    "饥饿值满值为 20，低于设定值时伙伴会尝试进食。",
                    "Your companion tries to eat below this food level (out of 20).",
                ),
                "caption",
            )
        )

        self.migration_job = None
        self.memory_import = None
        if frozen() and not self.simulated:
            form.addRow(divider())
            self.memory_import = QPushButton(language("从源码版导入…", "Import from source…"))
            self.memory_import.clicked.connect(self._choose_memory)
            form.addRow(language("伙伴记忆", "Memory"), self.memory_import)
            self.memory_note = label(
                language("停止伙伴后，选择旧项目目录。", "Stop your companion first."), "caption"
            )
            self.memory_note.setWordWrap(True)
            form.addRow("", self.memory_note)

    def _choose_memory(self) -> None:
        if not self.memory_import or not self.memory_import.isEnabled() or self.closing:
            return
        directory = QFileDialog.getExistingDirectory(
            self,
            language("选择旧版 MineCompanion 项目目录", "Select the old MineCompanion project"),
            options=QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
        )
        if not directory:
            return
        choice = QMessageBox.question(
            self,
            language("导入伙伴记忆", "Import companion memory"),
            language(
                "将此项目中的个人和存档记忆复制到本机。保留原文件，跳过已有文件。继续吗？",
                "Copy profile and world memories to this device? Originals and existing files "
                "will be preserved.",
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if (
            choice != QMessageBox.StandardButton.Yes
            or self.closing
            or not self.memory_import.isEnabled()
        ):
            return
        self.memory_import.setEnabled(False)
        self.connect_button.setEnabled(False)
        self.memory_note.setText(language("正在导入…", "Importing…"))
        self.migration_job = self.worker.submit(self._import_memory, Path(directory))

    async def _import_memory(self, project: Path) -> tuple[int, int]:
        from companion.migration import import_memory

        async with self._session_lock:
            if self.worker.controller.get_status().lifecycle != "idle" or self._watcher:
                raise ValueError("Stop the companion first")
            return await asyncio.to_thread(import_memory, project)

    def _build_mod_tab(self) -> None:
        mod = QWidget()
        panel = QVBoxLayout(mod)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.setSpacing(12)
        self.mod_directory: Path | None = None
        self._mod_report = ""
        guide = label(
            language(
                "在启动器中登录，配置 Minecraft 26.1、Fabric Loader ≥ 0.18.4 和 Java 25。"
                "先运行一次并退出，再选择实例。安装后进入单人世界。"
                "使用生存陪伴时，按 Esc 对局域网开放。",
                "Sign in to your launcher and set up Minecraft 26.1, Fabric Loader 0.18.4 "
                "or later and Java 25. Run the game once, quit and select the instance. "
                "After installation, enter a single-player world. For Companion, press Esc "
                "and select Open to LAN.",
            ),
            "caption",
        )
        guide.setWordWrap(True)
        panel.addWidget(guide)
        self.mod_status = label(
            language("正在检查…", "Checking…")
            if not self.simulated
            else language("模拟模式", "Mock mode"),
            "secondary",
        )
        self.mod_status.setWordWrap(True)
        panel.addWidget(self.mod_status)
        buttons = QHBoxLayout()
        self.update_button = QPushButton(language("重新检查", "Check again"))
        self.update_button.clicked.connect(self._update_mod)
        self.icon_buttons[self.update_button] = "download"
        buttons.addWidget(self.update_button)
        self.pick_instance = QPushButton(language("选择实例目录…", "Select instance folder…"))
        self.pick_instance.clicked.connect(self._pick_mod_directory)
        buttons.addWidget(self.pick_instance)
        buttons.addStretch()
        panel.addLayout(buttons)
        self.instances = QTreeWidget()
        self.instances.setRootIsDecorated(False)
        self.instances.setHeaderLabels(
            [language("游戏实例", "Game instance"), "Minecraft", "Fabric Loader"]
        )
        self.instances.itemClicked.connect(self._select_mod_instance)
        self.instances.itemActivated.connect(self._select_mod_instance)
        header = self.instances.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.resizeSection(1, 105)
        header.resizeSection(2, 105)
        panel.addWidget(self.instances)
        self.tabs.addWidget(mod)

    def _pick_mod_directory(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, language("选择实例或游戏目录", "Select an instance or game folder")
        )
        if directory:
            self.instances.clearSelection()
            self._inspect_mod_directory(Path(directory))

    def _select_mod_instance(self, item: QTreeWidgetItem) -> None:
        self._inspect_mod_directory(Path(item.data(0, Qt.ItemDataRole.UserRole)))

    def _inspect_mod_directory(self, directory: Path) -> None:
        if self.update_job or self.simulated or self.closing:
            return
        self.mod_directory = directory
        self.plan = None
        self._update_mod()

    def _update_mod(self) -> None:
        if self.update_job or self.simulated or self.closing:
            return
        if self.plan:
            question = QMessageBox(self)
            question.setWindowTitle(language("确认安装到此实例", "Install in this instance?"))
            question.setTextFormat(Qt.TextFormat.PlainText)
            question.setText(f"{mod_message(self.plan.label)}\n{self.plan.target.parent}")
            question.setInformativeText(
                language(
                    "将备份要替换的文件。共用此目录的游戏配置都会加载这些 Mod。\n",
                    "Files being replaced will be backed up. "
                    "All profiles sharing this folder will load these mods.\n",
                )
                + "\n".join(change.target.name for change in self.plan.changes)
            )
            question.setStandardButtons(
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel
            )
            question.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if question.exec() != QMessageBox.StandardButton.Ok or self.closing:
                return
        self.mod_status.setText(
            language("正在安装并校验…", "Installing and verifying…")
            if self.plan
            else language("正在检查文件…", "Checking files…")
        )
        self.update_job = self.worker.submit(
            asyncio.to_thread, review, self.plan, self.mod_directory
        )

    def _save_settings(self) -> None:
        if self._save_current_profile():
            self._navigate(self.mode_page)
            self.issue = ""
            if self._credential_saved:
                self.statusBar().showMessage(language("配置已保存", "Settings saved"), 2500)

    def _build_logs_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        header = QHBoxLayout()
        header.addWidget(label(language("运行日志", "Activity log"), "title"), 1)
        self.cancel_button = QPushButton(language("停止任务", "Stop task"))
        self.cancel_button.clicked.connect(lambda: self.call(self.worker.controller.cancel_task))
        header.addWidget(self.cancel_button)
        layout.addLayout(header)
        self.log_summary = label("", "secondary")
        layout.addWidget(self.log_summary)
        self.diagnostics = QCheckBox(language("高级诊断", "Diagnostics"))
        self.diagnostics.setToolTip(
            language("显示本机连接信息与详细错误", "Show local connection details and full errors")
        )
        self.client_info_label = label("", "caption")
        self.client_info_label.setWordWrap(True)
        self.output = QPlainTextEdit(readOnly=True)
        controls = QHBoxLayout()
        self.log_filter = ChoiceBox()
        for name, kind in (
            (language("重要事件", "Key events"), ""),
            (language("全部记录", "All entries"), "all"),
            (language("系统", "System"), "system"),
            (language("对话", "Chat"), "chat"),
            (language("异常", "Error"), "error"),
        ):
            self.log_filter.addItem(name, kind)
        self.log_search = QLineEdit()
        self.log_search.setPlaceholderText(language("搜索日志", "Search logs"))
        self.log_search.setClearButtonEnabled(True)
        self.log_search.textChanged.connect(self._render_logs)
        self.log_filter.currentIndexChanged.connect(self._render_logs)
        self.log_tail = QPushButton(language("回到最新", "Jump to latest"))
        self.log_tail.clicked.connect(self._latest)
        controls.addWidget(self.log_filter)
        controls.addWidget(self.log_search, 1)
        controls.addWidget(self.log_tail)
        layout.addLayout(controls)
        layout.addWidget(self.output, stretch=1)
        bottom = QHBoxLayout()
        bottom.addWidget(self.diagnostics)
        bottom.addWidget(self.client_info_label, 1)
        self.client_info_label.hide()
        self.diagnostics.toggled.connect(self.client_info_label.setVisible)
        self.diagnostics.toggled.connect(self._render_logs)
        self.icon_buttons[self.log_tail] = "tail"
        self.icon_buttons[self.cancel_button] = "stop"
        layout.addLayout(bottom)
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
            self._sync_api_key()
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
                self._sync_api_key()
            finally:
                self._loading_form = False
            self._mark_dirty()
        self._update_provider_field_states()

    def _on_base_url_changed(self) -> None:
        if not self._loading_form:
            self._sync_api_key(editing=self.base_url_edit.hasFocus())
            self.test_result_label.clear()
            self._mark_dirty()

    def _sync_api_key(self, *, editing: bool = False) -> None:
        provider = self.provider_combo.currentData() or "local"
        url = self.base_url_edit.text().strip()
        account = key_account(provider, url)
        if account is None or account != self._key_account:
            # Invalidate the old secret immediately, including the line edit's
            # undo history. Avoid querying the OS keyring on every keystroke.
            self._key_account = account
            self._key_pending = account is not None
            self.saved_key = ""
            self.api_key_edit.setText("")
        if self._key_pending and not editing:
            self._key_pending = False
            if not self.api_key_edit.text():
                self.saved_key = load_api_key(provider, url)
                self.api_key_edit.setText(self.saved_key)

    def _update_provider_field_states(self) -> None:
        kind = self.provider_combo.currentData() or "local"
        is_local = kind == "local"
        for field in (self.api_key_edit, self.model_edit, self.base_url_edit):
            self.model_form.setRowVisible(field, not is_local)
        self.model_form.setRowVisible(self.local_models, is_local)
        for row in (self.gguf_row, self.llama_row):
            self.model_form.setRowVisible(row, is_local)
        self.model_note.setText(
            language(
                "可下载推荐模型、导入已有 GGUF，或在供应商列表选择在线服务。也可以稍后设置。",
                "Download, import a GGUF or choose an online provider. You can skip this step.",
            )
            if is_local
            else language(
                "密钥按供应商和服务地址分别保存。首次升级后请核对地址并重新填写密钥。",
                "Keys are saved per provider and URL. After upgrading, check the URL "
                "and re-enter your key.",
            )
        )
        self.cost_note.setText(
            language(
                "启动时会自动检查本地模型，无需提前测试。",
                "The local model is checked automatically at startup.",
            )
            if is_local
            else language(
                "测试和使用在线模型可能产生费用。",
                "Testing or using an online model may incur charges.",
            )
        )
        self.test_result_label.clear()
        for field in (self.gguf_edit, self.llama_server_edit):
            field.setCursorPosition(len(field.text()))

    def _collect_profile(self) -> LauncherProfile:
        return LauncherProfile(
            provider=str(self.provider_combo.currentData() or "local"),
            model=self.model_edit.text().strip(),
            base_url=self.base_url_edit.text().strip(),
            cognitive_mode=self.cognitive_combo.currentData() or "lightweight",
            model_directory=self.profile.model_directory,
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
            if profile.provider != "local" and not profile.base_url:
                raise ValueError(
                    language(
                        "请填写并确认模型服务地址。", "Enter and confirm the model service URL."
                    )
                )
            build_settings(profile)
            save_profile(profile)
        except (OSError, ValueError) as exc:
            self.model_paths = None
            self.test_result_label.setText(
                language("配置无法保存：{}", "Couldn’t save settings. {}").format(
                    message_text(str(exc))
                )
            )
            self.pages.setCurrentIndex(1)
            self.tabs.setCurrentIndex(0)
            return None
        self._sync_api_key()
        changed = self.api_key_edit.text() != self.saved_key
        self._credential_saved = (
            profile.provider == "local"
            or not (changed or pending_api_key(profile.provider, profile.base_url))
            or store_api_key(profile.provider, self.api_key_edit.text(), profile.base_url)
        )
        if not self._credential_saved:
            self.statusBar().showMessage(
                language(
                    "钥匙串不可用，密钥更改仅在本次运行中生效。",
                    "Keychain unavailable. Key changes apply only to this session.",
                ),
                9000,
            )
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

    def _model_directory(self, directory: str) -> None:
        self.profile.model_directory = directory
        self._persist_model()

    def _persist_model(self) -> None:
        # Leave pending edits and the user's chosen online provider untouched.
        try:
            save_profile(self.profile)
        except (OSError, ValueError):
            self.statusBar().showMessage(
                language("模型设置未保存", "Model settings not saved"), 9000
            )

    def _select_model(self, filename: str) -> None:
        self.gguf_edit.setText(filename)
        self.profile.gguf_path = filename
        self.model_paths = None
        self._persist_model()

    def _model_ready(self, profile: LauncherProfile) -> bool:
        if profile.provider != "local":
            return True
        try:
            selected = model_path(profile.gguf_path)
            if selected == self.local_models.store.target:
                ready = self.local_models.ready()
            else:
                ready = valid_file(profile.gguf_path)
            return ready and valid_file(profile.llama_server_path, True)
        except (OSError, ValueError, RuntimeError):
            # An incomplete ~user prefix may be present while editing the engine field.
            return False

    def _browse_gguf(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            language("选择本地模型", "Choose local model"),
            str(self.local_models.store.directory),
            "GGUF (*.gguf)",
        )
        if selected:
            self.local_models.start("import_model", Path(selected))

    def _browse_llama_server(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, language("选择 llama-server", "Choose llama-server"), str(Path.home()), "All (*)"
        )
        if selected:
            self.llama_server_edit.setText(selected)

    def _on_test_model_clicked(self) -> None:
        profile = self._save_current_profile()
        if profile is None:
            return
        if not self._model_ready(profile):
            self.test_result_label.setText(
                language(
                    "请先下载、导入或完成校验。", "Finish download, import or verification first."
                )
            )
            return
        key = self.api_key_edit.text().strip()
        try:
            cfg = build_settings(profile, api_key_value=key or None)
        except ValueError as exc:
            self.test_result_label.setText(
                language("配置错误：{}", "Invalid settings. {}").format(message_text(str(exc)))
            )
            return
        self.test_model_button.setEnabled(False)
        self.test_result_label.setText(language("正在测试模型连接...", "Testing connection…"))
        self.connect_button.setEnabled(False)
        self.model_check_future = self.worker.submit(self._check_model, cfg, key)

    async def _check_model(self, cfg: Settings, key: str) -> ConnectionCheckResult:
        if self._probe or self._watcher or self.closing is not None or self._session_lock.locked():
            raise ValueError(language("请先停止当前会话。", "Stop the current session first."))
        self._probe = asyncio.current_task()
        try:
            return await check_model_connection(
                cfg,
                api_key_override=key or None,
                timeout=LOCAL_PROBE_TIMEOUT if cfg.provider == "local" else 15,
            )
        finally:
            self._probe = None

    def _sync_world_access(self) -> None:
        if not self.workbench:
            return
        active = self._last_status.lifecycle in ("starting", "running", "stopping")
        self.workbench.world_state(active or bool(self.command), self.world)
        button = self.modes.button(9)
        busy = self.workbench.future is not None
        self.building_note.setVisible(busy and self.pages.currentIndex() == 0)
        button.setToolTip(self.workbench.status.text())

    def _on_connect_clicked(self) -> None:
        if self.workbench and self.workbench.controls:
            self.statusBar().showMessage(
                language(
                    "建筑任务正在使用游戏连接，请等待或在工作台暂停。",
                    "Architect is using the game connection. Wait or pause the task in Architect.",
                ),
                5000,
            )
            return
        if self.simulated:
            self.call(self.worker.controller.start, self.config)
        elif self.config is not None:
            self.call(self._start_managed_session, self.config)
        else:
            self._launch(False)

    def _launch(self, restart: bool) -> None:
        if self.command or self.model_check_future or self.closing:
            return
        self.issue = ""
        profile = self._save_current_profile()
        if profile is None:
            return
        if not self._model_ready(profile):
            self._navigate(2)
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
            self.issue = language(
                "请在「游戏连接」中填写主玩家名。", "Enter your username in Game connection."
            )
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
                raise ValueError(
                    language(
                        "会话正在运行或模型测试尚未结束。",
                        "A session or model test is still running.",
                    )
                )
            if controller.runner and not controller.runner.done():
                raise ValueError(
                    language(
                        "Agent 已在启动或运行。", "The companion is already starting or running."
                    )
                )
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
                    raise ValueError(
                        language(
                            "游戏已切换，请重新启动伙伴",
                            "The game session changed. Restart your companion.",
                        )
                    )
                if cfg.game.auth == "offline" and cfg.game.host in (
                    "127.0.0.1",
                    "::1",
                    "localhost",
                ):
                    available = exits.enter_context(
                        skin_session(
                            controller.events.session,
                            world.identity if world else "",
                            cfg.game.port,
                        )
                    )
                    if not available:
                        self.issue = language(
                            "无法保存本机外观会话，请检查配置目录权限。",
                            "Couldn’t save the skin session. Check folder permissions.",
                        )
                cfg._save_key = world.save_key if world else ""
                await controller.start(cfg)
                self.bound_world = world
                self.live_config = cfg
                self._client_endpoint_text = f"游戏面板已启用  ·  本机端口 {port}  ·  按 G 打开"
                self._watcher = asyncio.create_task(self._watch_session(exits.pop_all()))

    async def _watch_session(self, exits: AsyncExitStack) -> None:
        try:
            await self.worker.controller.wait()
        finally:
            try:
                await exits.aclose()
            finally:
                self._client_endpoint_text = "游戏面板尚未启动"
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
                    raise TimeoutError(
                        language("客户端连接仍在关闭。", "The client connection is still closing.")
                    )
                if not watcher.cancelled():
                    watcher.result()

    async def _shutdown(self, construction=None) -> None:
        if construction is not None:
            await asyncio.gather(asyncio.wrap_future(construction), return_exceptions=True)
        if self._probe:
            probe = self._probe
            probe.cancel()
            _, pending = await asyncio.wait({probe}, timeout=12)
            if pending:
                raise TimeoutError(
                    language(
                        "模型连接测试仍在退出。", "The model connection test is still stopping."
                    )
                )
        await self._stop_managed_session()

    async def _restart_managed_session(self, cfg: Settings, world: World | None) -> None:
        await self._stop_managed_session()
        await self._start_managed_session(cfg, world)

    def call(self, operation, *args: Any) -> None:
        if self.command is None and not self.closing:
            self.connect_button.setEnabled(False)
            self.disconnect_button.setEnabled(False)
            self.restart_button.setEnabled(False)
            self.command = self.worker.submit(operation, *args)

    def refresh(self) -> None:
        if self.migration_job and self.migration_job.done():
            if self.migration_job.exception():
                message = language(
                    "导入失败。请检查旧项目中的记忆文件、目录权限和磁盘空间。",
                    "Import failed. Check the project, memory files, permissions and disk space.",
                )
            else:
                count, skipped = self.migration_job.result()
                message = language(
                    "已导入 {} 个文件，跳过已有的 {} 个文件。",
                    "Files imported — {}. Existing files skipped — {}.",
                ).format(count, skipped)
            self.memory_note.setText(message)
            self.migration_job = None
        self.local_models.refresh(bool(self.live_config or self.model_check_future or self.command))
        self.import_button.setEnabled(self.local_models.job is None)
        if self.parent_pid and os.getppid() != self.parent_pid and not self.closing:
            self.close()
        if self.inventory_job and self.inventory_job.done():
            if not self.inventory_job.exception():
                for row in self.inventory_job.result():
                    item = QTreeWidgetItem(
                        self.instances,
                        [row.root.name, row.mc, row.loader or language("无 Fabric", "No Fabric")],
                    )
                    item.setData(0, Qt.ItemDataRole.UserRole, str(row.root))
                    item.setToolTip(0, str(row.game))
            self.inventory_job = None
        if self.update_job and self.update_job.done():
            try:
                message, self.plan = self.update_job.result()
                self._mod_report = message
                self.mod_status.setText(mod_message(message))
            except Exception as exc:
                self._mod_report = f"检查失败：{exc}"
                self.mod_status.setText(mod_message(self._mod_report))
                self.plan = None
            self.update_button.setText(
                language("安装或修复", "Install or repair")
                if self.plan
                else language("重新检查", "Check again")
            )
            self.navigation.button(4).setText(
                language("  客户端 Mod  •", "  Client mod  •")
                if self.plan
                else language("  客户端 Mod", "  Client mod")
            )
            self.update_job = None
        if self.closing is not None:
            if (
                not self.local_models.job
                and not self.migration_job
                and not self.update_job
                and not self.inventory_job
                and self.closing.done()
                and (self.refreshing is None or self.refreshing.done())
            ):
                if error := self.closing.exception():
                    self.issue = str(error)
                    self._render_logs()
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
            try:
                discovered = self.scan.result()
            except Exception:
                discovered = World("读取世界失败，请检查游戏连接设置。", reason="manual")
                self.opening.dismiss()
            if discovered != self.world and self.issue == self.world.message:
                self.issue = ""
            self.world = discovered
            self.scan = None
        if not self.scan and time.monotonic() >= self.next_scan and not self.simulated:
            self.scan = self.worker.submit(discover_world)
            self.next_scan = time.monotonic() + 1
        if self.model_check_future and self.model_check_future.done():
            self.test_model_button.setEnabled(True)
            err = self.model_check_future.exception()
            if err:
                self.test_result_label.setText(
                    language("测试异常：{}", "Test error. {}").format(message_text(str(err)))
                )
            else:
                res: ConnectionCheckResult = self.model_check_future.result()
                prefix = language("通过", "Passed") if res.ok else language("失败", "Failed")
                self.test_result_label.setText(f"[{prefix}] {message_text(res.message)}")
            self.model_check_future = None
        if self.command and self.command.done():
            error = self.command.exception()
            if error:
                self.issue = str(error)
            self.command = None
        if self.refreshing and self.refreshing.done():
            finished, self.refreshing = self.refreshing, None
            try:
                status, logs = finished.result()
            except Exception:
                self.opening.dismiss()
                self.status.setText(language("无法读取伙伴状态", "Companion status unavailable"))
                self.details.setText(
                    language(
                        "请重新打开 MineCompanion，或查看运行日志。",
                        "Reopen MineCompanion or check Logs.",
                    )
                )
            else:
                self.render(status, logs)
                if status.error:
                    self.opening.dismiss()
                elif not self.scan:
                    self.opening.ready()
        if self.refreshing is None:
            controller = self.worker.controller
            self.refreshing = self.worker.submit(
                lambda: (controller.get_status(), controller.get_logs())
            )

    def _latest(self) -> None:
        bar = self.output.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _render_logs(self) -> None:
        kind = self.log_filter.currentData()
        query = self.log_search.text().strip().casefold()
        names = {
            "system": language("系统", "System"),
            "chat": language("对话", "Chat"),
            "error": language("异常", "Error"),
        }
        lines = []
        verbose = self.diagnostics.isChecked()
        for entry in self._logs:
            if kind not in ("", "all", entry.kind) or (not kind and entry.kind == "chat"):
                continue
            stamp = entry.time.split("T")[-1][:8]
            sender = entry.player or names.get(entry.kind, language("系统", "System"))
            body = entry.text if verbose or entry.kind == "chat" else brief(entry.text)
            lines.append(f"{stamp}     {sender}     {body}")
        error = self.issue or self._last_status.error or self.bridge_error
        if error and kind in ("", "all", "error"):
            message = error if verbose else brief(error)
            if not any(message in line for line in lines):
                lines.append(language("启动器", "Launcher") + f"     {message}")
        text = "\n\n".join(line for line in lines if query in line.casefold())
        self.output.setPlaceholderText(
            language("没有匹配的记录。", "No matching entries.")
            if kind or query
            else language(
                "启动伙伴后，重要事件会显示在这里。",
                "Key events will appear here when you start your companion.",
            )
        )
        if text != self.output.toPlainText():
            bar = self.output.verticalScrollBar()
            old = bar.value()
            following = old >= bar.maximum() - 2
            self.output.setPlainText(text)
            bar.setValue(bar.maximum() if following else old)

    def render(self, status, logs, *, translating: bool = False) -> None:
        running = status.lifecycle in {"running", "starting"}
        stopping = status.lifecycle == "stopping"
        idle = not (
            running or stopping or self.command or self.model_check_future or self.migration_job
        )
        if self.memory_import:
            self.memory_import.setEnabled(idle and status.lifecycle == "idle")
        if (
            not translating
            and running
            and self.bound_world
            and self.world != self.bound_world
            and not self.command
        ):
            if discover_world() != self.bound_world:
                self.issue = language(
                    "游戏世界、玩家或局域网端口有变化，请重新启动伙伴。",
                    "The world, player or LAN port changed. Restart your companion.",
                )
                self._on_disconnect_clicked()

        self._last_status = status
        self._sync_world_access()
        if self.workbench and self.workbench.controls:
            idle = False
        error = self.issue or status.error or self.bridge_error
        if self._logs != logs or error != self._log_error:
            self._logs = list(logs)
            self._log_error = error
            self._render_logs()
        self.client_info_label.setText(message_text(self._client_endpoint_text))
        mod_idle = bool(idle and not self.update_job and not self.simulated)
        self.update_button.setEnabled(mod_idle)
        self.pick_instance.setEnabled(mod_idle)
        self.instances.setEnabled(mod_idle)
        self.test_model_button.setEnabled(idle and not self.simulated and self.config is None)
        self.cancel_button.setEnabled(status.lifecycle == "running" and not self.command)
        self.restart_button.setVisible(
            self._dirty_while_running and self.tabs.currentIndex() not in (2, 5, 6)
        )
        self.restart_button.setEnabled(
            self.config is None and self._dirty_while_running and running and not self.command
        )

        profile = self._collect_profile()
        world = self.world
        cfg = self.live_config if running and self.live_config else self.config
        name = profile.model
        if cfg:
            name = (
                model_name(str(cfg.model.model_path))
                if cfg.provider == "local"
                else cfg.model.model
            )
            world = self.bound_world or World(
                f"{cfg.game.host}:{cfg.game.port}", cfg.game.owner_username
            )
        elif profile.manual:
            world = World(f"{profile.mc_host}:{profile.mc_port}", profile.owner_username)
        if profile.provider == "local" and not cfg:
            name = model_name(profile.gguf_path)
            paths = (profile.gguf_path, profile.llama_server_path)
            if not translating and (
                paths != self.model_paths or time.monotonic() >= getattr(self, "_recheck", 0)
            ):
                self._recheck = time.monotonic() + 1
                self.model_paths = paths
                self.local_files_ok = self._model_ready(profile)

        view = overview(
            status,
            world,
            profile,
            files_ok=self.local_files_ok,
            preset=bool(cfg),
            issue=self.issue,
            bridge_error=self.bridge_error,
        )
        if view.page == 2 and not self.simulated:
            view = replace(
                view,
                title=language("选择模型", "Choose a model"),
                hint=language(
                    "下载推荐模型、导入已有文件，或选择在线服务。也可稍后设置。",
                    "Download a model, import a GGUF or use an online provider. Set up anytime.",
                ),
                fix=language("配置模型", "Model settings"),
            )
        # The queued code can arrive after the worker took this frame's snapshot.
        # Clear it only when the live login prompt has ended.
        if (
            not self.sign_in.isHidden()
            and self.worker.controller.get_status().auth != "device_login"
        ):
            self.sign_in.clear()
            self.sign_in.hide()
        self.status.setText(view.title)
        self.details.setText(view.hint)
        self.resolution = view.page
        self.resolve.setVisible(bool(view.fix))
        self.resolve.setText("  " + view.fix)
        self.connect_button.setVisible(not running and not stopping and not view.fix)
        ready = profile.manual or world.port or cfg or self.simulated
        installing = self.update_job is not None and self.plan is not None
        self.connect_button.setEnabled(bool(idle and ready and not installing and not view.fix))
        if self.workbench and self.workbench.controls:
            self.details.setText(
                language(
                    "建筑任务正在使用游戏连接。请等待完成或在创造建筑页暂停。",
                    "Wait for the building task to finish, or pause it in Architect.",
                )
            )

        self.connect_button.setText(
            language("  重新启动", "  Restart")
            if status.lifecycle == "error"
            else language("  启动伙伴", "  Start companion")
        )
        self.disconnect_button.setVisible(running or stopping)
        self.disconnect_button.setEnabled(running and not self.command)
        self.disconnect_button.setText(
            language("  取消启动", "  Cancel startup")
            if status.lifecycle == "starting"
            else language("  停止伙伴", "  Stop companion")
        )
        model = {
            "loading": language("加载中", "Loading"),
            "ready": language("就绪", "Ready"),
            "configured": language("已配置", "Configured"),
            "error": language("异常", "Error"),
        }.get(status.model, language("已配置", "Configured"))
        if not cfg and profile.provider == "local" and not self.local_files_ok:
            model = language("待配置", "Setup needed")
        self.model_title.setText(language("模型 · {}", "Model · {}").format(model))
        self.model_dot.setVisible(
            status.model not in {"loading", "error"}
            and bool(cfg or profile.provider != "local" or self.local_files_ok)
        )
        self.game_dot.setVisible(
            bool(status.game and status.game.connected) if running else bool(world.port)
        )
        self.log_summary.setText(view.title)
        owner = world.player
        if self.simulated:
            owner = status.game.username if status.game else ""
        for control, value, tip in (
            (self.model_info, name or language("未设置", "Not set"), name),
            (self.connection, view.game, world_message(world)),
            (self.player, owner or language("等待识别", "Not detected yet"), owner),
        ):
            control.setToolTip(tip or "")
            control.setText(
                control.fontMetrics().elidedText(value, Qt.TextElideMode.ElideMiddle, 230)
            )
        if profile.manual:
            guide = language(
                "手动连接会使用下方地址和玩家名。取消勾选即可恢复自动发现。",
                "Enter the server address and username. Uncheck for automatic discovery.",
            )
        elif self.world.port:
            guide = language(
                "已自动发现 {} 的世界，{}。", "Detected the world hosted by {} · {}."
            ).format(self.world.player, world_message(self.world))
        else:
            guide = language(
                "启动安装了 MineCompanion Mod 的 Minecraft 26.1，进入单人世界。"
                "按 Esc 选择「对局域网开放」，确认后会自动读取端口和玩家名。",
                "Start Minecraft 26.1 with the MineCompanion mod and enter a "
                "single-player world. Press Esc and select Open to LAN. Once you confirm, "
                "the port and your username will be detected automatically.",
            )
        self.connection_note.setText(guide)

    def closeEvent(self, event) -> None:
        if self.closed:
            event.accept()
            return
        event.ignore()
        if self.closing is None:
            self.setEnabled(False)
            self.local_models.shutdown()
            construction = self.workbench.shutdown() if self.workbench else None
            self.closing = self.worker.submit(self._shutdown, construction)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true")
    mode.add_argument("--config", type=Path, help="Start a real session from a settings file")
    parser.add_argument(
        "--edition", choices=("full", "lite"), default="desktop", help=argparse.SUPPRESS
    )
    args = parser.parse_args()
    if not frozen():
        load_dotenv(ROOT / ".env")
    config = load_settings(args.edition, args.config, {}) if args.config else None
    app = QApplication(sys.argv[:1])
    app.setApplicationName("MineCompanion")
    bundle_icon = None if frozen() else os.getenv("MINECOMPANION_ICON")
    app.setWindowIcon(
        QIcon(bundle_icon) if bundle_icon else QIcon(QPixmap.fromImage(render_icon(256)))
    )
    if not args.mock:
        home = home_config_dir()
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = QLockFile(str(home / "launcher.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            print(
                language(
                    "启动器已运行或无法锁定配置目录。",
                    "Launcher already running or configuration folder locked.",
                ),
                file=sys.stderr,
            )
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
