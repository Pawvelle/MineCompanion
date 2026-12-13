"""Secure API key storage using the OS Keychain with safe headless fallback."""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from typing import Any

SERVICE_NAME = "MineCompanion"
_MEMORY_FALLBACK: dict[str, str] = {}


def _account_name(provider: str) -> str:
    return f"api_key:{provider}"


def _keyring_backend() -> Any | None:
    if os.environ.get("MINECOMPANION_NO_KEYRING") == "1":
        return None
    try:
        if sys.platform == "win32":
            from keyring.backends.Windows import WinVaultKeyring

            if WinVaultKeyring.priority <= 0:
                return None
            vault = WinVaultKeyring()
            vault.persist = "local machine"
            return vault
        if sys.platform == "darwin":
            from keyring.backends.macOS import Keyring

            return Keyring()
    except (ImportError, OSError, RuntimeError):
        return None
    return None


def store_api_key(provider: str, value: str) -> bool:
    """Persist an API key to the system Keychain (or memory fallback in test mode).

    Returns True when saved (or cleared), False if OS Keychain failed and fallback was used.
    """
    account = _account_name(provider)
    cleaned = value.strip()
    backend = _keyring_backend()
    if backend is None:
        if cleaned:
            _MEMORY_FALLBACK[account] = cleaned
        else:
            _MEMORY_FALLBACK.pop(account, None)
        return os.environ.get("MINECOMPANION_NO_KEYRING") == "1"
    try:
        if cleaned:
            backend.set_password(SERVICE_NAME, account, cleaned)
        else:
            existing = backend.get_password(SERVICE_NAME, account)
            if existing is not None:
                backend.delete_password(SERVICE_NAME, account)
        _MEMORY_FALLBACK.pop(account, None)
        return True
    except Exception:
        _MEMORY_FALLBACK[account] = cleaned
        return False


def load_api_key(provider: str) -> str:
    """Load a stored API key for the selected provider without exposing it to logs."""
    account = _account_name(provider)
    if account in _MEMORY_FALLBACK:
        return _MEMORY_FALLBACK[account]
    backend = _keyring_backend()
    if backend is not None:
        try:
            stored = backend.get_password(SERVICE_NAME, account)
            if stored:
                return stored
        except Exception:
            pass
    return _MEMORY_FALLBACK.get(account, "")


def delete_api_key(provider: str) -> None:
    account = _account_name(provider)
    _MEMORY_FALLBACK.pop(account, None)
    backend = _keyring_backend()
    if backend is not None:
        try:
            if backend.get_password(SERVICE_NAME, account) is not None:
                backend.delete_password(SERVICE_NAME, account)
        except Exception:
            pass


@contextmanager
def temporary_memory_secrets():
    """Helper context manager clearing volatile test keys after a test."""
    _MEMORY_FALLBACK.clear()
    try:
        yield
    finally:
        _MEMORY_FALLBACK.clear()
