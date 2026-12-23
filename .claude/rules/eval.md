---
paths:
  - "eval/**"
  - "scripts/**"
---
# Evaluation rules

- Follow `docs/BENCHMARK.md` for CitadelBench. Tune on the `dev` split only, and never change a case without a new version.
- Follow `docs/EVALUATION.md` for the regression suites and `docs/DATASETS.md` for third-party data.
- Case files in `eval/suites/` are JSONL generated from templates with a fixed seed. Commit them. Never edit generated cases by hand.
- Every results file in `eval/results/` must record: model ID, provider, seed, suite and system. No run date, commit, machine or user details.
- Scoring is deterministic: compare against expected and forbidden values. No LLM judge.
- Never write numbers into README or docs by hand. Generate tables from results files with a script.
- Free LLM tiers may log prompts. Use synthetic data only.
- API keys come from environment variables loaded from `.env`. Never commit `.env` or print a key.
