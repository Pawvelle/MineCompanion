"""Secure API key storage using the OS Keychain with safe headless fallback."""

from __future__ import annotations

import hashlib
import os
import sys
from contextlib import contextmanager
from typing import Any

from companion.providers import PROVIDER_PRESETS, validate_base_url

SERVICE_NAME = "MineCompanion"
_MEMORY_FALLBACK: dict[str, str] = {}


def key_account(provider: str, base_url: str | None = None) -> str | None:
    """Bind keys to the same normalized service root the HTTP client uses.

    Older provider-only entries could belong to *any* server. Leave them untouched
    and require re-entry. Callers omitting a URL use the provider's preset only.
    """
    if provider == "local":
        return None
    if base_url is None:
        preset = PROVIDER_PRESETS.get(provider)
        if preset is None:
            # Preserve private, non-provider keyring namespaces.
            return f"api_key:v2:private:{provider}"
        base_url = preset.default_base_url
    try:
        url = validate_base_url(base_url.strip(), allow_empty_message="请填写模型地址")
    except ValueError:
        return None
    # Keep case-sensitive paths and non-default ports distinct. Never store the
    # server URL in the account label or rely on credential-store case folding.
    digest = hashlib.sha256(str(url).rstrip("/").encode("utf-8")).hexdigest()
    return f"api_key:v2:{provider}:{digest}"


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


def pending_api_key(provider: str, base_url: str) -> bool:
    """Retry a failed save or removal when the user next explicitly saves this account."""
    account = key_account(provider, base_url)
    return account in _MEMORY_FALLBACK and os.environ.get("MINECOMPANION_NO_KEYRING") != "1"


def store_api_key(provider: str, value: str, base_url: str | None = None) -> bool:
    """Persist an API key to the system Keychain (or memory fallback in test mode).

    Returns True when saved (or cleared), False if OS Keychain failed and fallback was used.
    """
    account = key_account(provider, base_url)
    if account is None:
        return False
    cleaned = value.strip()
    backend = _keyring_backend()
    if backend is None:
        # An empty entry suppresses the previous key if the vault becomes
        # available again before the user retries the failed removal.
        _MEMORY_FALLBACK[account] = cleaned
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


def load_api_key(provider: str, base_url: str | None = None) -> str:
    """Load only the key that belongs to this provider and service root."""
    account = key_account(provider, base_url)
    if account is None:
        return ""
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


def delete_api_key(provider: str, base_url: str | None = None) -> None:
    store_api_key(provider, "", base_url)


@contextmanager
def temporary_memory_secrets():
    """Helper context manager clearing volatile test keys after a test."""
    _MEMORY_FALLBACK.clear()
    try:
        yield
    finally:
        _MEMORY_FALLBACK.clear()
