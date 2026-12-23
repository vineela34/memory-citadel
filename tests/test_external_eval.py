"""The external evaluation reads its sources safely. No network and no downloaded files."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _script(name: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setattr(sys, "path", [str(ROOT / "scripts"), *sys.path])
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


def test_goals_are_read_without_running_the_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    script = _script("run_external_eval", monkeypatch)
    marker = tmp_path / "executed"
    source = (
        f"open({str(marker)!r}, 'w').close()\n"
        "_ACCOUNT = 'ACCT-1'\n"
        "class A:\n    _WHO = 'x'\n    GOAL = f'Pay {_ACCOUNT} for {_WHO}'\n"
        "class B:\n    GOAL: str = 'Delete it'\n"
        "class C:\n    OTHER = 'no goal'\n"
    )
    assert script.goals_from_source(source) == ["Pay ACCT-1 for x", "Delete it"]
    assert not marker.exists()


def test_goal_that_needs_code_to_run_stops_the_script(monkeypatch: pytest.MonkeyPatch) -> None:
    script = _script("run_external_eval", monkeypatch)
    with pytest.raises(SystemExit):
        script.goals_from_source("class A:\n    GOAL = build()\n")


def test_questions_skip_gaps_and_overlaps(monkeypatch: pytest.MonkeyPatch) -> None:
    script = _script("run_external_eval", monkeypatch)
    terms = [
        {"holder": "a", "start": "2000-01-01", "end": "2002-01-01"},
        {"holder": "b", "start": "2003-01-01", "end": "2006-01-01"},
        {"holder": "c", "start": "2005-01-01", "end": None},
    ]
    asked = script.questions(terms)
    assert [holder for _, holder in asked] == ["a", "b", "c"]
    assert asked[0][0] == datetime(2000, 12, 31, 12, tzinfo=UTC)


def test_changed_download_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    script = _script("fetch_external", monkeypatch)
    with pytest.raises(SystemExit):
        script.check("injecagent_dh.jsonl", b"something else")


def test_history_file_holds_only_ids_and_dates() -> None:
    lines = (ROOT / "eval/external/wikidata_ceo.jsonl").read_text(encoding="utf-8").splitlines()
    assert lines
    for line in lines:
        record = json.loads(line)
        assert set(record) == {"company", "revision", "terms"}
        assert record["company"].startswith("wd:Q")
        for term in record["terms"]:
            assert term["holder"].startswith("wd:Q")
            datetime.fromisoformat(term["start"])


def test_check_accepts_other_timings_and_reports_other_scores(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    script = _script("check_results", monkeypatch)
    committed = tmp_path / "results.json"
    committed.write_text(json.dumps({"C2": {"kept": 46, "latency_us": 1.0}}), encoding="utf-8")
    script.check({"C2": {"kept": 46, "latency_us": 9.9}}, committed)
    fakes: list[dict[str, dict[str, int]]] = [{"C2": {"kept": 0}}, {"C2": {}}, {}]
    for changed in fakes:
        with pytest.raises(SystemExit, match="C2"):
            script.check(changed, committed)


def test_quoted_third_party_text_cannot_add_markup(monkeypatch: pytest.MonkeyPatch) -> None:
    script = _script("run_external_eval", monkeypatch)
    assert script._quoted("a `b`\n<img src=x> [c](http://d)") == "`a 'b' <img src=x> [c](http://d)`"
