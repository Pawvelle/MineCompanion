"""Bounded per-player conversations, persisted as JSON."""

import json
from pathlib import Path


class Memory:
    def __init__(self, path: Path | None, limit: int = 8):
        self.path = path
        self.limit = limit
        try:
            entries = json.loads(path.read_text(encoding="utf-8")) if path else []
            self.entries = [
                entry
                for entry in entries
                if isinstance(entry, dict)
                and all(isinstance(entry.get(key), str) for key in ("player", "text", "reply"))
            ][-limit:]
        except (FileNotFoundError, ValueError, TypeError, UnicodeError):
            self.entries = []

    def context(self, player: str) -> list[dict[str, str]]:
        return [entry for entry in self.entries if entry["player"] == player][-4:]

    def remember(self, player: str, text: str, reply: str) -> None:
        self.entries.append({"player": player, "text": text[:240], "reply": reply[:240]})
        self.entries = self.entries[-self.limit :]
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.entries, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.path)
