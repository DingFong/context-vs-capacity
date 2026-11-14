# Progress ledger

## Next
- Midpoint report (T18) to the scope of decision 0011: taxonomy, Stage 1 for bm25/semantic/repomap/codescout, G1. Stage 1 section drafted in `paper/midpoint-stage1.md` (one reader pass done); still open there: an equal-budget (~400-token) row and the RepoMap check.
- Ting-Feng decides: push `t10-codescout` (timing fix `60f79c3`, `11cfc0f`) and this branch; ask Siri which GPU semantic ran on; whether to add a ~512-token budget-matched comparison. Ting-Feng is investigating RepoMap's low recall and the missing-task check. Merge #27 before #30; #30 then re-scores CodeScout.
- After the midpoint: semantic timing fix and CodeScout timing on the A100; choose the A100 fallback, then G2, G3, E1.

One line per finished task: task id, commit SHA, test command, result.

Task numbers were shifted by +1 on 2026-10-19 so that task Tn is issue #n. Commit messages before that date use the old numbers.

- T2 b837469 — uv run pytest → 13 passed; -m network test_tokenizer → 1 passed (tokenizers identical)
- T3 73c1405 — uv run pytest → 21 passed; -m network test_pool_shape → passed (pool=313)
- T4 34ca2ff — uv run pytest → 26 passed
- T5 cf10ea1 — uv run pytest → 31 passed
- T6 step 1 8feea08 — uv run pytest → 34 passed, 2 deselected in 0.31s; G1 run pending (GCP)
- review fixes b9a5ef4 — uv run pytest → 45 passed; -m network → 2 passed
- T9 7ddd34a — envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py → 10 passed; full suite → 56 passed; CLI smoke psf__requests-1142 → valid output (quality evaluation pending).
- T18 Stage 1 section draft — — CodeScout re-scored locally with PR #30's `scripts/pack_and_score.py` on the `t10-codescout` ranked files → quality columns identical to #30, latency_s 0.007→38.7 s, gpu_s 38.7→16.4 s
