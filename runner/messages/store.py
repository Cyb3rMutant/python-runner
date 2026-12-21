"""Saved announcement messages (image + caption), replacing n8n's
isoc_messages table. Written by `bot>set>NAME`, read by weekly reminders.

A trailing '*' on the name (bot>set>quran*) marks the message brothers-only:
it's stored as plain 'quran' with brothers_only set, and is never forwarded
to the sisters group.
"""

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("DATA_DIR", "data")) / "runner.db"


@dataclass
class Message:
    name: str
    text: str
    image: bytes
    brothers_only: bool
    updated_at: str


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS messages (
            name TEXT PRIMARY KEY,
            text TEXT NOT NULL DEFAULT '',
            image BLOB NOT NULL,
            brothers_only INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )"""
    )
    return conn


def parse_name(raw: str) -> tuple[str, bool]:
    """'Quran*' -> ('quran', True)."""
    raw = raw.strip().lower()
    return raw.rstrip("*").strip(), raw.endswith("*")


def save(name: str, text: str, image: bytes, brothers_only: bool, updated_at: str | None = None) -> None:
    updated_at = updated_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _connect() as conn:
        conn.execute(
            """INSERT INTO messages (name, text, image, brothers_only, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET
                 text = excluded.text, image = excluded.image,
                 brothers_only = excluded.brothers_only, updated_at = excluded.updated_at""",
            (name, text, image, int(brothers_only), updated_at),
        )


def get(name: str) -> Message | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT name, text, image, brothers_only, updated_at FROM messages WHERE name = ?",
            (parse_name(name)[0],),
        ).fetchone()
    return Message(*row[:3], bool(row[3]), row[4]) if row else None


def all_messages() -> list[Message]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT name, text, image, brothers_only, updated_at FROM messages ORDER BY name"
        ).fetchall()
    return [Message(*r[:3], bool(r[3]), r[4]) for r in rows]
