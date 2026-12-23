# Setup

You need Git, a GitHub account and [uv](https://docs.astral.sh/uv/). uv installs Python 3.13 for you.

## 1. Install uv

Use a package manager, so that you do not run a downloaded script directly.

macOS or Linux with Homebrew:

```bash
brew install uv
```

Windows (PowerShell):

```powershell
winget install --id=astral-sh.uv -e
```

The [uv documentation](https://docs.astral.sh/uv/getting-started/installation/) lists other ways.

Reopen the terminal, then:

```bash
uv python install 3.13
```

## 2. Get the code and check it works

```bash
git clone https://github.com/vineela34/memory-citadel.git
cd memory-citadel
uv sync --extra rdf
uv run pytest
```

The package itself has no dependencies. This installs only the tools for testing and linting, plus `rdflib` and `pyshacl` for the ontology tests. Releases younger than a week are ignored.

All tests should pass. One test is an expected failure (`xfail`): it documents the T9 paraphrase gap in the threat model.

Reproduce the results:

```bash
uv run python scripts/gen_suites.py
uv run python scripts/run_eval.py
uv run python scripts/render_results.py
```

The suites are seeded, so the decision metrics match the committed results exactly. Latency differs by machine.

## 3. Work in VS Code

1. Open the repo folder and accept the recommended extensions.
2. Select the `.venv` interpreter: **Ctrl+Shift+P** (Cmd+Shift+P on Mac), **Python: Select Interpreter**.
3. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the project rules and the definition of done.

## 4. Work with Claude Code (optional)

The `.claude/` folder holds helpers for developing this repo. They are not part of the memory system and are not needed to use it.

| Kind | Names |
|---|---|
| Agents | `planner`, `implementer`, `reviewer`, `ontologist` |
| Skills | `next-task`, `add-gate-rule`, `add-threat-test`, `check-everything` |
| Rules | Python, tests, ontology and evaluation, applied by file path |

`.claude/CLAUDE.md` points to [CONTRIBUTING.md](CONTRIBUTING.md), so the same rules apply to people and agents.

## 5. Keys and private files

Nothing in this version needs an API key. Never commit keys, `.env` files, logs or `citadel-data/`. `.gitignore` covers them, and a test fails if one is tracked.

## Troubleshooting

| Problem | Fix |
|---|---|
| `uv: command not found` | Reopen the terminal |
| Ontology tests are skipped | Run `uv sync --extra rdf` to install rdflib and pyshacl |
| `test_predicates_ttl_is_up_to_date` fails | Run `uv run python scripts/gen_ontology.py` |
| VS Code uses the wrong Python | Select the `.venv` interpreter again |
