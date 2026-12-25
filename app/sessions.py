"""SQLite storage for conversation sessions and completed turns."""

import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import UUID

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "weidianbao.sqlite3"


class SessionNotFoundError(Exception):
    """The requested session does not exist."""


class SessionConflictError(Exception):
    """Another request changed the session during model generation."""


class SessionStorageError(Exception):
    """The session database could not be accessed."""


@dataclass(frozen=True)
class StoredMessage:
    id: int
    session_id: UUID
    role: str
    content: str
    created_at: str


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    try:
        path = Path(os.getenv("WEIDIANBAO_DB_PATH") or DEFAULT_DB_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=5)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES sessions(id),
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS messages_session_order
                    ON messages(session_id, id);
                """
            )
            with connection:
                yield connection
    except (sqlite3.Error, OSError) as exc:
        raise SessionStorageError("Session storage is unavailable.") from exc


def _require_session(connection: sqlite3.Connection, session_id: UUID) -> None:
    row = connection.execute(
        "SELECT 1 FROM sessions WHERE id = ?", (str(session_id),)
    ).fetchone()
    if row is None:
        raise SessionNotFoundError


def load_messages(session_id: UUID) -> list[StoredMessage]:
    """Return only the requested session's messages in insertion order."""
    with _connection() as connection:
        _require_session(connection, session_id)
        rows = connection.execute(
            """SELECT id, session_id, role, content, created_at
               FROM messages WHERE session_id = ? ORDER BY id""",
            (str(session_id),),
        ).fetchall()
    return [
        StoredMessage(
            id=row["id"],
            session_id=UUID(row["session_id"]),
            role=row["role"],
            content=row["content"],
            created_at=row["created_at"],
        )
        for row in rows
    ]


def save_turn(
    session_id: UUID,
    message: str,
    reply: str,
    *,
    create: bool,
    expected_last_id: int = 0,
) -> None:
    """Save a completed turn if the history used for generation is still current."""
    now = datetime.now(timezone.utc).isoformat()
    with _connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        if create:
            connection.execute(
                "INSERT INTO sessions (id, created_at) VALUES (?, ?)",
                (str(session_id), now),
            )
        else:
            _require_session(connection, session_id)
            row = connection.execute(
                "SELECT MAX(id) AS last_id FROM messages WHERE session_id = ?",
                (str(session_id),),
            ).fetchone()
            if (row["last_id"] or 0) != expected_last_id:
                raise SessionConflictError
        connection.executemany(
            "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            [
                (str(session_id), "user", message, now),
                (str(session_id), "assistant", reply, now),
            ],
        )
