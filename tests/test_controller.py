import asyncio
from contextlib import asynccontextmanager

import pytest

from companion.config import load_settings
from companion.controller import ApplicationController
from companion.mock import MockBridge, MockModel
from companion.mock_controller import MockController

OVERRIDES = {"game": {"port": 25565, "owner_username": "Steve"}}


async def test_real_controller_lifecycle_uses_only_selected_provider(monkeypatch, tmp_path):
    calls = []
    game = MockBridge()

    @asynccontextmanager
    async def provider(config):
        calls.append(config.provider)
        try:
            yield MockModel()
        finally:
            calls.append("model closed")

    @asynccontextmanager
    async def open_bridge(settings, key_env, *, on_device_login):
        calls.append(settings.port)
        on_device_login()
        try:
            yield game
        finally:
            calls.append("bridge closed")

    async def wait_game(game, timeout):
        assert game.snapshot.connected

    monkeypatch.setattr("companion.controller.model_provider", provider)
    monkeypatch.setattr("companion.controller.bridge", open_bridge)
    monkeypatch.setattr("companion.controller.wait_game", wait_game)
    config = load_settings(
        "lite", None, {**OVERRIDES, "provider": "api", "memory_path": str(tmp_path / "memory.json")}
    )
    controller = ApplicationController()
    try:
        await controller.start(config)
        status = await controller.wait_until_ready()
        assert status.lifecycle == "running"
        assert status.model == "configured" and status.game.connected
        assert any("设备登录" in entry.text for entry in controller.get_logs())
        with pytest.raises(ValueError, match="已在"):
            await controller.start(config)
    finally:
        await controller.stop_agent()
    assert "device login" not in repr(controller.get_status())
    assert calls == ["api", 25565, "bridge closed", "model closed"]
    assert controller.get_status().lifecycle == "idle"


async def test_controller_error_is_reported_without_secret(monkeypatch):
    @asynccontextmanager
    async def provider(config):
        raise ValueError("invalid local-secret")
        yield

    monkeypatch.setattr("companion.controller.model_provider", provider)
    config = load_settings("full", None, {**OVERRIDES, "model": {"api_key": "local-secret"}})
    controller = ApplicationController()
    await controller.start(config)
    status = await controller.wait_until_ready()
    assert status.lifecycle == "error"
    assert "local-secret" not in str(status.error) + repr(controller.get_logs())
    assert (await controller.wait()).lifecycle == "error"


async def test_mock_controller_shows_mock_inventory_task_and_logs():
    controller = MockController()
    await controller.start()
    try:
        initial = await controller.wait_until_ready()
        assert initial.simulated and initial.game.health == 20
        assert controller.get_inventory() == [{"name": "oak_log", "count": 3}]
        assert "navigate_to" in {skill["name"] for skill in controller.get_skills()}
        async with asyncio.timeout(2):
            while not controller.get_status().game.action:
                await asyncio.sleep(0.02)
        assert (await controller.cancel_task()).status == "cancelled"
        assert any(entry.kind == "chat" for entry in controller.get_logs())
    finally:
        await controller.stop_agent()
    assert controller.get_status().simulated and controller.get_status().game is None
