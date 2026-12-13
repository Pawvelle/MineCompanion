"""Unit tests for the PySide6 MineCompanion Launcher, profiles, and secret storage."""

from __future__ import annotations

import os
from time import monotonic

import pytest

from companion.providers import ConnectionCheckResult
from desktop.profiles import LauncherProfile, build_settings, load_profile, save_profile
from desktop.secrets import delete_api_key, load_api_key, store_api_key, temporary_memory_secrets


def test_launcher_profile_persistence_and_keychain_isolation(monkeypatch, tmp_path):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path / "mc_home"))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")

    with temporary_memory_secrets():
        profile = LauncherProfile(
            provider="openai",
            model="gpt-4.1-mini",
            base_url="https://api.openai.com/v1",
            cognitive_mode="advanced",
            mc_port=54321,
            auth="offline",
            owner_username="Pawvelle",
            bot_username="CompanionV3",
            native_chat=False,
        )
        saved = save_profile(profile)
        raw_text = saved.read_text(encoding="utf-8")
        assert "sk-top-secret" not in raw_text
        assert "api_key" not in raw_text

        assert store_api_key("openai", "sk-top-secret") is True
        assert load_api_key("openai") == "sk-top-secret"
        assert "sk-top-secret" not in saved.read_text(encoding="utf-8")

        reloaded = load_profile()
        assert reloaded == profile
        settings = build_settings(reloaded, api_key_value=load_api_key("openai"))
        assert settings.provider == "openai"
        assert settings.game.port == 54321
        assert settings.agent.cognitive_mode == "advanced"
        assert settings.agent.native_chat is False

        delete_api_key("openai")
        assert load_api_key("openai") == ""


def test_launcher_ui_provider_switching_probe_and_dirty_restart_prompt(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen"))
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path / "mc_home"))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from companion.controller import ApplicationController
    from desktop.app import Window

    async def fake_check(config, *, api_key_override=None, timeout=15.0):
        return ConnectionCheckResult(
            ok=True,
            provider="deepseek",
            model=config.model.model or "deepseek-chat",
            latency_ms=42,
            supports_json_schema=True,
            message="模拟连接测试成功",
        )

    monkeypatch.setattr("desktop.app.check_model_connection", fake_check)

    app = qt.QApplication.instance() or qt.QApplication([])
    controller = ApplicationController()
    window = Window(controller)
    window.show()

    def await_ui(predicate):
        deadline = monotonic() + 4
        while not predicate() and monotonic() < deadline:
            app.processEvents()
            QTest.qWait(20)
        assert predicate()

    try:
        with temporary_memory_secrets():
            ds_idx = window.provider_combo.findData("deepseek")
            assert ds_idx >= 0
            window.provider_combo.setCurrentIndex(ds_idx)
            assert window.model_edit.text() == "deepseek-v4-flash"
            assert window.base_url_edit.text() == "https://api.deepseek.com/v1"
            assert window.cognitive_combo.currentData() == "advanced"

            window.api_key_edit.setText("sk-ds-demo")
            window.test_model_button.click()
            await_ui(lambda: "模拟连接测试成功" in window.test_result_label.text())

            saved_json = (tmp_path / "mc_home" / "launcher-config.json").read_text(encoding="utf-8")
            assert "sk-ds-demo" not in saved_json
            assert load_api_key("deepseek") == "sk-ds-demo"

            # Simulate running session config edit -> prompts for safe restart.
            controller.update(lifecycle="running")
            window.max_steps_spin.setValue(20)
            window.render(controller.get_status(), [])
            assert window.dirty_banner.isVisible()
            assert window.restart_button.isEnabled()
    finally:
        controller.update(lifecycle="idle")
        window.close()
        await_ui(lambda: window.closed and not window.worker.thread.is_alive())


def test_reject_url_credentials_before_persisting(tmp_path):
    target = tmp_path / "profile.json"
    with pytest.raises(ValueError):
        save_profile(LauncherProfile(base_url="https://example.org/v1?key=private"), target)
    assert not target.exists()


def test_launcher_releases_failed_session_and_rotates_credentials(tmp_path, monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager

    qt = pytest.importorskip("PySide6.QtWidgets")
    from companion.client_discovery import active_client_path
    from companion.controller import ApplicationController
    from desktop.app import Window

    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    app = qt.QApplication.instance() or qt.QApplication([])
    controller = ApplicationController()
    gate = asyncio.Event()

    @asynccontextmanager
    async def failing_session(*args):
        await asyncio.wait_for(gate.wait(), 3)
        raise ValueError("simulated disconnect")
        yield

    monkeypatch.setattr(controller, "_session", failing_session)
    window = Window(controller)
    cfg = build_settings(LauncherProfile(owner_username="Player"))

    async def exercise():
        await window._start_managed_session(cfg)
        session = controller.events.session
        assert active_client_path().is_file()
        with pytest.raises(ValueError):
            await window._start_managed_session(cfg)
        assert active_client_path().is_file()
        gate.set()
        await asyncio.wait_for(window._watcher, 3)
        assert not active_client_path().exists()
        gate.clear()
        await window._start_managed_session(cfg)
        assert controller.events.session != session
        await window._stop_managed_session()
        assert not active_client_path().exists()

    try:
        window.worker.submit(exercise).result(timeout=8)
    finally:
        window.close()
        deadline = monotonic() + 4
        while window.worker.thread.is_alive() and monotonic() < deadline:
            app.processEvents()
            window.worker.thread.join(0.02)
        assert not window.worker.thread.is_alive()
