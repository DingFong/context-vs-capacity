# Context vs. Capacity: notes for AI coding assistants

Codex reads this file directly; Claude Code reads it through `CLAUDE.md`. Humans: start with `README.md`.

- **Spec (binding):** `docs/specs/2026-10-17-context-vs-capacity-design.md`. **Plans:** `docs/plans/2026-10-18-midpoint-plan.md` (to the midpoint), `docs/plans/2026-11-19-stage2-plan.md` (Stage 2). **Data:** `docs/data.md`.
- **Decisions:** every choice that changes the spec, plan, models, data, compute, or schedule gets a numbered file in `docs/decisions/` copied from `0000-template.md`, plus a line here. Never rewrite an accepted record; supersede it. Index:
  - 0001 Solver pair: Qwen3-4B-Instruct-2507 + Qwen3-Coder-30B-A3B (BF16)
  - 0002 Pool: ContextBench `default`, source == Verified (313, rev c2855792); gold = line ranges
  - 0003 OpenHands harness with 3-day timebox; baseline = `tool`; BM25 Stage-1 only
  - 0004 Timed runs on one A100 80GB; Insomnia for dev/Stage 1; midpoint = plan B (midpoint scope superseded by 0011; A100 80GB superseded by 0014)
  - 0005 Environment setup shared: everyone does T1; G1 is a joint session (Byeolah drives)
  - 0008 T13 (cost accounting) moves from Byeolah to Victor
  - 0009 CodeScout names: globals count; a missing/wrong class resolves to the one definition of that name in the file (`--strict-names` for the sensitivity check)
  - 0010 CodeScout's empty tasks score 0 in the Stage 1 mean over all 313; answered-only mean reported alongside
  - 0011 Midpoint = taxonomy + Stage 1 for the four bundle methods + G1; G2, G3, E1, `tool` row and T13 move after the midpoint
  - 0012 Stage 2 = 4B-only cost study (tool, semantic, CodeScout, oracle, BM25 if time; no RepoMap) + one 30B FP8 `tool` reference; metrics split into must-have (P0) and nice-to-have (P1); E1 keeps 4B `oracle-loc` (50 runs)
  - 0013 The 30B also runs with the best 4B bundle (rule fixed before the 4B grid), same tasks as 30B `tool`, only if the budget pilot allows
  - 0014 Stage 2 fits one 48 GB GPU (L40S preferred): 4B BF16 + 30B FP8, 64K context, no 30B BF16 run (FP8 checked against CodeScout's published 45.2%)
  - 0015 (proposed; superseded by 0016) If H1/H3 fail and no GCP G4 by 2026-11-22: Stage 2 = 4B only on GCP L4; 30B only as the published 45.2%
  - 0016 Timed GPU = Insomnia L40S 46 GB + GCP CPU VM via tunnel; vLLM 0.10.2 / transformers<5 / 64K ctx / max_output_tokens 4096; measurement rules fixed (supersedes 0015)
  - 0017 Re-time all four retrieval methods on all 313 tasks on the chosen card (quality and bundles stay from Stage 1); semantic index build counts per task; W1 splits run time into solver GPU / VM tool / other (card picked in 0016: Insomnia L40S; the 313-task part is replaced by 0025)
  - [0018](docs/decisions/0018-h6-g3-pilot-spend-cap.md) H6 and the five-task G3 pilot have a combined US$2 GCP spending cap; wait for the L40S before starting the CPU VM.
  - [0019](docs/decisions/0019-pilot-tunnel-access.md) Ting-Feng approved a temporary, restricted tunnel key for the December 8 H6 and G3 pilot.
  - [0020](docs/decisions/0020-one-30b-tool-task-before-grid.md) Run one 30B tool task on Django before the full grid.
  - [0021](docs/decisions/0021-30b-django-tunnel.md) Use a restricted temporary tunnel key for that single Django run.
  - [0022](docs/decisions/0022-no-full-grid-cap-shared-credit.md) No US$12 full-grid cap; Stage 2 spending is bounded by the team's shared course credit (total 300 per Ting-Feng).
  - [0023](docs/decisions/0023-second-cpu-vm-for-stage2.md) Ting-Feng runs Stage 2 on a second CPU VM (`cvc-dev-cpu-2`, a copy of the first) with its own temporary restricted tunnel key; the shared VM is left to Chun-Yi.
  - [0024](docs/decisions/0024-stage2-split-no-duplicate-conditions.md) Stage 2 is split with no condition run twice: Victor runs 4B `tool` and `oracle-loc` on `cvc-dev-cpu`; Ting-Feng runs 4B `codescout`, `semantic`, `oracle` and then 30B `tool` on `cvc-dev-cpu-2`; one run at a time per VM; no `bm25` and no 30B bundle run in Stage 2 (that last part is replaced by 0026).
  - [0025](docs/decisions/0025-retime-on-50-tasks-only.md) Retrieval re-timing stays at the 50 Stage 2 tasks (no 313-task re-timing before the deadline); the Stage 1 table is labelled quality on 313, timing on 50.
  - [0026](docs/decisions/0026-add-4b-bm25-and-30b-codescout.md) Stage 2 adds two runs by Chun-Yi on `cvc-dev-cpu`: 4B `bm25` after `oracle-loc`, and 30B `codescout` on a new 30B server job; 30B `tool` stays with Ting-Feng; if only one 30B server gets a card, `tool` comes first (the 30B `codescout` part is replaced by 0027).
  - [0027](docs/decisions/0027-30b-codescout-on-cpu2-after-tool.md) 30B `codescout` runs on `cvc-dev-cpu-2` on Ting-Feng's 30B server job, right after 30B `tool` and in the same task order; Chun-Yi does not run it; if the job ends at 17:32 EST on 2026-12-15 before all 50 tasks are done, the two 30B rows are compared on the tasks both have.
- **Context methods** (`src/cvc/methods/<name>.py`): implement only `retrieve(issue, repo)` and follow the file's docstring. Read only the `IssueInput` and the checked-out repo, never gold context, patches or tests. Return ranked, unbounded, repo-relative line ranges; do not truncate to the budget. When the pre-written tests in `tests/methods/test_<name>.py` report `XPASS(strict)`, delete their `pending` marker.
- **Tests:** `uv run pytest` must stay green (network tests: `uv run pytest -m network`). Write a failing test before new behaviour.
- **Progress:** start a resumed session with [the progress ledger](reports/PROGRESS.md), especially its current `Next` section and latest handoff. Append one line per finished task (task, commit, test command, result) and close the task's GitHub issue with authorization.
- **Git:** explicit `git add <paths>`; raw outputs in `runs/` (ignored), small results in `reports/`; work on a branch, merge to `main` only with passing tests.
- **Ask first** before pushing, creating or closing issues/repos, deleting anything, or spending cloud credit.
