# Progress ledger

One line per finished task: task id, commit SHA, test command, result.

Task numbers were shifted by +1 on 2026-10-19 so that task Tn is issue #n. Commit messages before that date use the old numbers.

- T2 b837469 — uv run pytest → 13 passed; -m network test_tokenizer → 1 passed (tokenizers identical)
- T3 73c1405 — uv run pytest → 21 passed; -m network test_pool_shape → passed (pool=313)
- T4 34ca2ff — uv run pytest → 26 passed
- T5 cf10ea1 — uv run pytest → 31 passed
- T6 step 1 8feea08 — uv run pytest → 34 passed, 2 deselected in 0.31s; G1 run pending (GCP)
- review fixes b9a5ef4 — uv run pytest → 45 passed; -m network → 2 passed
- T9 7ddd34a — envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py → 10 passed; uv run --frozen --managed-python --group bm25 pytest → 56 passed, 4 skipped (Aider integration tests run separately), 3 deselected, 2 expected failures (T8/T10). CLI smoke: psf__requests-1142 → 511 nonempty ranked spans, schema/paths/line bounds verified; runs/stage1/repomap.smoke.{pool,ranked}.jsonl (ignored). Local macOS uses Aider 0.86.2 with SciPy 1.17.1 to work around the 1.15.3 Mach-O import error, documented in repomap.py; shared lockfile unchanged. No GPU or LLM API used; full-pool scoring and pinned Linux validation remain for T11/experimental deployment. AI-assisted implementation and tests.
