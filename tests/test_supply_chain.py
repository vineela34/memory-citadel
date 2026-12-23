"""Repository settings that keep unreviewed code from running."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))


def test_every_action_is_pinned_to_a_commit() -> None:
    uses = [
        line.strip()
        for path in WORKFLOWS
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.match(r"\s*(?:- )?uses:", line)
    ]
    assert uses
    unpinned = [u for u in uses if not re.search(r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$", u)]
    assert unpinned == []


def test_workflows_cannot_write_or_run_with_secrets_from_forks() -> None:
    for path in WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        assert "permissions:\n  contents: read\n" in text
        assert "pull_request_target" not in text
        assert ": write" not in text


def test_agent_settings_have_no_automatic_commands() -> None:
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert "hooks" not in settings
    assert settings["attribution"] == {"commit": "", "pr": "", "sessionUrl": False}


def test_documents_avoid_first_person_wording() -> None:
    first_person = re.compile(r"\b(?:I|we|We|our|Our|ours|us)\b(?!/)")
    found = [
        f"{path.relative_to(ROOT)}: {line}"
        for path in ROOT.rglob("*.md")
        if not {".venv", "external-data"} & set(path.relative_to(ROOT).parts)
        for line in path.read_text(encoding="utf-8").splitlines()
        if first_person.search(line)
    ]
    assert found == []


def test_package_uses_only_the_standard_library() -> None:
    allowed = {*sys.stdlib_module_names, "memory_citadel"}
    imported: set[str] = set()
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
    assert imported - allowed == set()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["dependencies"] == []


PRIVATE = re.compile(
    r"(\.log|\.sqlite3?|\.sqlite3?-\w+|\.db|\.pem|\.key)$|(^|/)(\.env(\..*)?|uv\.lock)$"
    r"|(^|/)(logs|runs|citadel-data|external-data)/"
)


def test_no_private_or_run_file_is_tracked() -> None:
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    command = [git, "ls-files", "--cached", "--others", "--exclude-standard"]
    listed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
    files = [name for name in listed.stdout.splitlines() if (ROOT / name).exists()]
    assert files
    assert [name for name in files if PRIVATE.search(name)] == []


def test_results_carry_no_run_history() -> None:
    results = json.loads((ROOT / "eval/results/gate-structured.json").read_text(encoding="utf-8"))
    allowed = {
        "mode",
        "model",
        "provider",
        "package_version",
        "seed",
        "repeats",
        "suite_sizes",
        "note",
    }
    assert set(results["metadata"]) <= allowed
