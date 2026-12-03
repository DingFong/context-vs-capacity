# Progress ledger

## Next
- Once the planned hardware checks and budget pilot are complete, run the Stage 2 solvers on the same [50 tasks](../data/subset50.jsonl) and report how many each configuration resolves.
- Stage 2 plan `docs/plans/2026-11-19-stage2-plan.md` written after decision 0012 was accepted (2026-11-19; metrics P0/P1, concurrency 1, E1 keeps 4B `oracle-loc`). Merged to `main` in PR #34 (2dde7c4, 2026-11-19). Open: W3 owner (Ting-Feng or Byeolah, T16). Remaining build items: W3 `oracle-loc` builder (T16), W4 infra-failure check, W7 budget projection CLI (`scripts/estimate_budget.py`, T13); W1 (`src/cvc/cost.py`) and W2 (`src/cvc/prompt.py`) are implemented. H8 attempt 1 on 2026-11-19: G4 stockout (no longer needed after H1–H4).
- H1 (2026-11-19, Siri), H2 (2026-11-23, Siri), H3 (2026-12-01, Byeolah), and H4 (2026-12-02, Ting-Feng) all passed in issue #33. Decision 0016 accepted (2026-12-02): Stage 2 and Stage 1 re-timing lock onto Insomnia L40S (`--gres=gpu:l40s:1`) + GCP CPU VM (`cvc-dev-cpu`), vLLM 0.10.2 / `transformers<5` (`4.57.6`), `max_output_tokens: 4096` (decision 0015 superseded). Next: W3 (`oracle-loc`), W4 (infra failure check), W7 (`scripts/estimate_budget.py`), Gate G3 (5-task pilot), then Phases 4–5 and W6/H7.
- Midpoint (T18) submitted 2026-11-18. #27 (CodeScout) and #28 (lit row) merged 2026-11-18. #30 (Stage 1 runner) merged 2026-11-19 with the provisional-timing note; timing columns get regenerated once after H7 (W6). G1 PR #22 closed unmerged (`reports/g1.md` only on `t6-harness-spike`). Issue #33 "Stage 2 hardware tests" is open with H1–H4 results posted. Left: #24 and #23 — the 11/8 review items were applied by Ting-Feng with Claude on 2026-11-19 (#24 f9ad3be, #23 46d7656, main merged in); review requested from Byeolah on #24 and #23 (comments 2026-11-19, both MERGEABLE); merge #24 before #23 after her review.
- T10 timing done (`cf77343`, in #27): every task's gpu_s = 14.75 s, the clean 11/8 batch's rate (the 11/6 batch hung). All Stage 1 GPU timings are provisional (L4, 4 workers) until H7. `stage1_summary.csv` on `t11-runner` shows semantic gpu_s = 0 at 93 s latency: ask Siri whether it ran on CPU or did not record GPU time. Cause found: semantic.retrieve() never returned GPU seconds; fix in PR #35, waiting for Siri (GPU or CPU? index time in or out?).
- Stage 2 hardware: run tests H1-H8 in `docs/plans/2026-11-18-stage2-hardware.md` (GCP has no 48 GB+ card; plan = vLLM on Insomnia + OpenHands on GCP via tunnel), then decision 0016 (card, measurement rules; CPU retrieval counts as 0 GPU-s with latency reported, no dollar conversion), then semantic/CodeScout re-timing (H7) and the 5-task pilot (G3).

- Pre-plan check 2026-11-19 (before the team meeting on the Stage 2 plan): Stage 1 quality columns and the taxonomy are fine. Loose ends: #24/#23 (Byeolah), #35 and issue #17 (Siri: taxonomy done?), `reports/g1.md` only on `t6-harness-spike` (move to main? ask at the meeting), and `stage1_summary.csv` timing columns are stale (CodeScout row predates cf77343; semantic gpu_s 0), so do not quote them before W6.

## Done
- H4 + Decision 0016 + W1 (`src/cvc/cost.py`) + W2 (`src/cvc/prompt.py`) (`review-remaining-tasks-h3`) — `.venv/bin/pytest --ignore=tests/methods/test_semantic.py -q` → 112 passed, 5 skipped, 2 deselected (11 W1 cost/metrics tests + 5 W2 prompt tests; H4 posted to issue #33)
- Experiment 3 (analysis commit `3357797`) supports using the fixed 50 tasks for paired Stage 2 runs. On both 313 and 50 tasks, file F1 ranked CodeScout > Semantic > BM25, and line recall ranked Semantic > BM25 > CodeScout. All three recovered fewer relevant lines on average on the 50. RepoMap has a full-pool score only. Solver success will be measured in Stage 2. [Four-method HTML report](stage1_subset50_comparison.html) · [Semantic and BM25 results and reproduction command](stage1_subset50_comparison.md). Verified with `uv run --offline --frozen --group bm25 --group semantic pytest -q` (100 passed, 5 skipped, 3 deselected).
- T11 Stage 1 runner merged 06085d3 (PR #30, issue #11 closed) — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py on main → 85 passed, 5 skipped; stage1_summary.csv timing columns provisional until H7
- Main merged into PR branches #30 664a454, #24 0c9fb7a, #23 1f29abc (list conflicts in AGENTS.md / PROGRESS.md, both sides kept) — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 85 / 116 / 116 passed; GitHub: all three MERGEABLE (2026-11-19)
- Stale issues #19, #18, #6, #1 closed with a reason (2026-11-19); #17 left open for Siri
- semantic GPU seconds (PR #35) — — uv run --group semantic --group bm25 pytest → 89 passed, 5 skipped; new test failed before the fix (2026-11-19)
- #24 review fixes f9ad3be + #23 follow-up 46d7656 — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 136 passed, 5 skipped (both branches); G1 re-scored with scripts/score_tool.py → complexes.py 1–243 + 946–1181, 3910 tokens, all scores 0 (2026-11-19)
- Decision 0012 accepted + Stage 2 plan 2dde7c4 — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 76 passed, 4 skipped (docs only)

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
- T10 step 1a d23f2f8 — uv run --group bm25 pytest → 59 passed, 3 deselected, 4 xfailed; adapter done, file F1 from published CodeScout-4B runs = 68.52 (paper 68.52); own GPU run pending
- T10 step 1b — — CodeScout-4B on the 313-task pool (fork run_infer, L4) → 313/313, 0 errors; same file set as the published 4B runs on 246/311; see infra/codescout.md
- T10 90ed8d3 — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 71 passed, 4 skipped, 2 deselected; reports/stage1/codescout.ranked.jsonl 313 tasks, 38 empty (decision 0010); Stage 1 file F1 58.7 over 313 (cvc.stage1, before T11)
- T10 timing fix 60f79c3 — uv run --group bm25 pytest --ignore=tests/methods/test_semantic.py → 74 passed, 4 skipped; re-converted codescout ranked files: spans identical to before, latency_s 38.7 s, gpu_s 16.4 s (was 0.007 / 38.7); T11 summary needs re-scoring
- T10 timing batch cf77343 — pytest --ignore=tests/methods/test_semantic.py → 75 passed, 4 skipped (semantic needs sentence_transformers); re-converted ranked files: spans identical, gpu_s 14.752 s for all 313
- CodeScout Stage 1 re-score check — — CodeScout re-scored locally with PR #30's `scripts/pack_and_score.py` on the `t10-codescout` ranked files → quality columns identical to #30, latency_s 0.007→38.7 s, gpu_s 38.7→16.4 s
- Team status page for the Nov 21 meeting + decision 0017 — — `reports/2026-11-21-team-status.html` (research questions, Stage 1 results, all experiments with owner / Siri runs on Insomnia, final metrics); HTML tag check passed, screenshots checked
