"""Tests for zero-config ~/.minecompanion/active-client.json discovery."""

from __future__ import annotations

import json
import stat

from companion.client_discovery import (
    active_client_path,
    active_client_pointer,
    clear_active_client,
    write_active_client,
)


def test_active_client_pointer_writes_permissions_and_clears_matching_session(
    monkeypatch, tmp_path
):
    home = tmp_path / "mc_home"
    monkeypatch.setenv("MINECOMPANION_HOME", str(home))

    with active_client_pointer(
        port=62345,
        token="tok-demo-secret",
        session="sess-alpha",
        bot_username="CompanionBot",
        owner_username="Pawvelle",
        provider="local",
        model="minecompanion-local",
    ) as path:
        assert path == active_client_path()
        assert path.is_file()
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode == 0o600
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["host"] == "127.0.0.1"
        assert payload["port"] == 62345
        assert payload["token"] == "tok-demo-secret"
        assert payload["session"] == "sess-alpha"
        assert payload["bot_username"] == "CompanionBot"
        assert "api_key" not in payload

        # Clearing a different session must NOT remove the current active pointer.
        assert clear_active_client("sess-stale") is False
        assert path.is_file()

    assert not path.exists()


def test_write_active_client_replaces_existing_file(monkeypatch, tmp_path):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path / "mc_home"))
    p1 = write_active_client(port=50001, token="t1", session="s1")
    p2 = write_active_client(port=50002, token="t2", session="s2")
    assert p1 == p2
    data = json.loads(p2.read_text(encoding="utf-8"))
    assert data["port"] == 50002
    assert data["session"] == "s2"
