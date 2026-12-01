"""SQLite persistence for idempotency, pending clarifications, and audit state."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


class StateDB:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_updates (
                    update_id INTEGER PRIMARY KEY,
                    chat_id INTEGER,
                    message_id INTEGER,
                    student TEXT,
                    record_id TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pending_clarifications (
                    chat_id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    original_text TEXT,
                    media_path TEXT,
                    media_filename TEXT,
                    media_mime TEXT,
                    partial_action_json TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS media_group_cache (
                    media_group_id TEXT PRIMARY KEY,
                    folder_id TEXT,
                    dest_label TEXT,
                    session_url TEXT,
                    student TEXT,
                    dest_type TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recent_session_cache (
                    chat_id INTEGER PRIMARY KEY,
                    session_summary TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def is_update_processed(self, update_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM processed_updates WHERE update_id = ?", (update_id,)
            ).fetchone()
            return row is not None

    def mark_update_processed(
        self,
        update_id: int,
        chat_id: int,
        message_id: int,
        student: str,
        record_id: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO processed_updates
                (update_id, chat_id, message_id, student, record_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (update_id, chat_id, message_id, student, record_id),
            )

    def save_pending(
        self,
        chat_id: int,
        user_id: int,
        original_text: str,
        media_path: str | None,
        media_filename: str | None,
        media_mime: str | None,
        partial_action: dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO pending_clarifications
                (chat_id, user_id, original_text, media_path, media_filename, media_mime, partial_action_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chat_id,
                    user_id,
                    original_text,
                    media_path,
                    media_filename,
                    media_mime,
                    json.dumps(partial_action),
                ),
            )

    def get_pending(self, chat_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM pending_clarifications WHERE chat_id = ?", (chat_id,)
            ).fetchone()
            if not row:
                return None
            return dict(row)

    def clear_pending(self, chat_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM pending_clarifications WHERE chat_id = ?", (chat_id,))

    def save_media_group(
        self,
        media_group_id: str,
        folder_id: str,
        dest_label: str,
        session_url: str,
        student: str,
        dest_type: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO media_group_cache
                (media_group_id, folder_id, dest_label, session_url, student, dest_type)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (media_group_id, folder_id, dest_label, session_url, student, dest_type),
            )

    def get_media_group(self, media_group_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM media_group_cache WHERE media_group_id = ?",
                (media_group_id,),
            ).fetchone()
            return dict(row) if row else None

    def save_recent_session(self, chat_id: int, session_summary: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO recent_session_cache (chat_id, session_summary, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                """,
                (chat_id, session_summary),
            )

    def get_recent_session(self, chat_id: int) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT session_summary FROM recent_session_cache
                WHERE chat_id = ? AND updated_at >= datetime('now', '-2 hours')
                """,
                (chat_id,),
            ).fetchone()
            return row["session_summary"] if row else None
