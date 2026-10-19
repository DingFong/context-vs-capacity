# 0002: Task pool is ContextBench `default` filtered to source == Verified; gold = line ranges

- Status: accepted
- Team review: open until Wed 2026-10-21 on [#19](https://github.com/DingFong/context-vs-capacity/issues/19)
- Date: 2026-10-18 · Decided by: Ting-Feng (on Claude's data check)
- Affects: spec §4.2; src/cvc/tasks.py; data/pool.jsonl, data/subset50.jsonl

## Context
The `contextbench_verified` config turned out to mix sources (174 Verified, 156 Multi, 116 Poly, 54 Pro; 8 languages). Separately, gold `content` disagrees with its line range for 630 of 1,813 spans.

## Decision
Pool = 313 Python tasks with `source == "Verified"`, pinned to dataset revision c2855792. Gold is the `start_line`/`end_line` range re-read from the file at `base_commit`; `content` is ignored, as in ContextBench's own evaluator (`parsers/gold.py`).

## Options considered
- `contextbench_verified` — not Verified-only.
- Gold from `content` — disagrees with ranges and with ContextBench's evaluator.

## Accepted cost
313 tasks instead of 500 for Stage 1 (still enough for confidence intervals).

## Revisit if
ContextBench publishes a new revision or documents a curated subset we should intersect with.
