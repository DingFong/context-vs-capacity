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
- T9 determinism fix bcf9560 — envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py → 13 passed; full suite green; CLI on psf__requests-1142 launched with PYTHONHASHSEED 1, 2, random and unset → identical spans (previously differed run to run).
- T11 070940f — uv run pytest --ignore=tests/methods/test_semantic.py → 66 passed (test_semantic.py needs the semantic group); Insomnia full pool: bm25/repomap job 13837381, codescout 13839210+13839264, semantic (Siri's ranked file) 13854282 → 313 tasks each, n_tokens <= 8192, codescout matches decision 0010 (58.7 / 26.0)
