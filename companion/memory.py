"""Bounded structured agent memory persisted atomically as JSON (v3).

Ported and adapted from Mindcraft `src/agent/memory_bank.js`
(`rememberPlace`/`recallPlace`) and `src/agent/history.js`
(commit e1c1fc3ffa481506c2445fc639e16dba504b5920, MIT License).
Maintains full backward compatibility with legacy v1 list JSON files.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .reflections import PERSONAL, Impression, Reading, sensitive


class Memory:
    """Bounded persistent memory for conversations, preferences, landmarks, and tasks."""

    def __init__(
        self,
        path: Path | None,
        limit: int = 8,
        *,
        landmark_limit: int = 16,
        task_limit: int = 8,
        lesson_limit: int = 8,
    ):
        self.path = path
        self.limit = limit
        self.landmark_limit = landmark_limit
        self.task_limit = task_limit
        self.lesson_limit = lesson_limit
        self.entries: list[dict[str, str]] = []
        self.preferences: dict[str, dict[str, str]] = {}
        self.landmarks: dict[str, dict[str, Any]] = {}
        self.task_summaries: list[dict[str, str]] = []
        self.failure_lessons: list[dict[str, str]] = []
        self.notes: dict[str, dict[str, str]] = {}
        self._personal: Memory | None = None
        self._impressions: dict[str, list[Impression]] = {}
        self._automatic = True
        self._owner = ""
        self._session: str | None = None
        self.dimension = ""
        self._load()

    @classmethod
    def for_session(cls, path: Path | None, owner: str, bot: str, save_key: str) -> Memory:
        """Keep personal preferences separate from a save's places, notes and history."""
        if path is None or not owner:
            return cls(None)
        identity = hashlib.sha256(f"{owner}\0{bot}".encode()).hexdigest()
        folder = path.parent / (path.name + ".d") / identity
        personal = cls(folder / "profile.json")
        if not personal.path.exists() and path.is_file():
            # Legacy chat, locations and outcomes have no trustworthy world binding.
            title = cls(path).get_preferences(owner).get("owner_title", "")
            if re.fullmatch(r"[\w]{1,12}", title):
                personal.preferences[owner] = {"owner_title": title}
        bound = bool(re.fullmatch(r"[a-f0-9]{64}", save_key))
        memory = cls(
            folder / f"{save_key}.json" if bound else None,
            limit=48,
            landmark_limit=48,
            task_limit=96,
            lesson_limit=32,
        )
        memory._personal = personal
        memory._owner = owner
        return memory

    def observe_scope(self, session: str | None, dimension: str | None) -> None:
        """Never let an old/manual connection reuse unbound locations after reconnect."""
        if self._personal and self.path is None and self._session != session:
            self._impressions.clear()
            self.entries.clear()
            self.notes.clear()
            self.landmarks.clear()
            self.failure_lessons.clear()
            self.task_summaries.clear()
        self._session = session
        self.dimension = dimension or ""

    def _load(self) -> None:
        if not self.path:
            return
        try:
            if self.path.stat().st_size > 1_048_576:
                return
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, RecursionError):
            return

        if isinstance(raw, list):
            self.entries = self._clean_conversations(raw)[-self.limit :]
            return

        if not isinstance(raw, dict):
            return

        convs = raw.get("conversations", [])
        if isinstance(convs, list):
            self.entries = self._clean_conversations(convs)[-self.limit :]

        prefs = raw.get("preferences", {})
        if isinstance(prefs, dict):
            for player, mapping in prefs.items():
                if isinstance(player, str) and isinstance(mapping, dict):
                    cleaned = {
                        str(k)[:32]: str(v)[:80]
                        for k, v in list(mapping.items())[-8:]
                        if isinstance(k, str) and isinstance(v, str)
                    }
                    if cleaned:
                        self.preferences[player[:32]] = cleaned

        self._automatic = raw.get("automatic", True) is True
        impressions = raw.get("impressions")
        if isinstance(impressions, dict):
            for player, items in list(impressions.items())[-8:]:
                if isinstance(items, list):
                    self._impressions[player[:32]] = [
                        row for x in items[-32:] if (row := Impression.load(x))
                    ]

        notes = raw.get("notes", {})
        if isinstance(notes, dict):
            for player, rows in list(notes.items())[-16:]:
                if isinstance(rows, dict):
                    self.notes[player[:32]] = {
                        key[:32]: value[:96]
                        for key, value in list(rows.items())[-48:]
                        if key and isinstance(value, str) and value
                    }

        landmarks = raw.get("landmarks", {})
        if isinstance(landmarks, dict):
            for name, info in list(landmarks.items())[-self.landmark_limit :]:
                if isinstance(name, str) and isinstance(info, dict):
                    if all(
                        type(info.get(ax)) in (int, float) and abs(info[ax]) <= 30_000_000
                        for ax in ("x", "y", "z")
                    ):
                        self.landmarks[name[:180]] = {
                            "x": round(float(info["x"]), 1),
                            "y": round(float(info["y"]), 1),
                            "z": round(float(info["z"]), 1),
                            "note": str(info.get("note", ""))[:80],
                        }

        tasks = raw.get("task_summaries", [])
        if isinstance(tasks, list):
            self.task_summaries = [
                {
                    "goal": str(item.get("goal", ""))[:120],
                    "status": str(item.get("status", ""))[:32],
                    "note": str(item.get("note", ""))[:140],
                }
                for item in tasks[-self.task_limit :]
                if isinstance(item, dict) and isinstance(item.get("goal"), str)
            ]

        lessons = raw.get("failure_lessons", [])
        if isinstance(lessons, list):
            self.failure_lessons = [
                {
                    "goal": str(item.get("goal", ""))[:100],
                    "lesson": str(item.get("lesson", ""))[:160],
                }
                for item in lessons[-self.lesson_limit :]
                if isinstance(item, dict) and isinstance(item.get("lesson"), str)
            ]

    @staticmethod
    def _clean_conversations(entries: list[Any]) -> list[dict[str, str]]:
        return [
            {
                "player": entry["player"],
                "text": entry["text"][:240],
                "reply": entry["reply"][:240],
            }
            for entry in entries
            if isinstance(entry, dict)
            and all(isinstance(entry.get(key), str) for key in ("player", "text", "reply"))
        ]

    def _save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        payload = {
            "version": 3,
            "notes": self.notes,
            "automatic": self._automatic,
            "impressions": {
                name: [asdict(row) for row in rows] for name, rows in self._impressions.items()
            },
            "conversations": self.entries[-self.limit :],
            "preferences": self.preferences,
            "landmarks": self.landmarks,
            "task_summaries": self.task_summaries[-self.task_limit :],
            "failure_lessons": self.failure_lessons[-self.lesson_limit :],
        }
        temporary = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.path.parent, delete=False
        )
        try:
            with temporary:
                json.dump(payload, temporary, ensure_ascii=False, separators=(",", ":"))
            os.replace(temporary.name, self.path)
        finally:
            Path(temporary.name).unlink(missing_ok=True)

    @property
    def automatic(self) -> bool:
        return (self._personal or self)._automatic

    def enable_automatic(self, enabled: bool) -> None:
        profile = self._personal or self
        profile._automatic = enabled
        profile._save()

    def impressions(self, player: str) -> list[Impression]:
        if not self.automatic or (self._owner and self._owner != player):
            return []
        personal = self._personal._impressions.get(player, []) if self._personal else []
        return [*personal, *self._impressions.get(player, [])]

    def learn(self, player: str, row: Impression) -> None:
        if not self.automatic or (self._owner and player != self._owner) or sensitive(row.text):
            return
        target = (self._personal or self) if row.kind in PERSONAL else self
        rows = target._impressions.setdefault(player, [])
        for old in rows.copy():
            if old.topic.casefold() != row.topic.casefold():
                continue
            if old.kind == row.kind:
                if row.event and old.event == row.event:
                    return
                row.times = min(old.times + 1, 999)
            elif {old.kind, row.kind} != {"偏好", "不喜欢"}:
                continue
            rows.remove(old)
            if old.kind != row.kind:
                self._remove_echoes(player, [old.text])
        rows.append(row)
        del rows[:-32]
        target._save()

    def reflect(self, player: str, reading: Reading) -> None:
        choice = reading.resolve()
        if choice and self.automatic and (not self._owner or player == self._owner):
            kind, topic = choice
            favorite = self.get_preferences(player).get("favorite", "")
            if topic.casefold() == favorite.casefold():
                if kind == "偏好":
                    return
                if kind == "不喜欢":
                    self.forget(player, "favorite", "preference")
            self.learn(player, Impression(kind, topic, reading.text))

    def forget_impressions(self, player: str, topic: str = "", *, tastes: bool = False) -> bool:
        if self._owner and self._owner != player:
            return False
        removed = []
        for target in (self, self._personal):
            if not target:
                continue
            rows = target._impressions.get(player, [])
            hits = [
                row
                for row in rows
                if (not tastes or row.kind in {"偏好", "不喜欢"})
                and (not topic or topic.casefold() == row.topic.casefold())
            ]
            if hits:
                removed.extend(row.text for row in hits)
                target._impressions[player] = [row for row in rows if row not in hits]
                target._save()
        if removed:
            self._remove_echoes(player, removed)
        return bool(removed)

    def _remove_echoes(self, player: str, lines: list[str]) -> None:
        remaining = [
            row
            for row in self.entries
            if row["player"] != player or not any(line in row["text"] for line in lines)
        ]
        if len(remaining) != len(self.entries):
            self.entries = remaining
            self._save()

    def set_note(self, player: str, key: str, value: str) -> None:
        notes = self.notes.setdefault(player[:32], {})
        notes.pop(key[:32], None)
        notes[key[:32]] = value[:96]
        if len(notes) > 48:
            notes.pop(next(iter(notes)))
        self._save()

    def forget(self, player: str, key: str, kind: str) -> bool:
        """Forget a named fact and its direct echoes in the conversation window."""
        if self._owner and self._owner != player:
            return False
        profile = self._personal or self
        prefs = profile.preferences.get(player, {})
        if kind == "preference":
            removed = prefs.pop(key, None)
            if removed is not None and profile is not self:
                profile._save()
        elif kind == "note":
            removed = self.notes.get(player, {}).pop(key, None)
        elif kind == "place":
            removed = self.landmarks.pop(self._place_key(key), None)
        else:
            return False
        if removed is None:
            return False
        terms = [t for t in (key, removed) if isinstance(t, str) and len(t) >= 2]
        self.entries = [
            row
            for row in self.entries
            if row["player"] != player
            or not any(t in row["text"] or t in row["reply"] for t in terms)
        ]
        self._save()
        return True

    def _place_key(self, name: str) -> str:
        name = name.strip()[:40]
        return f"{self.dimension}\x1f{name}" if self.dimension else name

    def context(self, player: str) -> list[dict[str, str]]:
        return [entry for entry in self.entries if entry["player"] == player][-4:]

    def remember(self, player: str, text: str, reply: str) -> None:
        if sensitive(text) or sensitive(reply) or "别记" in text or "不要记" in text:
            return
        self.entries.append({"player": player, "text": text[:240], "reply": reply[:240]})
        self.entries = self.entries[-self.limit :]
        self._save()

    def set_preference(self, player: str, key: str, value: str) -> None:
        if key == "favorite":
            self.forget_impressions(player, value, tastes=True)
        if self._personal:
            self._personal.set_preference(player, key, value)
            return
        player_prefs = self.preferences.setdefault(player[:32], {})
        player_prefs[key[:32]] = value[:80]
        if len(player_prefs) > 8:
            oldest = next(iter(player_prefs))
            player_prefs.pop(oldest, None)
        self._save()

    def get_preferences(self, player: str) -> dict[str, str]:
        return dict((self._personal or self).preferences.get(player, {}))

    def remember_place(
        self, name: str, position: Mapping[str, float], note: str = ""
    ) -> dict[str, Any]:
        clean_name = self._place_key(name)
        if not all(axis in position and abs(position[axis]) <= 30_000_000 for axis in "xyz"):
            raise ValueError("Invalid landmark position")
        record: dict[str, Any] = {axis: round(float(position[axis]), 1) for axis in "xyz"}
        record["note"] = note[:80]
        if clean_name in self.landmarks:
            self.landmarks.pop(clean_name)
        elif len(self.landmarks) >= self.landmark_limit:
            oldest = next(iter(self.landmarks))
            self.landmarks.pop(oldest, None)
        self.landmarks[clean_name] = record
        self._save()
        return dict(record)

    def recall_place(self, name: str) -> dict[str, Any] | None:
        places = self.list_places()
        clean = name.strip()
        if clean in places:
            return places[clean]
        matches = [v for key, v in places.items() if clean and (key in clean or clean in key)]
        return matches[0] if len(matches) == 1 else None

    def landmark_names_elsewhere(self) -> set[str]:
        return {key.rpartition("\x1f")[2] for key in self.landmarks} - self.list_places().keys()

    def list_places(self) -> dict[str, dict[str, Any]]:
        places = {}
        for key, record in self.landmarks.items():
            dimension, _, name = key.rpartition("\x1f")
            if dimension == self.dimension:
                places[name] = dict(record)
        return places

    def record_task(self, goal: str, status: str, note: str = "") -> None:
        if sensitive(goal) or sensitive(note):
            return
        self.task_summaries.append(
            {
                "goal": goal[:120],
                "status": status[:32],
                "note": note[:140],
            }
        )
        self.task_summaries = self.task_summaries[-self.task_limit :]
        self._save()

    def record_failure_lesson(self, goal: str, lesson: str) -> None:
        clean_lesson = lesson.strip()[:160]
        if not clean_lesson or sensitive(goal) or sensitive(lesson):
            return
        entry = {"goal": goal[:100], "lesson": clean_lesson}
        if entry not in self.failure_lessons:
            self.failure_lessons.append(entry)
            self.failure_lessons = self.failure_lessons[-self.lesson_limit :]
            self._save()

    def snapshot_for(self, player: str, query: str = "") -> dict[str, Any]:
        """Return bounded relevant memory slice for prompt injection."""
        data: dict[str, Any] = {}
        chats = [row for row in self.entries if row["player"] == player]
        if chats:
            data["chats"] = chats[-48:]
        if self._owner and player != self._owner:
            return data
        if rows := self.impressions(player):
            data["impressions"] = rows
            if self._owner == player:
                data["record_owner"] = player
        prefs = self.get_preferences(player)
        if prefs:
            data["preferences"] = prefs
        if notes := self.notes.get(player):
            data["notes"] = dict(notes)
        if places := self.list_places():
            data["landmarks"] = {k: v for k, v in places.items() if k in query}
        if self.task_summaries:
            data["recent_tasks"] = self.task_summaries[-96:]
        if self.failure_lessons:
            data["lessons"] = self.failure_lessons[-32:]
        return data
