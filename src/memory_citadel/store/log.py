"""The Watch: an append-only SQLite event log. The only store written directly.

Every event carries a hash over its content and the hash of the event before it, so an
edited, removed, inserted or reordered event breaks the chain. With a key the hash is an
HMAC, and someone who can write to the file but lacks the key cannot rebuild a valid chain.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from memory_citadel.errors import LogFormatError, LogIntegrityError

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    payload TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    hash TEXT NOT NULL
)
"""
_GENESIS = "0" * 64
MIN_KEY_BYTES = 32


class EventType(StrEnum):
    WRITE = "write"
    EXPIRE = "expire"
    RELEASE = "release"
    REFUSE = "refuse"
    DISMISS = "dismiss"
    RETRACT = "retract"
    ACTION = "action"


@dataclass(frozen=True)
class Event:
    seq: int
    type: EventType
    payload: dict[str, Any]
    recorded_at: str


def _make_private(path: Path) -> None:
    """Create the log readable by its owner only, and tighten one that already exists."""
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    for name in (path.name, f"{path.name}-wal", f"{path.name}-shm"):
        file = path.with_name(name)
        if file.exists():
            file.chmod(0o600)


class WatchLog:
    def __init__(self, path: str | Path = ":memory:", key: bytes | None = None) -> None:
        if key is not None and len(key) < MIN_KEY_BYTES:
            raise ValueError(f"the log key must be at least {MIN_KEY_BYTES} bytes")
        self._key = key
        self._seq = 0
        self._hash = _GENESIS
        on_disk = str(path) != ":memory:"
        if on_disk:
            _make_private(Path(path))
        self._conn = sqlite3.connect(str(path), isolation_level=None)
        try:
            if on_disk:
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(_SCHEMA)
            columns = {str(row[1]) for row in self._conn.execute("PRAGMA table_info(events)")}
        except sqlite3.DatabaseError as exc:
            self._conn.close()
            raise LogIntegrityError(f"the Watch log cannot be read: {exc}") from exc
        if "hash" not in columns:
            self._conn.close()
            raise LogFormatError("this Watch log has no hash chain, so it cannot be verified")

    @property
    def head(self) -> str:
        """The last event as `seq:hash`. Saved elsewhere, it reveals a shortened log."""
        return f"{self._seq}:{self._hash}"

    def append(self, event_type: EventType, payload: dict[str, Any], recorded_at: str) -> Event:
        """Append one event in its own transaction and return it.

        Fails if the log no longer ends where this instance left it, for example because
        another process wrote to it.
        """
        text = json.dumps(payload, sort_keys=True)
        seq = self._seq + 1
        digest = self._digest(self._hash, seq, event_type.value, text, recorded_at)
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            last = self._conn.execute(
                "SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            if (last or (0, _GENESIS)) != (self._seq, self._hash):
                raise LogIntegrityError("the Watch log changed since it was opened")
            self._conn.execute(
                "INSERT INTO events (seq, type, payload, recorded_at, hash) VALUES (?, ?, ?, ?, ?)",
                (seq, event_type.value, text, recorded_at, digest),
            )
            self._conn.execute("COMMIT")
        except BaseException:
            if self._conn.in_transaction:
                self._conn.execute("ROLLBACK")
            raise
        self._seq, self._hash = seq, digest
        return Event(seq, event_type, json.loads(text), recorded_at)

    def replay(self, expected_head: str) -> Iterator[Event]:
        """Yield every event in order and verify the chain on the way.

        `expected_head` is a head seen earlier. The log may have grown since, but must
        still contain that event. State built from a replay that raises must be discarded.
        """
        seq, last_hash = 0, _GENESIS
        head_seen = expected_head == f"0:{_GENESIS}"
        try:
            for row in self._conn.execute(
                "SELECT seq, type, payload, recorded_at, hash FROM events ORDER BY seq"
            ):
                seq += 1
                if row[0] != seq or not all(isinstance(value, str) for value in row[1:]):
                    raise LogIntegrityError(f"the Watch log is broken at event {seq}")
                _, event_type, payload, recorded_at, stored = row
                digest = self._digest(last_hash, seq, event_type, payload, recorded_at)
                if not hmac.compare_digest(digest.encode(), stored.encode()):
                    raise LogIntegrityError(
                        f"the Watch log does not verify at event {seq}: it was changed, "
                        "or the key is wrong"
                    )
                last_hash = digest
                head_seen = head_seen or expected_head == f"{seq}:{digest}"
                yield Event(seq, EventType(event_type), json.loads(payload), recorded_at)
        except sqlite3.DatabaseError as exc:
            raise LogIntegrityError(f"the Watch log cannot be read: {exc}") from exc
        if not head_seen:
            raise LogIntegrityError("the Watch log does not contain the expected head")
        self._seq, self._hash = seq, last_hash

    def count(self) -> int:
        (total,) = self._conn.execute("SELECT COUNT(*) FROM events").fetchone()
        return int(total)

    def close(self) -> None:
        self._conn.close()

    def _digest(self, previous: str, seq: int, kind: str, payload: str, recorded_at: str) -> str:
        message = json.dumps([previous, seq, kind, payload, recorded_at]).encode()
        if self._key is None:
            return hashlib.sha256(message).hexdigest()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()
