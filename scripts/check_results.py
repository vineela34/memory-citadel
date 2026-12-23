"""Compare a fresh run with the committed results. Used by the `--check` option of both runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast


def flatten(value: Any, path: str = "") -> dict[str, Any]:
    """Every single value with its path. Latency and the repeats behind it are left out."""
    if not isinstance(value, dict):
        return {path: value}
    items = cast("dict[str, Any]", value)
    flat: dict[str, Any] = {}
    for key, item in items.items():
        if "latency" not in key and key != "repeats":
            flat |= flatten(item, f"{path}/{key}")
    return flat


def differences(fresh: Any, committed: Any) -> list[str]:
    """Every place where two result files disagree, timing aside."""
    new, old = flatten(fresh), flatten(committed)
    return [
        f"{path}: committed {old.get(path)}, now {new.get(path)}"
        for path in sorted(new.keys() | old.keys())
        if path not in new or path not in old or new[path] != old[path]
    ]


def check(fresh: dict[str, Any], committed_file: Path) -> None:
    """Stop with an error if the committed results are not what the code produces."""
    # Through JSON, so that both sides have the same types.
    fresh = json.loads(json.dumps(fresh))
    found = differences(fresh, json.loads(committed_file.read_text(encoding="utf-8")))
    if found:
        raise SystemExit(f"{committed_file.name} does not match this code:\n" + "\n".join(found))
    print(f"{committed_file.name} matches a fresh run")
