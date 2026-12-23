---
name: next-task
description: Find the next unchecked item in ROADMAP.md, plan it and implement it with tests first. Use when the user says "next task", "continue" or "what's next".
---

# Next task

1. Open `ROADMAP.md`. Find the first unchecked `- [ ]` item in the earliest milestone that is not finished.
2. Tell the user which item you picked and why, in one line.
3. Read the docs the item depends on (`docs/ARCHITECTURE.md`, `docs/ONTOLOGY.md`, `docs/THREAT_MODEL.md`, `docs/EVALUATION.md`).
4. Write a short plan: files, tests first, steps, done-when commands.
5. Implement it following `CONTRIBUTING.md`: tests first, then code.
6. Run the `check-everything` skill.
7. Tick the item in `ROADMAP.md` only if every check passes.
8. Summarize: what changed, tests added, check results, and the next unchecked item.

Stop and ask the user if the item is ambiguous or the docs contradict each other.
