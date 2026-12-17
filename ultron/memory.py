"""Persistência SQLite local de preferências, notas, tarefas, lembretes e auditoria."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class MemoryStore:
    """Banco local thread-safe por conexão, sem armazenar áudio bruto."""

    def __init__(self, database_path: str | Path) -> None:
        self.path = Path(database_path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @contextmanager
    def _connection(self) -> Any:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    due_at TEXT,
                    completed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message TEXT NOT NULL,
                    remind_at TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS action_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    happened_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    risk TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS speaker_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    happened_at TEXT NOT NULL,
                    expected_owner INTEGER,
                    accepted INTEGER NOT NULL,
                    score REAL NOT NULL
                );
                """
            )

    def set_preference(self, key: str, value: str) -> None:
        now = self._now()
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO preferences(key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, value, now),
            )

    def get_preferences(self) -> dict[str, str]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT key, value FROM preferences ORDER BY key"
            ).fetchall()
        return {str(row["key"]): str(row["value"]) for row in rows}

    def delete_preference(self, key: str) -> bool:
        with self._connection() as connection:
            cursor = connection.execute("DELETE FROM preferences WHERE key = ?", (key,))
        return int(cursor.rowcount or 0) > 0

    def add_note(self, title: str, content: str, tags: list[str] | None = None) -> int:
        now = self._now()
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO notes(title, content, tags, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (title, content, json.dumps(tags or [], ensure_ascii=False), now, now),
            )
            return int(cursor.lastrowid)

    def list_notes(self, query: str = "") -> list[dict[str, Any]]:
        with self._connection() as connection:
            if query:
                pattern = f"%{query}%"
                rows = connection.execute(
                    "SELECT * FROM notes WHERE title LIKE ? OR content LIKE ? ORDER BY updated_at DESC",
                    (pattern, pattern),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM notes ORDER BY updated_at DESC"
                ).fetchall()
        return [dict(row) for row in rows]

    def get_note(self, note_id: int) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        return dict(row) if row is not None else None

    def delete_note(self, note_id: int) -> bool:
        with self._connection() as connection:
            cursor = connection.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        return int(cursor.rowcount or 0) > 0

    def add_task(self, title: str, due_at: str | None = None) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO tasks(title, due_at, created_at) VALUES (?, ?, ?)",
                (title, due_at, self._now()),
            )
            return int(cursor.lastrowid)

    def list_tasks(self, include_completed: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM tasks"
        if not include_completed:
            query += " WHERE completed = 0"
        query += " ORDER BY due_at IS NULL, due_at, id"
        with self._connection() as connection:
            rows = connection.execute(query).fetchall()
        return [dict(row) for row in rows]

    def complete_task(self, task_id: int) -> bool:
        with self._connection() as connection:
            cursor = connection.execute(
                "UPDATE tasks SET completed = 1, completed_at = ? "
                "WHERE id = ? AND completed = 0",
                (self._now(), task_id),
            )
        return int(cursor.rowcount or 0) > 0

    def add_reminder(self, message: str, remind_at: str) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO reminders(message, remind_at, created_at) VALUES (?, ?, ?)",
                (message, remind_at, self._now()),
            )
            return int(cursor.lastrowid)

    def list_reminders(self, include_completed: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM reminders"
        if not include_completed:
            query += " WHERE completed = 0"
        query += " ORDER BY remind_at, id"
        with self._connection() as connection:
            rows = connection.execute(query).fetchall()
        return [dict(row) for row in rows]

    def due_reminders(self, now: str | None = None) -> list[dict[str, Any]]:
        moment = datetime.fromisoformat(now or self._now())
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        moment_utc = moment.astimezone(timezone.utc)

        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM reminders WHERE completed = 0 ORDER BY remind_at"
            ).fetchall()

        due: list[dict[str, Any]] = []
        for row in rows:
            try:
                scheduled = datetime.fromisoformat(str(row["remind_at"]))
                if scheduled.tzinfo is None:
                    scheduled = scheduled.replace(tzinfo=timezone.utc)
                if scheduled.astimezone(timezone.utc) <= moment_utc:
                    due.append(dict(row))
            except ValueError:
                continue
        return due

    def complete_reminder(self, reminder_id: int) -> bool:
        with self._connection() as connection:
            cursor = connection.execute(
                "UPDATE reminders SET completed = 1, completed_at = ? "
                "WHERE id = ? AND completed = 0",
                (self._now(), reminder_id),
            )
        return int(cursor.rowcount or 0) > 0

    def record_action(
        self,
        action: str,
        risk: str,
        outcome: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO action_log(happened_at, action, risk, outcome, details) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    self._now(),
                    action,
                    risk,
                    outcome,
                    json.dumps(details or {}, ensure_ascii=False, default=str),
                ),
            )

    def list_actions(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(limit, 500))
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM action_log ORDER BY id DESC LIMIT ?", (safe_limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def record_speaker_event(
        self,
        score: float,
        accepted: bool,
        expected_owner: bool | None = None,
    ) -> None:
        expected = None if expected_owner is None else int(expected_owner)
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO speaker_events(happened_at, expected_owner, accepted, score) "
                "VALUES (?, ?, ?, ?)",
                (self._now(), expected, int(accepted), float(score)),
            )

    def speaker_metrics(self) -> dict[str, int]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    SUM(CASE WHEN accepted = 1 THEN 1 ELSE 0 END) AS accepted,
                    SUM(CASE WHEN accepted = 0 THEN 1 ELSE 0 END) AS rejected,
                    SUM(CASE WHEN expected_owner = 0 AND accepted = 1 THEN 1 ELSE 0 END) AS false_accepts,
                    SUM(CASE WHEN expected_owner = 1 AND accepted = 0 THEN 1 ELSE 0 END) AS false_rejects
                FROM speaker_events
                """
            ).fetchone()
        return {
            key: int(rows[key] or 0)
            for key in ("accepted", "rejected", "false_accepts", "false_rejects")
        }
