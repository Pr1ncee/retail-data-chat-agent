from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ReportMeta:
    id: int
    title: str
    created_at: str


class ReportsRepo:
    def __init__(self, db_path: str) -> None:
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def save(self, owner_id: str, title: str, body: str) -> int:
        cur = self._conn.execute(
            "INSERT INTO reports (owner_id, title, body, created_at) VALUES (?, ?, ?, ?)",
            (owner_id, title, body, _now()),
        )
        self._conn.commit()
        return cur.lastrowid

    def find(
        self, owner_id: str, keyword: str | None = None, on_date: str | None = None
    ) -> list[ReportMeta]:
        sql = "SELECT id, title, created_at FROM reports WHERE owner_id = ? AND deleted_at IS NULL"
        params: list = [owner_id]
        if keyword:
            sql += " AND (LOWER(title) LIKE ? OR LOWER(body) LIKE ?)"
            like = f"%{keyword.lower()}%"
            params += [like, like]
        if on_date:
            sql += " AND DATE(created_at) = ?"
            params.append(on_date)
        rows = self._conn.execute(sql + " ORDER BY id", params).fetchall()
        return [ReportMeta(*row) for row in rows]

    def soft_delete(self, owner_id: str, ids: list[int]) -> int:
        if not ids:
            return 0
        placeholders = ",".join("?" * len(ids))
        cur = self._conn.execute(
            f"UPDATE reports SET deleted_at = ? WHERE owner_id = ? "
            f"AND id IN ({placeholders}) AND deleted_at IS NULL",
            [_now(), owner_id, *ids],
        )
        self._conn.execute(
            "INSERT INTO audit_log (ts, actor, action, detail) VALUES (?, ?, ?, ?)",
            (_now(), owner_id, "soft_delete", json.dumps({"ids": ids, "deleted": cur.rowcount})),
        )
        self._conn.commit()
        return cur.rowcount
