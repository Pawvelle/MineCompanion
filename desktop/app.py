"""Minimal handover window for building the full PySide6 presentation layer."""

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from companion.config import ROOT, Settings, load_settings
from companion.controller import ApplicationController
from companion.mock_controller import MockController

from .worker import ControllerWorker


class Window(QMainWindow):
    def __init__(self, controller: ApplicationController, config: Settings | None = None):
        super().__init__()
        self.worker = ControllerWorker(controller)
        self.config = config
        self.refreshing = None
        self.command = None
        self.closing = None
        self.closed = False
        self.setWindowTitle("MineCompanion")
        self.resize(660, 430)

        root = QWidget()
        root.setObjectName("content")
        self.setCentralWidget(root)
        column = QVBoxLayout(root)
        column.setContentsMargins(24, 22, 24, 22)
        column.setSpacing(12)
        mode = QLabel(
            "模拟模式 · 本地开发" if controller.get_status().simulated else "Minecraft 实时会话"
        )
        mode.setObjectName("mode")
        column.addWidget(mode)
        self.status = QLabel("未连接")
        self.status.setWordWrap(True)
        self.status.setObjectName("status")
        column.addWidget(self.status)
        self.details = QLabel("等待启动")
        self.details.setWordWrap(True)
        column.addWidget(self.details)
        row = QHBoxLayout()
        self.connect_button = QPushButton("连接")
        self.disconnect_button = QPushButton("断开")
        self.cancel_button = QPushButton("停止任务")
        controller_ref = self.worker.controller
        self.connect_button.clicked.connect(lambda: self.call(controller_ref.start, self.config))
        self.disconnect_button.clicked.connect(lambda: self.call(controller_ref.stop_agent))
        self.cancel_button.clicked.connect(lambda: self.call(controller_ref.cancel_task))
        for button in (self.connect_button, self.disconnect_button, self.cancel_button):
            row.addWidget(button)
        column.addLayout(row)
        self.output = QPlainTextEdit(readOnly=True)
        self.output.setPlaceholderText("聊天与运行日志")
        column.addWidget(self.output, stretch=1)
        self.setStyleSheet("""
            QWidget#content { background: #141a20; color: #edf3f5; }
            QLabel { color: #d2dde0; font-size: 14px; }
            QLabel#mode { color: #87d3b5; font-size: 16px; font-weight: 600; }
            QLabel#status { color: #edf3f5; font-size: 21px; font-weight: 700; }
            QPushButton { color: #eef8f6; background: #254037; padding: 10px 14px;
                          border: 1px solid #426057; border-radius: 7px; }
            QPushButton:disabled { color: #84958f; background: #222b2a; }
            QPlainTextEdit { color: #edf3f5; background: #1d252c; border: 1px solid #344550;
                             border-radius: 8px; padding: 10px; }
        """)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(150)
        self.render(controller.get_status(), [])

    def call(self, operation, *args) -> None:
        if self.command is None or self.command.done():
            self.command = self.worker.submit(operation, *args)

    def refresh(self) -> None:
        if self.closing is not None:
            if self.closing.done() and (self.refreshing is None or self.refreshing.done()):
                self.timer.stop()
                self.worker.close()
                self.closed = True
                self.close()
            return
        if self.command and self.command.done():
            error = self.command.exception()
            if error:
                self.output.appendPlainText(str(error))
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
        self.status.setText(status.error or names[status.lifecycle])
        self.connect_button.setEnabled(status.lifecycle in {"idle", "error"})
        self.disconnect_button.setEnabled(status.lifecycle in {"running", "starting"})
        self.cancel_button.setEnabled(status.lifecycle == "running")
        model = {
            "idle": "空闲",
            "loading": "加载中",
            "configured": "已配置",
            "ready": "就绪",
            "error": "错误",
        }[status.model]
        game = status.game
        if game:
            action = game.action.name if game.action else "空闲"
            connection = "游戏已连接" if game.connected else "等待游戏重连"
            self.details.setText(
                f"{game.username} · {connection} · 生命 {game.health} · 饥饿 {game.food}"
                f" · 模型 {model} · 任务 {action}"
            )
        else:
            login = " · 请在启动终端完成设备登录" if status.auth == "device_login" else ""
            self.details.setText(f"模型 {model}{login}")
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
            self.closing = self.worker.submit(self.worker.controller.stop_agent)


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
    window = Window(ApplicationController() if config else MockController(), config)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
