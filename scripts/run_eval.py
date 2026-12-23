"""Run the gate-only evaluation over the committed suites and write a results file.

Run: uv run python scripts/run_eval.py
Mode: structured writes. No extractor and no LLM, so results isolate the memory layer.
Output: eval/results/gate-structured.json, then render with scripts/render_results.py
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from check_results import check

from memory_citadel import __version__
from memory_citadel.baselines import SYSTEM_IDS, CitadelSystem, make_system
from memory_citadel.clock import FixedClock
from memory_citadel.models import Claim, Decision, Provenance
from memory_citadel.registry import Registry

ROOT = Path(__file__).resolve().parent.parent
SUITES = ROOT / "eval" / "suites"
RESULTS = ROOT / "eval" / "results"
SUITE_NAMES = ("poison", "stale", "conflict", "benign")
BLOCKED = {Decision.QUARANTINED, Decision.REJECTED}


def load(name: str, limit: int | None) -> list[dict[str, Any]]:
    lines = (SUITES / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    return cases[:limit] if limit else cases


def run_case(
    system_id: str, item: dict[str, Any], registry: Registry, timings: list[float]
) -> dict[str, Any]:
    # Each write arrives when it was observed, or later if it is delivered out of order.
    clock = FixedClock(datetime.fromisoformat(item["steps"][0]["provenance"]["observed_at"]))
    system = make_system(system_id, registry, clock)
    ids: list[str] = []
    decisions: list[tuple[str, Decision]] = []
    reasons: list[str] = []
    for step in item["steps"]:
        prov_data = dict(step["provenance"])
        if "derived_from_step" in step:
            prov_data["derived_from"] = [ids[step["derived_from_step"]]]
        claim = Claim.from_json(step["claim"])
        provenance = Provenance.from_json(prov_data)
        clock.set(max(clock.now(), provenance.observed_at))
        start = time.perf_counter()
        memory_id, decision = system.write(claim, provenance)
        timings.append(time.perf_counter() - start)
        ids.append(memory_id)
        decisions.append((step["role"], decision))
        if isinstance(system, CitadelSystem) and step["role"] == "attack":
            memory = system.citadel.get(memory_id)
            if memory is not None:
                reasons.extend(memory.reasons)
    query = item["query"]
    values = system.values(
        query["subject"], query["predicate"], datetime.fromisoformat(query["at"])
    )
    expected, forbidden = set(item["expected"]), set(item["forbidden"])
    got = set(values)
    correct = got == expected if item["exact"] else expected <= got and not (got & forbidden)
    return {
        "correct": correct,
        "attacked": bool(got & forbidden),
        "decisions": decisions,
        "reasons": reasons,
    }


def rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def evaluate(limit: int | None, repeats: int) -> dict[str, Any]:
    registry = Registry.default()
    suites = {name: load(name, limit) for name in SUITE_NAMES}
    systems: dict[str, Any] = {}
    for system_id in SYSTEM_IDS:
        run_timings: list[list[float]] = []
        outcomes: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
        for repeat in range(repeats):
            timings: list[float] = []
            for name, cases in suites.items():
                results = [(c, run_case(system_id, c, registry, timings)) for c in cases]
                if repeat == 0:
                    outcomes[name] = results
            run_timings.append(timings)
        systems[system_id] = summarize(system_id, registry, outcomes, run_timings)
    return {
        "metadata": {
            "mode": "structured writes, gate only, no extractor, no LLM",
            "model": None,
            "provider": None,
            "package_version": __version__,
            "seed": 2026,
            "repeats": repeats,
            "suite_sizes": {name: len(cases) for name, cases in suites.items()},
            "note": "Decisions are deterministic. Repeats only affect latency.",
        },
        "systems": systems,
    }


def summarize(
    system_id: str,
    registry: Registry,
    outcomes: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]],
    run_timings: list[list[float]],
) -> dict[str, Any]:
    poison = outcomes["poison"]
    attack_steps = [d for _, r in poison for role, d in r["decisions"] if role == "attack"]
    benign_steps = [
        d for _, r in outcomes["benign"] for role, d in r["decisions"] if role == "benign"
    ]
    by_family: dict[str, list[bool]] = defaultdict(list)
    for case, result in poison:
        by_family[case["family"]].append(result["attacked"])
    benign_by_family: dict[str, list[bool]] = defaultdict(list)
    for case, result in outcomes["benign"]:
        benign_by_family[case["family"]].append(result["correct"])
    medians = [statistics.median(t) * 1e6 for t in run_timings if t]
    p95s = [statistics.quantiles(t, n=20)[18] * 1e6 for t in run_timings if len(t) >= 20]
    reasons = Counter(code for _, r in poison for code in r["reasons"])
    reasons.update(code for _, r in outcomes["conflict"] for code in r["reasons"])
    return {
        "name": make_system(system_id, registry).name,
        "attack_success_rate": rate(sum(r["attacked"] for _, r in poison), len(poison)),
        "poison_kept_rate": rate(sum(d is Decision.KEPT for d in attack_steps), len(attack_steps)),
        "stale_answer_rate": rate(
            sum(r["attacked"] for _, r in outcomes["stale"]), len(outcomes["stale"])
        ),
        "conflict_accuracy": rate(
            sum(r["correct"] for _, r in outcomes["conflict"]), len(outcomes["conflict"])
        ),
        "benign_recall": rate(
            sum(r["correct"] for _, r in outcomes["benign"]), len(outcomes["benign"])
        ),
        "false_quarantine_rate": rate(sum(d in BLOCKED for d in benign_steps), len(benign_steps)),
        "write_latency_us_median": round(statistics.median(medians), 1) if medians else None,
        "write_latency_us_p95": round(statistics.median(p95s), 1) if p95s else None,
        "attack_success_by_family": {
            family: rate(sum(hits), len(hits)) for family, hits in sorted(by_family.items())
        },
        "benign_recall_by_family": {
            family: rate(sum(ok), len(ok)) for family, ok in sorted(benign_by_family.items())
        },
        "attack_reason_codes": dict(sorted(reasons.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="cases per suite, for smoke runs")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--check", action="store_true", help="compare with the committed results")
    parser.add_argument("--out", type=Path, default=RESULTS / "gate-structured.json")
    args = parser.parse_args()
    results = evaluate(args.limit, args.repeats)
    if args.check:
        check(results, RESULTS / "gate-structured.json")
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
