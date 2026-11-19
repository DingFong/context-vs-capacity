# Progress ledger

## Next
- Stage 2 plan `docs/plans/2026-11-19-stage2-plan.md` written after decision 0012 was accepted (2026-11-19; metrics P0/P1, concurrency 1, E1 keeps 4B `oracle-loc`). Branch `progress-2026-11-19` is not pushed, so teammates cannot see the plan until Ting-Feng approves a push/PR. New build items: W2 bundle-in-prompt (no code exists), W3 `oracle-loc` builder (T16), W7 budget projection (T13). H8 attempt 1 on 2026-11-19: G4 stockout; retry Nov 20 and 21.
- H3 is pending after H1/H2. Ting-Feng approved about $1–2 for the H3 GCP run only on 2026-11-18. Stop the VM afterwards. See `1744a10` and the [hardware plan](../docs/plans/2026-11-18-stage2-hardware.md#how-to-take-part).
- Midpoint (T18) submitted 2026-11-18. #27 (CodeScout) and #28 (lit row) merged 2026-11-18. Left: #30 (Stage 1 runner; Ting-Feng checks with Victor first; no re-score now: spans and quality are unchanged, timing columns are provisional and get regenerated once after H7; add that note when merging); G1 PR #22 closed unmerged (`reports/g1.md` only on `t6-harness-spike`). Issue #33 "Stage 2 hardware tests" is open (no results as of 2026-11-19). PR #30 now conflicts with main.
- T10 timing done (`cf77343`, in #27): every task's gpu_s = 14.75 s, the clean 11/8 batch's rate (the 11/6 batch hung). All Stage 1 GPU timings are provisional (L4, 4 workers) until H7. `stage1_summary.csv` on `t11-runner` shows semantic gpu_s = 0 at 93 s latency: ask Siri whether it ran on CPU or did not record GPU time.
- Stage 2 hardware: run tests H1-H8 in `docs/plans/2026-11-18-stage2-hardware.md` (GCP has no 48 GB+ card; plan = vLLM on Insomnia + OpenHands on GCP via tunnel), then decision 0016 (card, measurement rules; CPU retrieval counts as 0 GPU-s with latency reported, no dollar conversion), then semantic/CodeScout re-timing (H7) and the 5-task pilot (G3).

## Done

One line per finished task: task id, commit SHA, test command, result.

Task numbers were shifted by +1 on 2026-10-19 so that task Tn is issue #n. Commit messages before that date use the old numbers.

- T2 b837469 — uv run pytest → 13 passed; -m network test_tokenizer → 1 passed (tokenizers identical)
- T3 73c1405 — uv run pytest → 21 passed; -m network test_pool_shape → passed (pool=313)
- T4 34ca2ff — uv run pytest → 26 passed
- T5 cf10ea1 — uv run pytest → 31 passed
- T6 step 1 8feea08 — uv run pytest → 34 passed, 2 deselected in 0.31s; G1 run pending (GCP)
- review fixes b9a5ef4 — uv run pytest → 45 passed; -m network → 2 passed
- T6 8352fd6 — uv run --frozen pytest → 63 passed, 3 deselected, 5 xfailed; official SWE-bench 4.1.0 completed sympy__sympy-15875 as unresolved (G1 PASS, 65,536-token L4 deviation per 0006); trajectory fixture and report retained; push/issue closure pending approval.
- T12 90a3728 — uv run --frozen pytest → 90 passed, 3 deselected, 5 xfailed; native trajectory reads and per-solver unbudgeted tool scoring implemented; G1 fixture yielded complexes.py:1–480 (corrected by the 2026-11-19 revision below); policy 0007; push/issue closure pending approval.
- T12 revision (review on #24) — — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 127 passed, 4 skipped; no search hits, terminal head/tail and clipped-view tail mapping, G1 fixture = complexes.py 1–243 + 946–1181 (checked against b506169); scoring in cvc.tool_scoring + scripts/score_tool.py
- T9 7ddd34a — envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py → 10 passed; full suite → 56 passed; CLI smoke psf__requests-1142 → valid output (quality evaluation pending).
- T9 determinism fix bcf9560 — envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py → 13 passed; full suite green; CLI on psf__requests-1142 launched with PYTHONHASHSEED 1, 2, random and unset → identical spans (previously differed run to run).
- T11 070940f — uv run pytest --ignore=tests/methods/test_semantic.py → 66 passed (test_semantic.py needs the semantic group); Insomnia full pool: bm25/repomap job 13837381, codescout 13839210+13839264, semantic (Siri's ranked file) 13854282 → 313 tasks each, n_tokens <= 8192, codescout matches decision 0010 (58.7 / 26.0)
- T10 step 1a d23f2f8 — uv run --group bm25 pytest → 59 passed, 3 deselected, 4 xfailed; adapter done, file F1 from published CodeScout-4B runs = 68.52 (paper 68.52); own GPU run pending
- T10 step 1b — — CodeScout-4B on the 313-task pool (fork run_infer, L4) → 313/313, 0 errors; same file set as the published 4B runs on 246/311; see infra/codescout.md
- T10 90ed8d3 — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 71 passed, 4 skipped, 2 deselected; reports/stage1/codescout.ranked.jsonl 313 tasks, 38 empty (decision 0010); Stage 1 file F1 58.7 over 313 (cvc.stage1, before T11)
- T10 timing fix 60f79c3 — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 74 passed, 4 skipped; re-converted codescout ranked files: spans identical to before, latency_s 38.7 s, gpu_s 16.4 s (was 0.007 / 38.7); T11 summary needs re-scoring
- T10 timing batch cf77343 — pytest --ignore=tests/methods/test_semantic.py → 75 passed, 4 skipped (semantic needs sentence_transformers); re-converted ranked files: spans identical, gpu_s 14.752 s for all 313
- CodeScout Stage 1 re-score check — — CodeScout re-scored locally with PR #30's `scripts/pack_and_score.py` on the `t10-codescout` ranked files → quality columns identical to #30, latency_s 0.007→38.7 s, gpu_s 38.7→16.4 s
