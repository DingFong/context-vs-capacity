# Progress ledger

## Next
- Midpoint (T18) submitted 2026-11-18. Loose ends: merge #27 (CodeScout) then #30 (Stage 1 runner; no re-score now: spans and quality are unchanged, timing columns are provisional and get regenerated once after H7; add that note when merging #30), #28 (lit row) unmerged; G1 PR #22 closed unmerged (`reports/g1.md` only on `t6-harness-spike`). Waiting on Ting-Feng: push this branch and `t10-codescout`, open issue "Stage 2 hardware tests", approve H3 (~$1-2), confirm decision 0012.
- T10 timing (`t10-codescout`, `60f79c3`): code follows spec §4.6, tests pass. Open fix, needs Ting-Feng's OK first: the 11/6 batch (52 tasks) hung (mean 1.22 tasks running, 315 s idle) so its gpu_s is 24.75 s vs 14.75 s for the clean 11/8 batch (261 tasks); proposal: set all 313 to 14.75 s, note why in `infra/codescout.md`, failing test first. All Stage 1 GPU timings are provisional (L4, 4 workers) until H7. `stage1_summary.csv` on `t11-runner` shows semantic gpu_s = 0 at 93 s latency: ask Siri whether it ran on CPU or did not record GPU time.
- Stage 2 hardware: run tests H1-H8 in `docs/plans/2026-11-18-stage2-hardware.md` (GCP has no 48 GB+ card; plan = vLLM on Insomnia + OpenHands on GCP via tunnel), then decision 0015 (card, measurement rules; CPU retrieval counts as 0 GPU-s with latency reported, no dollar conversion), then semantic/CodeScout re-timing (H7) and the 5-task pilot (G3).

One line per finished task: task id, commit SHA, test command, result.

Task numbers were shifted by +1 on 2026-10-19 so that task Tn is issue #n. Commit messages before that date use the old numbers.

- T2 b837469 — uv run pytest → 13 passed; -m network test_tokenizer → 1 passed (tokenizers identical)
- T3 73c1405 — uv run pytest → 21 passed; -m network test_pool_shape → passed (pool=313)
- T4 34ca2ff — uv run pytest → 26 passed
- T5 cf10ea1 — uv run pytest → 31 passed
- T6 step 1 8feea08 — uv run pytest → 34 passed, 2 deselected in 0.31s; G1 run pending (GCP)
- review fixes b9a5ef4 — uv run pytest → 45 passed; -m network → 2 passed
- T9 7ddd34a — envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py → 10 passed; full suite → 56 passed; CLI smoke psf__requests-1142 → valid output (quality evaluation pending).
- CodeScout Stage 1 re-score check — — CodeScout re-scored locally with PR #30's `scripts/pack_and_score.py` on the `t10-codescout` ranked files → quality columns identical to #30, latency_s 0.007→38.7 s, gpu_s 38.7→16.4 s
