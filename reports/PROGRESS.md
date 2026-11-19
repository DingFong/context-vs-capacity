# Progress ledger

One line per finished task: task id, commit SHA, test command, result.

Task numbers were shifted by +1 on 2026-10-19 so that task Tn is issue #n. Commit messages before that date use the old numbers.

- T2 b837469 — uv run pytest → 13 passed; -m network test_tokenizer → 1 passed (tokenizers identical)
- T3 73c1405 — uv run pytest → 21 passed; -m network test_pool_shape → passed (pool=313)
- T4 34ca2ff — uv run pytest → 26 passed
- T5 cf10ea1 — uv run pytest → 31 passed
- T6 step 1 8feea08 — uv run pytest → 34 passed, 2 deselected in 0.31s; G1 run pending (GCP)
- review fixes b9a5ef4 — uv run pytest → 45 passed; -m network → 2 passed
- T9 7ddd34a — envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py → 10 passed; full suite → 56 passed; CLI smoke psf__requests-1142 → valid output (quality evaluation pending).
- T10 step 1a d23f2f8 — uv run --group bm25 pytest → 59 passed, 3 deselected, 4 xfailed; adapter done, file F1 from published CodeScout-4B runs = 68.52 (paper 68.52); own GPU run pending
- T10 step 1b — — CodeScout-4B on the 313-task pool (fork run_infer, L4) → 313/313, 0 errors; same file set as the published 4B runs on 246/311; see infra/codescout.md
- T10 90ed8d3 — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 71 passed, 4 skipped, 2 deselected; reports/stage1/codescout.ranked.jsonl 313 tasks, 38 empty (decision 0010); Stage 1 file F1 58.7 over 313 (cvc.stage1, before T11)
- T10 timing fix 60f79c3 — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 74 passed, 4 skipped; re-converted codescout ranked files: spans identical to before, latency_s 38.7 s, gpu_s 16.4 s (was 0.007 / 38.7); T11 summary needs re-scoring
- T10 timing batch cf77343 — pytest --ignore=tests/methods/test_semantic.py → 75 passed, 4 skipped (semantic needs sentence_transformers); re-converted ranked files: spans identical, gpu_s 14.752 s for all 313
