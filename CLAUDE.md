# Context vs. Capacity — notes for Claude Code

- **Spec (binding):** `docs/specs/2026-10-17-context-vs-capacity-design.md`. **Plan:** `docs/plans/2026-10-18-midpoint-plan.md`.
- **Decisions:** every choice that changes the spec, plan, models, data, compute, or schedule gets a numbered file in `docs/decisions/` copied from `0000-template.md`. Never rewrite an accepted record; supersede it. Index:
  - 0001 Solver pair: Qwen3-4B-Instruct-2507 + Qwen3-Coder-30B-A3B (BF16)
  - 0002 Pool: ContextBench `default`, source == Verified (313, rev c2855792); gold = line ranges
  - 0003 OpenHands harness with 3-day timebox; baseline = `tool`; BM25 Stage-1 only
  - 0004 Timed runs on one A100 80GB; Insomnia for dev/Stage 1; midpoint = plan B
  - 0005 Environment setup shared: everyone does T0; G1 is a joint session (Byeolah drives)
- **Progress:** append one line per finished task to `reports/PROGRESS.md` (task, commit, test command, result). Team tasks live in GitHub Issues.
- **Tests:** `uv run pytest` (network tests: `uv run pytest -m network`).
- **Git:** explicit `git add <paths>`; raw outputs in `runs/` (ignored), small results in `reports/`; work on a branch, merge to `main` only with passing tests.
- **Ask first** before pushing, creating or closing issues/repos, deleting anything, or spending cloud credit.
