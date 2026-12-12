"""Zero-config local client discovery file (~/.minecompanion/active-client.json)."""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path


def discovery_home() -> Path:
    override = os.environ.get("MINECOMPANION_HOME")
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".minecompanion").resolve()


def active_client_path() -> Path:
    return discovery_home() / "active-client.json"


def write_active_client(
    *,
    host: str = "127.0.0.1",
    port: int,
    token: str,
    session: str,
    bot_username: str = "",
    owner_username: str = "",
    provider: str = "",
    model: str = "",
) -> Path:
    """Atomically write the active loopback endpoint descriptor with 0600 permissions."""
    target = active_client_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(target.parent, 0o700)
    except OSError:
        pass
    payload = {
        "host": host,
        "port": int(port),
        "token": token,
        "session": session,
        "pid": os.getpid(),
        "bot_username": bot_username,
        "owner_username": owner_username,
        "provider": provider,
        "model": model,
        "updated_at": round(time.time(), 3),
    }
    tmp = target.with_name(f".active-client-{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(tmp, target)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target


def clear_active_client(session: str) -> bool:
    """Remove active-client.json only if its session ID matches the exiting session."""
    target = active_client_path()
    if not target.is_file():
        return False
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if isinstance(data, dict) and data.get("session") == session:
        target.unlink(missing_ok=True)
        return True
    return False


@contextmanager
def active_client_pointer(
    *,
    port: int,
    token: str,
    session: str,
    bot_username: str = "",
    owner_username: str = "",
    provider: str = "",
    model: str = "",
):
    path = write_active_client(
        port=port,
        token=token,
        session=session,
        bot_username=bot_username,
        owner_username=owner_username,
        provider=provider,
        model=model,
    )
    try:
        yield path
    finally:
        clear_active_client(session)
