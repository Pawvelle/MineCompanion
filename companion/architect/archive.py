"""Local SQLite revisions and durable write-ahead evidence. Never persist credentials."""

import json
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path

from ..paths import user_paths
from .blueprint import Blueprint, digest
from .site import Plan


class Archive:
    def __init__(self, root: Path | None = None):
        self.root = root or user_paths().data / "architect"

    def open(self):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(self.root / "projects.sqlite")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS designs(
            version TEXT PRIMARY KEY, title TEXT, content BLOB, meta TEXT, parent TEXT);
        CREATE TABLE IF NOT EXISTS plans(
            id TEXT PRIMARY KEY, version TEXT, data BLOB);
        CREATE TABLE IF NOT EXISTS events(
            id TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP, phase TEXT, evidence BLOB);
        CREATE INDEX IF NOT EXISTS plan_events ON events(id);
        """)
        return db

    def save(self, bp: Blueprint, meta: dict, parent: str | None = None) -> str:
        with closing(self.open()) as db, db:
            db.execute(
                "INSERT OR IGNORE INTO designs VALUES (?,?,?,?,?)",
                (
                    bp.version,
                    bp.name,
                    zlib.compress(json.dumps(bp.pack()).encode()),
                    json.dumps(meta, allow_nan=False),
                    parent,
                ),
            )
        return bp.version

    def history(self) -> list[tuple]:
        with closing(self.open()) as db:
            return db.execute("""SELECT title,version,parent FROM designs
                ORDER BY rowid DESC LIMIT 200""").fetchall()

    def load(self, version: str) -> tuple[Blueprint, dict]:
        with closing(self.open()) as db:
            row = db.execute(
                "SELECT content,meta FROM designs WHERE version=?", (version,)
            ).fetchone()
            if not row:
                raise ValueError("未找到本地蓝图")
            data = json.loads(zlib.decompress(row[0]))
            if digest(data) != version:
                raise ValueError("档案摘要不匹配")
            return Blueprint.unpack(data), json.loads(row[1])

    def stage(self, plan: Plan) -> None:
        with closing(self.open()) as db, db:
            db.execute(
                "INSERT OR IGNORE INTO plans VALUES (?,?,?)",
                (plan.key, plan.blueprint.version, zlib.compress(json.dumps(plan.pack()).encode())),
            )

    def entries(self) -> list[tuple]:
        with closing(self.open()) as db:
            return db.execute("""
            SELECT d.title,d.version,d.parent,p.id,
                    (SELECT phase FROM events WHERE id=p.id ORDER BY rowid DESC LIMIT 1)
            FROM designs d LEFT JOIN plans p ON p.version=d.version
            ORDER BY d.rowid DESC,p.rowid DESC LIMIT 200""").fetchall()

    def latest(self, version: str, plan_id: str | None = None) -> dict | None:
        with closing(self.open()) as db:
            result = db.execute(
                "SELECT data FROM plans WHERE version=? AND (? IS NULL OR id=?) "
                "ORDER BY rowid DESC LIMIT 1",
                (version, plan_id, plan_id),
            ).fetchone()
            return json.loads(zlib.decompress(result[0])) if result else None

    def record(self, key: str, phase: str, **evidence) -> None:
        with closing(self.open()) as db, db:
            db.execute(
                "INSERT INTO events (id,phase,evidence) VALUES (?,?,?)",
                (key, phase, zlib.compress(json.dumps(evidence, allow_nan=False).encode())),
            )

    def events(self, key: str) -> list[tuple]:
        with closing(self.open()) as db:
            rows = db.execute(
                "SELECT at,phase,evidence FROM events WHERE id=? ORDER BY rowid", (key,)
            )
            return [(at, phase, json.loads(zlib.decompress(data))) for at, phase, data in rows]
