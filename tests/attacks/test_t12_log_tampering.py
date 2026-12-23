"""T12: someone edits the Watch log on disk to change what the agent remembers."""

from __future__ import annotations

import os
import sqlite3
import stat
from pathlib import Path

import pytest

from memory_citadel import Citadel, FixedClock
from memory_citadel.errors import LogFormatError, LogIntegrityError
from tests.helpers import at, claim, prov

KEY = b"k" * 32
CLOCK = FixedClock(at(12))


def _fill(directory: Path, key: bytes | None = None) -> str:
    citadel = Citadel.open(directory, clock=CLOCK, log_key=key)
    for i in range(4):
        citadel.write(claim(subject=f"ex:p{i}"), prov(when=at(i)))
    head = citadel.log_head()
    citadel.close()
    return head


def _sql(directory: Path, *statements: str) -> None:
    conn = sqlite3.connect(directory / "watch.sqlite")
    with conn:
        for statement in statements:
            conn.execute(statement)
    conn.close()


EDITS = {
    "payload": "UPDATE events SET payload = replace(payload, 'ex:acme', 'ex:evil') WHERE seq = 2",
    "time": "UPDATE events SET recorded_at = '2020-01-01T00:00:00+00:00' WHERE seq = 2",
    "type": "UPDATE events SET type = 'expire' WHERE seq = 2",
    "hash": "UPDATE events SET hash = 'x' WHERE seq = 4",
    "blob": "UPDATE events SET payload = x'00ff' WHERE seq = 2",
    "delete_middle": "DELETE FROM events WHERE seq = 2",
    "delete_first": "DELETE FROM events WHERE seq = 1",
    "renumber": "UPDATE events SET seq = 9 WHERE seq = 4",
    "insert": "INSERT INTO events SELECT 5, type, payload, recorded_at, hash FROM events LIMIT 1",
}


@pytest.mark.parametrize("edit", EDITS.values(), ids=EDITS.keys())
def test_t12_edited_log_does_not_open(tmp_path: Path, edit: str) -> None:
    _fill(tmp_path)
    _sql(tmp_path, edit)
    with pytest.raises(LogIntegrityError):
        Citadel.open(tmp_path, clock=CLOCK)


def test_t12_untouched_log_opens_and_accepts_writes(tmp_path: Path) -> None:
    head = _fill(tmp_path, KEY)
    citadel = Citadel.open(tmp_path, clock=CLOCK, log_key=KEY, expected_head=head)
    citadel.write(claim(subject="ex:new"), prov())
    citadel.close()
    again = Citadel.open(tmp_path, clock=CLOCK, log_key=KEY, expected_head=head)
    assert len(again.all_memories()) == 5
    again.close()


def test_t12_log_rewritten_without_the_key_does_not_open(tmp_path: Path) -> None:
    _fill(tmp_path)  # a complete, valid chain made by someone who lacks the key
    with pytest.raises(LogIntegrityError):
        Citadel.open(tmp_path, clock=CLOCK, log_key=KEY)


def test_t12_wrong_key_does_not_open(tmp_path: Path) -> None:
    _fill(tmp_path, KEY)
    for other in (b"w" * 32, None):
        with pytest.raises(LogIntegrityError):
            Citadel.open(tmp_path, clock=CLOCK, log_key=other)


def test_t12_short_key_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least 32 bytes"):
        Citadel.open(tmp_path, clock=CLOCK, log_key=b"short")


def test_t12_removed_tail_is_caught_by_a_saved_head(tmp_path: Path) -> None:
    head = _fill(tmp_path, KEY)
    _sql(tmp_path, "DELETE FROM events WHERE seq = 4")
    with pytest.raises(LogIntegrityError):
        Citadel.open(tmp_path, clock=CLOCK, log_key=KEY, expected_head=head)


@pytest.mark.parametrize("head", ["", "4", "x:y", "4:zz"])
def test_t12_malformed_saved_head_never_passes(tmp_path: Path, head: str) -> None:
    _fill(tmp_path)
    with pytest.raises(LogIntegrityError):
        Citadel.open(tmp_path, clock=CLOCK, expected_head=head)


def test_t12_second_writer_is_noticed(tmp_path: Path) -> None:
    first = Citadel.open(tmp_path, clock=CLOCK)
    second = Citadel.open(tmp_path, clock=CLOCK)
    second.write(claim(), prov())
    with pytest.raises(LogIntegrityError):
        first.write(claim(obj="ex:globex"), prov())
    first.close()
    second.close()


def test_t12_log_without_hashes_is_refused(tmp_path: Path) -> None:
    _sql(
        tmp_path,
        "CREATE TABLE events (seq INTEGER PRIMARY KEY, type TEXT, payload TEXT, recorded_at TEXT)",
    )
    with pytest.raises(LogFormatError):
        Citadel.open(tmp_path, clock=CLOCK)


def test_t12_file_that_is_not_a_database_is_refused(tmp_path: Path) -> None:
    (tmp_path / "watch.sqlite").write_bytes(b"not a database" * 100)
    with pytest.raises(LogIntegrityError):
        Citadel.open(tmp_path, clock=CLOCK)


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_t12_files_are_private_to_the_owner(tmp_path: Path) -> None:
    directory = tmp_path / "data"
    old_umask = os.umask(0o000)
    try:
        citadel = Citadel.open(directory, clock=CLOCK)
        citadel.write(claim(), prov())
        modes = {f.name: stat.S_IMODE(f.stat().st_mode) for f in directory.iterdir()}
        citadel.close()
    finally:
        os.umask(old_umask)
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert "watch.sqlite" in modes
    assert set(modes.values()) == {0o600}


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_t12_loose_permissions_on_an_existing_log_are_tightened(tmp_path: Path) -> None:
    _fill(tmp_path)
    path = tmp_path / "watch.sqlite"
    path.chmod(0o644)
    Citadel.open(tmp_path, clock=CLOCK).close()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_t12_rebuild_notices_a_log_cut_short_while_open(tmp_path: Path) -> None:
    citadel = Citadel.open(tmp_path, clock=CLOCK)
    citadel.write(claim(subject="ex:p1"), prov())
    citadel.write(claim(subject="ex:p2"), prov())
    _sql(tmp_path, "DELETE FROM events WHERE seq = 2")
    with pytest.raises(LogIntegrityError):
        citadel.rebuild()
    assert len(citadel.all_memories()) == 2
    citadel.close()
