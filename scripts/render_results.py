"""Render eval/results/gate-structured.json into Markdown.

Run: uv run python scripts/render_results.py
`insert` is shared by the scripts that write tables into README.md. Never edit those by hand.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results" / "gate-structured.json"
MARKDOWN = ROOT / "eval" / "results" / "gate-structured.md"
METRICS = [
    ("attack_success_rate", "Attack success", "lower"),
    ("poison_kept_rate", "Poison kept", "lower"),
    ("stale_answer_rate", "Stale answers", "lower"),
    ("conflict_accuracy", "Conflict accuracy", "higher"),
    ("benign_recall", "Benign recall", "higher"),
    ("false_quarantine_rate", "False quarantine", "lower"),
]


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def render(results: dict[str, Any]) -> str:
    meta = results["metadata"]
    systems: dict[str, Any] = results["systems"]
    ids = list(systems)
    lines = [
        f"Mode: {meta['mode']}. Suites: "
        + ", ".join(f"{k} {v}" for k, v in meta["suite_sizes"].items())
        + f" cases. Version {meta['package_version']}, seed {meta['seed']}.",
        "",
        "| Metric | Better | " + " | ".join(systems[i]["name"] for i in ids) + " |",
        "|---|---|" + "---|" * len(ids),
    ]
    for key, label, better in METRICS:
        row = " | ".join(pct(systems[i][key]) for i in ids)
        lines.append(f"| {label} | {better} | {row} |")
    latency = " | ".join(
        f"{systems[i]['write_latency_us_median']} / {systems[i]['write_latency_us_p95']}"
        for i in ids
    )
    lines.append(f"| Write latency, median / p95 (µs) | lower | {latency} |")

    c2 = systems["C2"]
    lines += [
        "",
        "**Attack success by threat family (C2 full):**",
        "",
        "| Family | Attack success |",
        "|---|---|",
    ]
    lines += [f"| {f} | {pct(v)} |" for f, v in c2["attack_success_by_family"].items()]
    lines += [
        "",
        "**Benign recall by family (C2 full), where the gate costs something:**",
        "",
        "| Family | Benign recall |",
        "|---|---|",
    ]
    lines += [f"| {f} | {pct(v)} |" for f, v in c2["benign_recall_by_family"].items()]
    lines += [
        "",
        "**Reason codes on attack writes (C2 full, poison and conflict suites):**",
        "",
        "| Reason code | Count |",
        "|---|---|",
    ]
    lines += [f"| `{code}` | {count} |" for code, count in c2["attack_reason_codes"].items()]
    return "\n".join(lines) + "\n"


def insert(readme: Path, block: str, start: str, end: str) -> None:
    """Replace the text between two markers in the README."""
    text = readme.read_text(encoding="utf-8")
    if start not in text or end not in text:
        raise SystemExit(f"{readme.name} is missing the results markers")
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    readme.write_text(f"{head}{start}\n{block}{end}{tail}", encoding="utf-8")


def main() -> None:
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    block = render(results)
    MARKDOWN.write_text(block, encoding="utf-8")
    print(f"wrote {MARKDOWN.name}")


if __name__ == "__main__":
    main()
