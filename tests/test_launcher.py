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


@pytest.mark.parametrize("memory", [True, False], ids=["memory", "mock-keyring"])
def test_keys_are_scoped_to_normalized_provider_endpoint(monkeypatch, memory):
    from desktop import secrets

    class MockKeyring:
        def get_password(self, service, account):
            assert account != "api_key:openai"
            return vault.get(account)

        def set_password(self, service, account, value):
            vault[account] = value

        def delete_password(self, service, account):
            del vault[account]

    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setattr(secrets, "_keyring_backend", lambda: None if memory else MockKeyring())
    with temporary_memory_secrets():
        vault = secrets._MEMORY_FALLBACK if memory else {}
        vault["api_key:openai"] = "mock-legacy-unknown-destination"
        url = "https://custom.example.invalid/Team/v1"
        assert not load_api_key("openai")
        assert not load_api_key("openai", url)
        assert store_api_key("openai", "mock-default")
        assert store_api_key("openai", "mock-custom", url)
        assert load_api_key("openai", "https://CUSTOM.example.invalid:443/Team/v1/") == (
            "mock-custom"
        )
        assert load_api_key("openai", "https://api.openai.com/v1/") == "mock-default"
        assert not load_api_key("openai_compatible", url)
        assert not load_api_key("openai", url.lower())
        assert not load_api_key("openai", url.replace(".invalid", ".invalid:8443"))
        for invalid in ("", "https://", "http://example.invalid/", url + "?key=value"):
            assert not load_api_key("openai", invalid)
            assert not store_api_key("openai", "mock-rejected", invalid)
        delete_api_key("openai", url)
        assert not load_api_key("openai", url)
        assert load_api_key("openai") == "mock-default"
        assert vault["api_key:openai"] == "mock-legacy-unknown-destination"


def test_launcher_switching_addresses_never_reuses_another_servers_key(monkeypatch, tmp_path):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from companion.mock_controller import MockController
    from desktop.app import Window

    app = qt.QApplication.instance() or qt.QApplication([])
    custom = "https://custom.example.invalid/v1"
    with temporary_memory_secrets():
        window = Window(MockController())
        try:
            combo, url, key = window.provider_combo, window.base_url_edit, window.api_key_edit
            combo.setCurrentIndex(combo.findData("openai"))
            url.setText(custom)
            key.setText("mock-custom")
            assert window._save_current_profile()
            saved = load_profile()
            assert saved.base_url == custom
            combo.setCurrentIndex(combo.findData("local"))
            combo.setCurrentIndex(combo.findData("openai"))
            assert url.text() == "https://api.openai.com/v1"
            assert not key.text() and not window.saved_key
            key.setText("mock-default")
            assert window._save_current_profile()
            window._apply_profile_to_form(saved)
            assert key.text() == "mock-custom"

            window.show()
            window._navigate(2)
            url.setFocus()
            app.processEvents()
            url.setText(custom + "/")
            assert key.text() == "mock-custom"
            url.setText("https://other.example.invalid/v1")
            assert not key.text() and not key.isUndoAvailable()
            key.setText("mock-unsaved")
            url.setText("https://api.openai.com/v1")
            assert "mock-unsaved" != key.text()
            url.editingFinished.emit()
            assert key.text() == "mock-default"
            key.clear()
            assert window._save_current_profile()
            assert not load_api_key("openai")
            assert load_api_key("openai", custom) == "mock-custom"
            url.clear()
            key.setText("mock-invalid")
            assert window._save_current_profile() is None
            assert "mock-" not in (tmp_path / "launcher-config.json").read_text()
        finally:
            window.close()
            deadline = monotonic() + 4
            while not window.closed and monotonic() < deadline:
                QTest.qWait(20)
            assert window.closed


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


@pytest.mark.parametrize("unavailable", [True, False], ids=["offline-vault", "locked-vault"])
def test_failed_key_removal_suppresses_old_key_until_retry(monkeypatch, unavailable):
    """A Mock vault becomes available again later in the same session."""
    from desktop import secrets

    class MockVault:
        key = "mock-original"
        locked = True

        def get_password(self, service, account):
            return self.key

        def delete_password(self, service, account):
            if self.locked:
                raise OSError("mock vault locked")
            self.key = None

    backend = MockVault()
    url = "https://api.openai.com/v1"
    monkeypatch.delenv("MINECOMPANION_NO_KEYRING", raising=False)
    monkeypatch.setattr(secrets, "_keyring_backend", lambda: None if unavailable else backend)
    with temporary_memory_secrets():
        if unavailable:
            assert not store_api_key("openai", "", url)
        else:
            delete_api_key("openai", url)
        assert backend.key == "mock-original"
        monkeypatch.setattr(secrets, "_keyring_backend", lambda: backend)
        backend.locked = False
        assert not load_api_key("openai", url)
        assert secrets.pending_api_key("openai", url)
        assert store_api_key("openai", "", url)
        assert not secrets.pending_api_key("openai", url)
        assert backend.key is None


def test_profile_sanitizes_invalid_paths_and_out_of_range_fields(tmp_path):
    import json

    path = tmp_path / "profile.json"
    data = dict(
        max_steps=2**70,
        eat_threshold=float("inf"),
        model_directory="\x00",
        gguf_path=(
            "bad\x00name" if os.name == "nt" else "~nonexistent-minecompanion-test-home/model.gguf"
        ),
        owner_username="Example",
        llama_server_path="bad\x00name",
    )
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = load_profile(path)
    assert loaded.max_steps == 28 and loaded.eat_threshold == 12.0
    assert not loaded.model_directory and not loaded.llama_server_path
    assert loaded.gguf_path == LauncherProfile().gguf_path
    assert loaded.owner_username == "Example"
    assert path.read_text(encoding="utf-8") == json.dumps(data)
    path.write_text("[" * 5000 + "]" * 5000, encoding="utf-8")
    assert load_profile(path) == LauncherProfile()


def test_launcher_retries_failed_credential_clear_after_provider_switch(monkeypatch, tmp_path):
    """No live keyring. Simulate a temporary outage during an explicit credential clear."""
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from companion.mock_controller import MockController
    from desktop import secrets
    from desktop.app import Window

    class MockVault:
        key = "mock-original"

        def get_password(self, service, account):
            return self.key

        def delete_password(self, service, account):
            self.key = None

    backend = MockVault()
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.delenv("MINECOMPANION_NO_KEYRING", raising=False)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(secrets, "_keyring_backend", lambda: backend)
    app = qt.QApplication.instance() or qt.QApplication([])
    with temporary_memory_secrets():
        window = Window(MockController())
        try:
            combo = window.provider_combo
            combo.setCurrentIndex(combo.findData("openai"))
            assert window.api_key_edit.text() == "mock-original"
            monkeypatch.setattr(secrets, "_keyring_backend", lambda: None)
            window.api_key_edit.clear()
            window._save_settings()
            assert "钥匙串" in window.statusBar().currentMessage()
            combo.setCurrentIndex(combo.findData("local"))
            combo.setCurrentIndex(combo.findData("openai"))
            assert not window.api_key_edit.text()
            window._save_settings()
            assert "钥匙串" in window.statusBar().currentMessage()
            monkeypatch.setattr(secrets, "_keyring_backend", lambda: backend)
            window._save_settings()
            assert backend.key is None
            assert "配置已保存" in window.statusBar().currentMessage()
            assert "mock-original" not in (tmp_path / "launcher-config.json").read_text()
        finally:
            window.close()
            deadline = monotonic() + 5
            while not window.closed and monotonic() < deadline:
                app.processEvents()
                QTest.qWait(20)
            assert window.closed
