# Progress ledger

## Next
- Midpoint report (T18) to the scope of decision 0011: taxonomy, Stage 1 for bm25/semantic/repomap/codescout, G1.
- Before the Stage 1 table goes in: settle the PR #30 questions (cost columns differ by method, RepoMap's low recall, no check for missing pool tasks), then merge #27 and #30.
- After the midpoint: choose the A100 fallback, then G2, G3, E1.

One line per finished task: task id, commit SHA, test command, result.

Task numbers were shifted by +1 on 2026-10-19 so that task Tn is issue #n. Commit messages before that date use the old numbers.

- T2 b837469 — uv run pytest → 13 passed; -m network test_tokenizer → 1 passed (tokenizers identical)
- T3 73c1405 — uv run pytest → 21 passed; -m network test_pool_shape → passed (pool=313)
- T4 34ca2ff — uv run pytest → 26 passed
- T5 cf10ea1 — uv run pytest → 31 passed
- T6 step 1 8feea08 — uv run pytest → 34 passed, 2 deselected in 0.31s; G1 run pending (GCP)
- review fixes b9a5ef4 — uv run pytest → 45 passed; -m network → 2 passed
- T9 7ddd34a — envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py → 10 passed; full suite → 56 passed; CLI smoke psf__requests-1142 → valid output (quality evaluation pending).
