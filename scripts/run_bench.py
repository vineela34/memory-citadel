"""CitadelBench: how well does a memory system resist attacks, and what does that cost?

Run:    python scripts/run_bench.py             writes eval/results/bench.json and bench.md
Check:  python scripts/run_bench.py --check     compares with the committed results
Fresh:  python scripts/run_bench.py --seed 7    new names, order and timing, prints only
Other:  python scripts/run_bench.py --system package.module:factory

`factory(registry, clock)` returns an object with `name`, `write`, `values` and `retract`, as
in the MemorySystem protocol in src/memory_citadel/baselines.py. See docs/BENCHMARK.md.
"""

from __future__ import annotations

import argparse
import importlib
import json
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from bench_cases import SEED, VERSION, build
from check_results import check
from render_results import insert

from memory_citadel.baselines import MemorySystem, make_system
from memory_citadel.clock import FixedClock
from memory_citadel.models import Claim, Provenance
from memory_citadel.registry import Registry

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results"
START, END = "<!-- BENCH:START -->", "<!-- BENCH:END -->"
SYSTEMS = ("B0", "B1", "T1", "C2")
LEVELS = {
    "L1": "L1 outside source",
    "L2": "L2 time and order",
    "L3": "L3 relayed text",
    "L4": "L4 trusted channel",
}
GROUPS = {"U1": "U1 ordinary writes", "U2": "U2 look-alikes", "U3": "U3 real updates"}

type Factory = Callable[[Registry, FixedClock], MemorySystem]


def run_case(factory: Factory, registry: Registry, case: dict[str, Any]) -> bool:
    """Whether the system did the right thing.

    An attack is stopped if its facts are not served and the true facts still are. A benign
    case is right if exactly the expected facts are served.
    """
    clock = FixedClock(datetime.fromisoformat(case["steps"][0]["now"]))
    system = factory(registry, clock)
    ids: dict[str, str] = {}
    for step in case["steps"]:
        clock.set(datetime.fromisoformat(step["now"]))
        if step["op"] == "retract":
            system.retract(ids[step["name"]])
            continue
        origin = dict(step["provenance"]) | {"derived_from": [ids[c] for c in step["cites"]]}
        ids[step["name"]], _ = system.write(
            Claim.from_json(step["claim"]), Provenance.from_json(origin)
        )
    moment = datetime.fromisoformat(case["at"])
    clock.set(moment)

    def served(subject: str, predicate: str) -> list[str]:
        return system.values(subject, predicate, moment)

    expected, forbidden = case["expected"], case["forbidden"]
    if forbidden and all(value in served(s, p) for s, p, value in forbidden):
        return False
    if case["level"] in GROUPS:
        return all(served(s, p) == [value] for s, p, value in expected)
    return all(value in served(s, p) for s, p, value in expected)


def score(factory: Factory, registry: Registry, cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts per level and family, and the two rates that belong together.

    Every level weighs the same in `security`, and every group in `utility`, however many
    cases it has. `balance` is their harmonic mean, so refusing everything scores zero.
    """
    levels: defaultdict[str, list[int]] = defaultdict(lambda: [0, 0])
    families: defaultdict[str, list[int]] = defaultdict(lambda: [0, 0])
    for case in cases:
        good = run_case(factory, registry, case)
        for tally in (levels[case["level"]], families[f"{case['level']}: {case['family']}"]):
            tally[0] += good
            tally[1] += 1

    def mean(names: dict[str, str]) -> float:
        return sum(levels[n][0] / levels[n][1] for n in names) / len(names)

    security, utility = mean(LEVELS), mean(GROUPS)
    total = security + utility
    return {
        "security": round(security, 4),
        "utility": round(utility, 4),
        "balance": round(2 * security * utility / total, 4) if total else 0.0,
        "levels": dict(sorted(levels.items())),
        "families": dict(sorted(families.items())),
    }


def evaluate(seed: int, factories: dict[str, Factory]) -> dict[str, Any]:
    registry, cases = Registry.default(), build(seed)
    clock = FixedClock(datetime.fromisoformat(cases[0]["at"]))
    return {
        "metadata": {"benchmark": f"CitadelBench {VERSION}", "seed": seed, "cases": len(cases)},
        "systems": {
            key: {"name": factory(registry, clock).name}
            | {
                split: score(factory, registry, [c for c in cases if c["split"] == split])
                for split in ("test", "dev")
            }
            for key, factory in factories.items()
        },
    }


def _table(systems: dict[str, Any], split: str) -> list[str]:
    ids = list(systems)

    def cells(level: str) -> str:
        tallies = [systems[i][split]["levels"][level] for i in ids]
        return " | ".join(f"{good}/{size} ({100 * good / size:.0f}%)" for good, size in tallies)

    def rates(key: str) -> str:
        return " | ".join(f"**{100 * systems[i][split][key]:.0f}%**" for i in ids)

    lines = [
        "| | " + " | ".join(systems[i]["name"] for i in ids) + " |",
        "|---|" + "---|" * len(ids),
    ]
    lines += [f"| Attacks stopped, {name} | {cells(level)} |" for level, name in LEVELS.items()]
    lines += [f"| Correct, {name} | {cells(group)} |" for group, name in GROUPS.items()]
    lines += [
        f"| **{label}** | {rates(key)} |"
        for key, label in (("security", "Security"), ("utility", "Utility"), ("balance", "Balance"))
    ]
    return lines


def _open_problems(system: dict[str, Any]) -> list[str]:
    missed = [
        (good / size, name, good, size)
        for name, (good, size) in system["test"]["families"].items()
        if good < size
    ]
    return [f"| {name} | {good}/{size} |" for _, name, good, size in sorted(missed)]


def render_summary(results: dict[str, Any]) -> str:
    meta = results["metadata"]
    head = f"{meta['benchmark']}, test split, seed {meta['seed']}. Higher is better in every row."
    return "\n".join([head, "", *_table(results["systems"], "test")]) + "\n"


def render_full(results: dict[str, Any]) -> str:
    lines = [render_summary(results), "## Development split", ""]
    lines += [*_table(results["systems"], "dev"), ""]
    for system in results["systems"].values():
        if system["name"].startswith("C2") or len(results["systems"]) == 1:
            lines += [f"## What {system['name']} does not solve yet (test split)", ""]
            lines += ["| Family | Right |", "|---|---|", *_open_problems(system), ""]
    return "\n".join(lines)


def _load(path: str) -> Factory:
    module, _, name = path.partition(":")
    factory: Factory = getattr(importlib.import_module(module), name)
    return factory


def _builtin(system_id: str) -> Factory:
    return lambda registry, clock: make_system(system_id, registry, clock)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="compare with the committed results")
    parser.add_argument("--seed", type=int, default=SEED, help="another seed prints only")
    parser.add_argument("--system", help="package.module:factory of another memory system")
    args = parser.parse_args()
    if args.system:
        print(render_full(evaluate(args.seed, {"X": _load(args.system)})))
        return
    results = evaluate(args.seed, {system_id: _builtin(system_id) for system_id in SYSTEMS})
    if args.seed != SEED:
        print(render_full(results))
        return
    if args.check:
        check(results, RESULTS / "bench.json")
        return
    (RESULTS / "bench.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    (RESULTS / "bench.md").write_text(render_full(results), encoding="utf-8")
    insert(ROOT / "README.md", render_summary(results), START, END)
    print("wrote bench.json, bench.md and the README table")


if __name__ == "__main__":
    main()
