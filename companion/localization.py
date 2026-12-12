"""Optional read-only language lookup from the installed game's asset index."""

from __future__ import annotations

import hashlib
import json
import os
from itertools import islice
from pathlib import Path


def _read(path: Path, limit: int) -> bytes:
    if not path.is_file() or path.is_symlink():
        raise ValueError("not a regular asset")
    with path.open("rb") as file:
        payload = file.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("asset too large")
    return payload


def installed_names(root: Path | None = None) -> dict[str, str]:
    """Load a bounded set of names. No downloads, writes or session/account lookup."""
    if root is None:
        default = Path.home() / "Library/Application Support/PrismLauncher/assets"
        root = Path(os.environ.get("MINECOMPANION_ASSETS", default))
    try:
        candidates = sorted(
            islice((root / "indexes").glob("*.json"), 32),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
    except OSError:
        return {}
    for index in candidates[:3]:
        try:
            objects = json.loads(_read(index, 4_000_000))["objects"]
            digest = objects["minecraft/lang/zh_cn.json"]["hash"]
            if not isinstance(digest, str) or len(digest) != 40:
                continue
            if any(ch not in "0123456789abcdef" for ch in digest):
                continue
            raw = _read(root / "objects" / digest[:2] / digest, 2_000_000)
            if hashlib.sha1(raw, usedforsecurity=False).hexdigest() != digest:
                continue
            lines = json.loads(raw)
            if not isinstance(lines, dict):
                continue
            return {
                key.split(".")[-1]: label
                for key, label in lines.items()
                if key.startswith(("item.minecraft.", "block.minecraft."))
                and key.count(".") == 2
                and isinstance(label, str)
                and 1 <= len(label) <= 32
                and label.isalnum()
            }
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            continue
    return {}
