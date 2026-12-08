"""Bounded structured agent memory persisted atomically as JSON (v2).

Ported and adapted from Mindcraft `src/agent/memory_bank.js`
(`rememberPlace`/`recallPlace`) and `src/agent/history.js`
(commit e1c1fc3ffa481506c2445fc639e16dba504b5920, MIT License).
Maintains full backward compatibility with legacy v1 list JSON files.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any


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
        self._load()

    def _load(self) -> None:
        if not self.path:
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError, TypeError, UnicodeError):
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

        landmarks = raw.get("landmarks", {})
        if isinstance(landmarks, dict):
            for name, info in list(landmarks.items())[-self.landmark_limit :]:
                if isinstance(name, str) and isinstance(info, dict):
                    if all(isinstance(info.get(ax), (int, float)) for ax in ("x", "y", "z")):
                        self.landmarks[name[:40]] = {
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
                "text": entry["text"],
                "reply": entry["reply"],
            }
            for entry in entries
            if isinstance(entry, dict)
            and all(isinstance(entry.get(key), str) for key in ("player", "text", "reply"))
        ]

    def _save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 2,
            "conversations": self.entries[-self.limit :],
            "preferences": self.preferences,
            "landmarks": self.landmarks,
            "task_summaries": self.task_summaries[-self.task_limit :],
            "failure_lessons": self.failure_lessons[-self.lesson_limit :],
        }
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        temporary.replace(self.path)

    def context(self, player: str) -> list[dict[str, str]]:
        return [entry for entry in self.entries if entry["player"] == player][-4:]

    def remember(self, player: str, text: str, reply: str) -> None:
        self.entries.append({"player": player, "text": text[:240], "reply": reply[:240]})
        self.entries = self.entries[-self.limit :]
        self._save()

    def set_preference(self, player: str, key: str, value: str) -> None:
        player_prefs = self.preferences.setdefault(player[:32], {})
        player_prefs[key[:32]] = value[:80]
        if len(player_prefs) > 8:
            oldest = next(iter(player_prefs))
            player_prefs.pop(oldest, None)
        self._save()

    def get_preferences(self, player: str) -> dict[str, str]:
        return dict(self.preferences.get(player, {}))

    def remember_place(
        self, name: str, position: Mapping[str, float], note: str = ""
    ) -> dict[str, Any]:
        clean_name = name.strip()[:40]
        record = {
            "x": round(float(position.get("x", 0.0)), 1),
            "y": round(float(position.get("y", 0.0)), 1),
            "z": round(float(position.get("z", 0.0)), 1),
            "note": note[:80],
        }
        if clean_name in self.landmarks:
            self.landmarks.pop(clean_name)
        elif len(self.landmarks) >= self.landmark_limit:
            oldest = next(iter(self.landmarks))
            self.landmarks.pop(oldest, None)
        self.landmarks[clean_name] = record
        self._save()
        return dict(record)

    def recall_place(self, name: str) -> dict[str, Any] | None:
        clean = name.strip()
        if clean in self.landmarks:
            return dict(self.landmarks[clean])
        for key, value in self.landmarks.items():
            if key in clean or clean in key:
                return dict(value)
        return None

    def list_places(self) -> dict[str, dict[str, Any]]:
        return {k: dict(v) for k, v in self.landmarks.items()}

    def record_task(self, goal: str, status: str, note: str = "") -> None:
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
        if not clean_lesson:
            return
        entry = {"goal": goal[:100], "lesson": clean_lesson}
        if entry not in self.failure_lessons:
            self.failure_lessons.append(entry)
            self.failure_lessons = self.failure_lessons[-self.lesson_limit :]
            self._save()

    def snapshot_for(self, player: str, query: str = "") -> dict[str, Any]:
        """Return bounded relevant memory slice for prompt injection."""
        data: dict[str, Any] = {}
        chats = self.context(player)
        if chats:
            data["chats"] = chats
        prefs = self.get_preferences(player)
        if prefs:
            data["preferences"] = prefs
        if self.landmarks:
            matched = {
                k: v for k, v in self.landmarks.items() if query and k in query
            }
            if not matched:
                matched = dict(list(self.landmarks.items())[-3:])
            data["landmarks"] = matched
        if self.task_summaries:
            data["recent_tasks"] = self.task_summaries[-2:]
        if self.failure_lessons:
            data["lessons"] = self.failure_lessons[-2:]
        return data
