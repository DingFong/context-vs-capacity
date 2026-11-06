# Progress ledger

One line per finished task: task id, commit SHA, test command, result.

Task numbers were shifted by +1 on 2026-10-19 so that task Tn is issue #n. Commit messages before that date use the old numbers.

- T2 b837469 — uv run pytest → 13 passed; -m network test_tokenizer → 1 passed (tokenizers identical)
- T3 73c1405 — uv run pytest → 21 passed; -m network test_pool_shape → passed (pool=313)
- T4 34ca2ff — uv run pytest → 26 passed
- T5 cf10ea1 — uv run pytest → 31 passed
- T6 step 1 8feea08 — uv run pytest → 34 passed, 2 deselected in 0.31s; G1 run pending (GCP)
- review fixes b9a5ef4 — uv run pytest → 45 passed; -m network → 2 passed
- T6 8352fd6 — uv run --frozen pytest → 63 passed, 3 deselected, 5 xfailed; official SWE-bench 4.1.0 completed sympy__sympy-15875 as unresolved (G1 PASS, 65,536-token L4 deviation per 0006); trajectory fixture and report retained; push/issue closure pending approval.
- T12 90a3728 — uv run --frozen pytest → 90 passed, 3 deselected, 5 xfailed; native trajectory reads and per-solver unbudgeted tool scoring implemented; G1 fixture yields complexes.py:1–480; policy 0007; push/issue closure pending approval.

- G1 saved-trajectory scoring integration review; commit: this documentation commit; `uv run python scripts/pack_and_score.py --tool-manifest runs/g1-scoring-review/manifest.jsonl --repos-dir runs/repos --out runs/g1-scoring-review/scores.jsonl --summary runs/g1-scoring-review/summary.csv`; PASS (exit 0), independent numbered-view and pinned-gold checks passed; see reports/g1-scoring-review.md.
- T16 selection preparation (batch not launched); commit: this documentation commit; prior `python3 -B` subset/preflight checks passed; `git diff --check` passed; see reports/e1_4b_tool_preflight.md.
