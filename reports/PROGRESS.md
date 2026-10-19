# Progress ledger

One line per finished task: task id, commit SHA, test command, result.

- T1 b837469 — uv run pytest → 13 passed; -m network test_tokenizer → 1 passed (tokenizers identical)
- T2 73c1405 — uv run pytest → 21 passed; -m network test_pool_shape → passed (pool=313)
- T3 34ca2ff — uv run pytest → 26 passed
- T4 cf10ea1 — uv run pytest → 31 passed
- T5 step 1 8feea08 — uv run pytest → 34 passed, 2 deselected in 0.31s; G1 run pending (GCP)
- review fixes b9a5ef4 — uv run pytest → 45 passed; -m network → 2 passed
