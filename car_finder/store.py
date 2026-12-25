"""SQLite persistence: seen listings, processed messages, poll cursor."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .parser import Listing

_SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    listing_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    price INTEGER NOT NULL,
    search TEXT NOT NULL,
    url TEXT,
    first_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS processed_messages (
    message_id TEXT PRIMARY KEY,
    processed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    """Deduplication state. One instance owns one sqlite connection."""

    def __init__(self, db_path: Path):
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def add_listing(self, listing_id: str, listing: Listing, url: str | None) -> bool:
        """Insert a listing; True if new, False if the listing_id was already seen."""
        cursor = self._conn.execute(
            "INSERT OR IGNORE INTO listings"
            " (listing_id, title, price, search, url, first_seen)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (listing_id, listing.title, listing.price, listing.search, url, _utcnow()),
        )
        self._conn.commit()
        return cursor.rowcount == 1

    def has_listing(self, listing_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM listings WHERE listing_id = ?", (listing_id,)
        ).fetchone()
        return row is not None

    def listing_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM listings").fetchone()
        return row[0]

    def message_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM processed_messages").fetchone()
        return row[0]

    def is_fresh(self) -> bool:
        """True when nothing has ever been processed — used to detect a backfill run."""
        return self.listing_count() == 0 and self.message_count() == 0

    def add_processed_message(self, message_id: str) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO processed_messages (message_id, processed_at) VALUES (?, ?)",
            (message_id, _utcnow()),
        )
        self._conn.commit()

    def is_message_processed(self, message_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM processed_messages WHERE message_id = ?", (message_id,)
        ).fetchone()
        return row is not None

    def get_meta(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return None if row is None else row[0]

    def set_meta(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
