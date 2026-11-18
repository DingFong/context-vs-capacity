# Progress ledger

## Next
- Midpoint report (T18) to the scope of decision 0011: taxonomy, Stage 1 for bm25/semantic/repomap/codescout, G1. The team's draft is `paper/SLLM___Midpoint_Check_Draft_1_0.pdf` (LaTeX source not in the repo); review points given 2026-11-14: fix the RepoMap explanation, compare 68.65 with 69.24 on the same 313 tasks, merge #27 then #30 so `reports/stage1_summary.csv` is on main.
- Ting-Feng decides: push `t10-codescout` (timing fix `60f79c3`, `11cfc0f`) and this branch; ask Siri which GPU semantic ran on. (The budget-matched comparison is now the report's recall-vs-budget sweep, Table V.) Ting-Feng is investigating RepoMap's low recall and the missing-task check. Merge #27 before #30; #30 then re-scores CodeScout.
- After the midpoint: Ting-Feng confirms decision 0012, as amended by 0013 (30B best bundle if budget) and 0014 (one 48 GB GPU, 30B FP8, no BF16 run); then update the spec and midpoint-report wording. Open: which card; current thinking and tests H1-H8 in `docs/plans/2026-11-18-stage2-hardware.md`. GCP check 2026-11-18 in project `cvc-siri-2026` (the only one of Ting-Feng's with Compute on): G4 `g4-standard-24`/`-48` offered in us-central1-b/c/f, us-east4-b/c and more; GPUS_ALL_REGIONS = 1, A100 quota 0, L4 1 per region; G4 create probe 17:17–17:20: us-central1-b/c/f stockout for both -24 and -48 (quota passed); other US regions: -48 quota 0 (GPUS-PER-GPU-FAMILY), -24 configuration_availability; re-probe 18:11 same stockout; H100 spot quota 0; A100 40GB: quota 0 in every region (spot: explicit quota error), standard: resource_availability; nothing created. Alternative found: Insomnia `burst` has A6000/L40S/H100/R6000 (infra/insomnia/NOTES.md on t11-runner) -> vLLM on Insomnia + OpenHands/Docker on a GCP CPU VM via SSH tunnel; feasibility untested; step 1 (`infra/insomnia/split-test/probe.sh`: burst GPUs, queue wait, compute-node internet/SSH out) sent to Siri to run, since Ting-Feng has no VPN client; steps 2-3 (`vllm_setup.sh`, `vllm_serve.sbatch`, rerun G1 on `cvc-dev-l4` via reverse tunnel, ~$1-2) only if step 1 passes. Ask Siri: outcome of the A100 80GB + L4 quota resubmission planned for Oct 22 (issue #1); today L4 = 1/region, GPUS_ALL_REGIONS = 1, A100 = 0 and whether solvers run several agents at once. Then semantic timing fix, CodeScout re-timing on that GPU, 5-task budget pilot.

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
