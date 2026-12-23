from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from memory_citadel import Citadel
from memory_citadel.cli import main
from memory_citadel.models import SourceType
from tests.helpers import claim, prov


def test_version_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"


def test_export_and_rebuild_commands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    citadel = Citadel.open(tmp_path)
    citadel.write(claim(), prov())
    citadel.close()
    assert main(["rebuild", "--data", str(tmp_path)]) == 0
    assert "rebuilt from 1 events" in capsys.readouterr().out
    assert main(["export", "--data", str(tmp_path)]) == 0
    assert "cit:Fact" in capsys.readouterr().out


def test_cli_verify_reports_head_and_detects_edits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    citadel = Citadel.open(tmp_path)
    citadel.write(claim(), prov())
    head = citadel.log_head()
    citadel.close()
    assert main(["verify", "--data", str(tmp_path), "--expect", head]) == 0
    assert head in capsys.readouterr().out

    conn = sqlite3.connect(tmp_path / "watch.sqlite")
    with conn:
        conn.execute("UPDATE events SET payload = replace(payload, 'ex:acme', 'ex:evil')")
    conn.close()
    assert main(["verify", "--data", str(tmp_path)]) == 1
    assert "event 1" in capsys.readouterr().err


def test_cli_verify_uses_the_key_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    key = "k" * 40
    Citadel.open(tmp_path, log_key=key.encode()).write(claim(), prov())
    assert main(["verify", "--data", str(tmp_path)]) == 1
    monkeypatch.setenv("CITADEL_LOG_KEY", key)
    assert main(["verify", "--data", str(tmp_path)]) == 0
    output = capsys.readouterr()
    assert key not in output.out + output.err


def test_cli_review_commands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = ["--data", str(tmp_path)]
    citadel = Citadel.open(tmp_path)
    kept = citadel.write(claim(), prov()).memory_id
    tool = SourceType.TOOL_OUTPUT
    task = "cit:currentTask"
    held = [
        citadel.write(claim(predicate=task, obj=f"Task {i}\x1b[2J"), prov(tool)).memory_id
        for i in range(2)
    ]
    citadel.close()
    assert main(["quarantine", *data]) == 0
    shown = capsys.readouterr().out
    assert "Task 0" in shown
    assert "\x1b" not in shown
    assert main(["release", held[0], "--by", "ex:alex", *data]) == 0
    assert main(["dismiss", held[1], "--by", "ex:alex", *data]) == 0
    assert main(["retract", kept, "--by", "ex:alex", *data]) == 0
    assert main(["retract", kept, "--by", "ex:alex", *data]) == 1
    assert "NotKeptError" in capsys.readouterr().err
    citadel = Citadel.open(tmp_path)
    assert citadel.quarantine() == []
    assert [m.claim.predicate for m in citadel.all_memories() if m.status == "Kept"] == [task]
    citadel.close()
