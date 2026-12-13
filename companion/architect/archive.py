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
                "INSERT INTO designs VALUES (?,?,?,?,?) ON CONFLICT(version) "
                + (
                    "DO NOTHING"
                    if meta.get("draft")
                    else "DO UPDATE SET meta=excluded.meta,parent=excluded.parent"
                ),
                (
                    bp.version,
                    bp.name,
                    zlib.compress(json.dumps(bp.pack()).encode()),
                    json.dumps(meta, allow_nan=False),
                    parent,
                ),
            )
            provenance = json.dumps(dict(meta=meta, parent=parent), allow_nan=False).encode()
            db.execute(
                "INSERT INTO events (id,phase,evidence) VALUES (?,?,?)",
                (bp.version, "source", zlib.compress(provenance)),
            )
        return bp.version

    def history(self) -> list[tuple]:
        with closing(self.open()) as db:
            return db.execute("""SELECT title,version,parent FROM designs
                ORDER BY rowid DESC LIMIT 200""").fetchall()

    def parent(self, version: str) -> str | None:
        """Older plans may carry their own immutable parent. This is the design default."""
        with closing(self.open()) as db:
            row = db.execute("SELECT parent FROM designs WHERE version=?", (version,)).fetchone()
            return row[0] if row else None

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

    def source(self, version: str, task_id: str) -> dict:
        """Identical geometry can come from different jobs. Preserve each receipt."""
        with closing(self.open()) as db:
            for (data,) in db.execute(
                "SELECT evidence FROM events WHERE id=? AND phase='source' ORDER BY rowid DESC",
                (version,),
            ):
                source = json.loads(zlib.decompress(data))
                if source["meta"].get("task_id") == task_id:
                    return source
        raise ValueError("无法核对该任务的蓝图来源")

    def stage(self, plan: Plan, task_id: str = "") -> None:
        with closing(self.open()) as db, db:
            row = db.execute(
                "SELECT meta,parent,content FROM designs WHERE version=?", (plan.blueprint.version,)
            ).fetchone()
            if not row or digest(json.loads(zlib.decompress(row[2]))) != plan.blueprint.version:
                raise ValueError("施工档案不存在或已损坏，请重新生成并核对蓝图")
            data = plan.pack()
            if task_id:
                data.update(self.source(plan.blueprint.version, task_id))
            else:
                data.update(meta=json.loads(row[0]), parent=row[1])
            db.execute(
                "INSERT OR IGNORE INTO plans VALUES (?,?,?)",
                (plan.key, plan.blueprint.version, zlib.compress(json.dumps(data).encode())),
            )

    def entries(self, page: int = 0) -> list[tuple]:
        with closing(self.open()) as db:
            return db.execute(
                """SELECT d.title,d.version,d.parent,p.id,e.phase
                FROM designs d LEFT JOIN plans p ON p.version=d.version
                LEFT JOIN events e ON e.rowid=(
                    SELECT max(rowid) FROM events WHERE id=coalesce(p.id,d.version))
                ORDER BY (p.id IS NOT NULL AND coalesce(e.phase,'')!='reverted') DESC,
                    e.rowid DESC, p.rowid DESC, d.rowid DESC LIMIT 200 OFFSET ?""",
                (page * 200,),
            ).fetchall()

    def card(self, version: str, plan_id: str | None) -> tuple[Blueprint, dict, str | None]:
        """Look up only the selected preview, respecting per-plan provenance and old rows."""
        bp, meta = self.load(version)
        if plan_id:
            plan = self.latest(version, plan_id)
            if plan is not None:
                meta = plan.get("meta", meta)
        with closing(self.open()) as db:
            date = db.execute(
                "SELECT min(at) FROM events WHERE id=? AND phase='source'", (version,)
            ).fetchone()[0]
        return bp, meta, date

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

    def phases(self, key: str) -> set[str]:
        with closing(self.open()) as db:
            return {
                r[0] for r in db.execute("SELECT DISTINCT phase FROM events WHERE id=?", (key,))
            }

    def batches(self, key: str):
        """Stream only recovery data, excluding lighting and other potentially large evidence."""
        with closing(self.open()) as db:
            for phase, packed in db.execute(
                "SELECT phase,evidence FROM events WHERE id=? "
                "AND phase IN ('intent','undo_intent','commit') ORDER BY rowid",
                (key,),
            ):
                yield phase, json.loads(zlib.decompress(packed))

    def summary(self, key: str) -> dict:
        """Read the latest result of each type without loading every batch of cells."""
        with closing(self.open()) as db:
            rows = db.execute(
                """SELECT phase,evidence FROM events WHERE rowid IN (
                   SELECT max(rowid) FROM events WHERE id=? AND phase IN
                   ('verified','reverted','paused','cancelled','failed','aesthetic','lighting','comparison')
                   GROUP BY phase) ORDER BY rowid""",
                (key,),
            )
            result = {}
            for phase, packed in rows:
                data = json.loads(zlib.decompress(packed))
                result[phase] = data["report"] if phase == "lighting" else data
            return result

    def events(self, key: str) -> list[tuple]:
        with closing(self.open()) as db:
            rows = db.execute(
                "SELECT at,phase,evidence FROM events WHERE id=? ORDER BY rowid", (key,)
            )
            return [(at, phase, json.loads(zlib.decompress(data))) for at, phase, data in rows]
