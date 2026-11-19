# Context vs. Capacity: notes for AI coding assistants

Codex reads this file directly; Claude Code reads it through `CLAUDE.md`. Humans: start with `README.md`.

- **Spec (binding):** `docs/specs/2026-10-17-context-vs-capacity-design.md`. **Plan:** `docs/plans/2026-10-18-midpoint-plan.md`. **Data:** `docs/data.md`.
- **Decisions:** every choice that changes the spec, plan, models, data, compute, or schedule gets a numbered file in `docs/decisions/` copied from `0000-template.md`, plus a line here. Never rewrite an accepted record; supersede it. Index:
  - 0001 Solver pair: Qwen3-4B-Instruct-2507 + Qwen3-Coder-30B-A3B (BF16)
  - 0002 Pool: ContextBench `default`, source == Verified (313, rev c2855792); gold = line ranges
  - 0003 OpenHands harness with 3-day timebox; baseline = `tool`; BM25 Stage-1 only
  - 0004 Timed runs on one A100 80GB; Insomnia for dev/Stage 1; midpoint = plan B
  - 0005 Environment setup shared: everyone does T1; G1 is a joint session (Byeolah drives)
  - 0008 T13 (cost accounting) moves from Byeolah to Victor
  - 0009 CodeScout names: globals count; a missing/wrong class resolves to the one definition of that name in the file (`--strict-names` for the sensitivity check)
  - 0010 CodeScout's empty tasks score 0 in the Stage 1 mean over all 313; answered-only mean reported alongside
- **Context methods** (`src/cvc/methods/<name>.py`): implement only `retrieve(issue, repo)` and follow the file's docstring. Read only the `IssueInput` and the checked-out repo, never gold context, patches or tests. Return ranked, unbounded, repo-relative line ranges; do not truncate to the budget. When the pre-written tests in `tests/methods/test_<name>.py` report `XPASS(strict)`, delete their `pending` marker.
- **Tests:** `uv run pytest` must stay green (network tests: `uv run pytest -m network`). Write a failing test before new behaviour.
- **Progress:** append one line per finished task to `reports/PROGRESS.md` (task, commit, test command, result) and close the task's GitHub issue.
- **Git:** explicit `git add <paths>`; raw outputs in `runs/` (ignored), small results in `reports/`; work on a branch, merge to `main` only with passing tests.
- **Ask first** before pushing, creating or closing issues/repos, deleting anything, or spending cloud credit.
