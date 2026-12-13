"""Explicit offline import of the v1–v3 memory layout from a source checkout."""

import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from .paths import user_paths

MAX_BYTES = 1_048_576  # Same per-file limit as Memory._load.
SECTIONS = {
    "preferences": dict,
    "automatic": bool,
    "impressions": dict,
    "conversations": list,
    "notes": dict,
    "task_summaries": list,
    "failure_lessons": list,
    "landmarks": dict,
}


def _safe(path: Path) -> Path:
    if not path.is_absolute() or path.is_symlink() or path.is_junction() or path.resolve() != path:
        raise ValueError("Unsafe memory path")
    return path


def _files(local: Path) -> Iterator[Path]:
    legacy = _safe(local / "memory.json")
    if legacy.exists():
        yield legacy
    scoped = _safe(local / "memory.json.d")
    if not scoped.exists():
        return
    count = 0
    for identity in scoped.iterdir():
        count += 1
        if count > 4096:
            raise ValueError("Too many memory entries")
        if not re.fullmatch("[a-f0-9]{64}", identity.name):
            continue
        for path in _safe(identity).iterdir():
            count += 1
            if count > 4096:
                raise ValueError("Too many memory entries")
            if re.fullmatch(r"(profile|[a-f0-9]{64})\.json", path.name):
                yield _safe(path)


def _read(path: Path) -> bytes:
    if not path.is_file():
        raise ValueError("Not a memory file")
    with path.open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("Oversized memory")
    value = json.loads(payload.decode("utf-8"))
    if path.name == "memory.json" and isinstance(value, list):
        if all(
            isinstance(row, dict)
            and all(isinstance(row.get(k), str) for k in ("player", "text", "reply"))
            for row in value
        ):
            return payload
    if (
        isinstance(value, dict)
        and value.get("version") in (2, 3)
        and value.keys() & SECTIONS.keys()
        and value.keys() <= SECTIONS.keys() | {"version"}
        and all(isinstance(value[key], SECTIONS[key]) for key in value.keys() & SECTIONS.keys())
    ):
        return payload
    raise ValueError("Unrecognized memory layout")


def import_memory(project: Path) -> tuple[int, int]:
    """Return (imported, already present). No profile merge or save-key reassignment."""
    local = _safe(project / ".local")
    data = _safe(user_paths().data)
    if data == local or data.is_relative_to(local):
        raise ValueError("Select a different source")
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    skipped = total = 0
    with TemporaryDirectory(prefix=".memory-import-v1-", dir=data) as directory:
        staged = {}
        for source in _files(local):
            target = _safe(data / source.relative_to(local))
            if target.is_file():
                skipped += 1
                continue
            payload = _read(source)
            total += len(payload)
            if total > 64 * MAX_BYTES:
                raise ValueError("Memory import exceeds 64 MiB")
            pending = Path(directory) / str(len(staged))
            with pending.open("xb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            pending.chmod(0o600)
            staged[target] = pending
        if not staged and not skipped:
            raise ValueError("No memory found")
        added = []
        try:
            for target, pending in staged.items():
                _safe(target.parent).mkdir(mode=0o700, parents=True, exist_ok=True)
                # Same-volume hard links publish complete files without replacing a race winner.
                os.link(pending, target)
                added.append(target)
        except Exception:
            for target in reversed(added):
                if target.exists() and os.path.samestat(target.lstat(), staged[target].stat()):
                    target.unlink()
            raise
    return len(added), skipped
