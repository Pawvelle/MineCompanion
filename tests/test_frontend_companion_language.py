"""Native launcher language changes with a mock controller and temporary app data."""

from time import monotonic

import pytest

from companion.controller import ControllerStatus, LogEntry

pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture
def launcher(tmp_path, monkeypatch):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from companion.mock_controller import MockController
    from desktop import i18n
    from desktop.app import Window

    app = QApplication.instance() or QApplication([])
    original = "en" if i18n.is_english() else "zh"
    window = Window(MockController())
    try:
        window.resize(750, 510)
        window.show()
        window.navigation.button(7).click()
        app.processEvents()
        yield window
    finally:
        window.close()
        end = monotonic() + 5
        while not window.closed and monotonic() < end:
            QTest.qWait(20)
        i18n.set_language(original)
        assert window.closed


def test_language_round_trip_preserves_form_and_connection(launcher, tmp_path):
    from desktop import i18n
    from desktop.discovery import World, world_message

    w = launcher
    w.provider_combo.setCurrentIndex(w.provider_combo.findData("openai"))
    w.model_edit.setText("游戏连接")
    w.persona_style_edit.setText("Settings")
    w.api_key_edit.setText("Mock mode")
    w.manual.setChecked(True)
    before = w._collect_profile()
    beacon = World("请按 Esc → 对局域网开放", "Alex", identity="test", reason="lan")
    w.world = beacon
    session = w.worker
    assert w.language_combo.currentData() == "zh"
    w.language_combo.setCurrentIndex(w.language_combo.findData("en"))
    assert w.language_combo.currentText() == "English"
    assert w.settings_title.text() == "Appearance"
    assert "Companion" in w.modes.button(0).text()
    assert w.modes.button(9).text().strip() == "Architect"
    assert w.connect_button.text().strip() == "Start companion"
    assert w.theme_combo.itemText(w.theme_combo.findData("system")) == "Match system"
    assert w.model_form.labelForField(w.model_edit).text() == "Model name"
    assert w.model_edit.text() == "游戏连接"
    assert w.persona_style_edit.text() == "Settings"
    assert w.api_key_edit.text() == "Mock mode"
    assert w._collect_profile() == before and w.worker is session
    assert not w.command and not w.model_check_future
    assert w.world is beacon and "Open to LAN" in world_message(w.world)
    assert not (tmp_path / "launcher-config.json").exists()
    assert not (tmp_path / "appearance.json").exists()
    i18n.set_language("zh")
    assert i18n.load_language() == "en"
    w.language_combo.setCurrentIndex(w.language_combo.findData("zh"))
    assert w.settings_title.text() == "界面设置"
    assert w.modes.button(9).text().strip() == "创造建筑"
    assert w.connect_button.text().strip() == "启动伙伴"
    assert w.model_form.labelForField(w.model_edit).text() == "模型名称"
    assert w._collect_profile() == before
    assert w.world is beacon and world_message(w.world) == beacon.message
    assert i18n.load_language() == "zh"


def test_language_failure_keeps_current_ui(launcher, monkeypatch):
    from desktop import i18n

    def fail(_):
        raise OSError("Mock read-only folder")

    monkeypatch.setattr(i18n, "save_language", fail)
    launcher.language_combo.setCurrentIndex(1)
    assert not i18n.is_english()
    assert launcher.language_combo.currentData() == "zh"
    assert "无法保存" in launcher.visual_note.text()


def test_localize_system_events_without_translating_player_data(launcher):
    from desktop.launch_view import message_text
    from desktop.prism import mod_message

    w = launcher
    w.language_combo.setCurrentIndex(1)
    w.navigation.button(1).click()
    w.log_filter.setCurrentIndex(w.log_filter.findData("all"))
    source = "已连接世界。"
    w.render(
        ControllerStatus(simulated=True, lifecycle="idle"),
        [
            LogEntry("2026-01-01T00:00:00", "system", source),
            LogEntry("2026-01-01T00:00:01", "chat", source, "Alex"),
        ],
    )
    assert w.output.toPlainText().count(source) == 1
    assert "Connected to the world." in w.output.toPlainText()
    w.diagnostics.click()
    assert w.output.toPlainText().count(source) == 2
    assert message_text("Gemini 模型返回 HTTP 408") == "Gemini HTTP 408"
    assert message_text("连接成功（自定义，耗时 12ms）。") == "Connected to 自定义 in 12 ms."
    assert mod_message("个人存档 · 已校验") == "个人存档 · Verified"
    assert "个人.jar" in mod_message("无法安装：无法确认 JAR 身份，已保留 个人.jar")
