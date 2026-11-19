# 0012: Stage 2 is a focused cost study on the 4B solver; the 30B is one FP8 reference point

- Status: accepted
- Date: 2026-11-14, accepted 2026-11-19 · Decided by: the team, in the midpoint report draft (`paper/SLLM___Midpoint_Check_Draft_1_0.pdf`, §IV-C, Tables IV and V), after the instructor check-in; confirmed by Ting-Feng on 2026-11-19 with the metrics and E1 sections added
- Affects: spec §4.3 run counts (2 solvers × 5 conditions, 600 runs), §4.5 metrics, §4.6 cost, §4.7 compute; hardware test H5 (what the run logging captures); decisions 0001 (30B in BF16) and 0003 (BM25 Stage 1 only); amended by 0013 (30B best bundle) and 0014 (no BF16 run, 64K context); plan "After the midpoint"

## Context
The spec's Stage 2 is 2 solvers × 5 conditions × 50 tasks plus 100 `oracle-loc` runs (600 agent runs). There is still no A100 80GB (decision 0004), the cloud credit is about $400 across four accounts, and the midpoint check-in with the instructor pointed toward a smaller study that answers the main cost question.

## Decision
- **Solver:** Qwen3-4B-Instruct-2507 only, as an agentic OpenHands solver (up to 100 steps). The bundle is prepended to the issue; the solver may still inspect other code.
- **Conditions on the same 50 tasks** (`data/subset50.jsonl`): `tool` (control), semantic, CodeScout, `oracle` (gold context, upper bound), and BM25 if time allows. RepoMap does not enter Stage 2.
- **Bundles** are reused from Stage 1, so only one model is on the GPU at a time.
- **Serving:** identical for every condition and both solvers: 65,536-token context, BF16 KV cache, vLLM prefix caching on (the vLLM default), seed 0, concurrency 1. Every run logs its full serving configuration.
- **Metrics:** see "Metrics" below. The headline is still cost per resolved task = Σ(retrieval cost + solver cost) over the 50 tasks ÷ resolved tasks, in GPU-seconds, but it is reported next to a memory-aware cost and next to quality measures that every task has.
- **30B reference:** Qwen3-Coder-30B-A3B-Instruct in the official FP8 checkpoint, `tool` condition, run after the 4B grid. Decision 0014 replaced the BF16 accuracy check: our 30B FP8 `tool` resolve rate, with its 95% CI, is compared with the BF16 45.2% that CodeScout reports. Decision 0013 adds one more 30B condition, the best 4B bundle, on the same tasks, if the budget pilot allows. If the budget is short: 10–15 tasks, or CodeScout's published numbers, clearly labeled.
- **E1 reproduction, 4B only (Ting-Feng, 2026-11-19):** the 4B also runs `oracle-loc` on the same 50 tasks: the gold files, modules and functions, parsed from the gold patch, added to the prompt in CodeScout's format (spec §4.3). Together with the 4B `tool` runs, which E1 and Stage 2 share, this is checked against the 4B rows of CodeScout Table 6. No 30B `oracle-loc`. The `oracle-loc` prompt builder does not exist yet (T16; `infra/RUNBOOK.md` on `t16-tool-pilot` assigns it to a teammate). Its prompt must equal the `tool` prompt except for the added locations.
- **Order:** a 5-task budget pilot (`tool`, `oracle`) first, to project the cost of the grid and to check that every P0 metric below is logged. Then the 4B: `tool` first (its resolve rate against the published 13.4% is the first harness check), then `oracle-loc` and the bundle conditions, then the 30B.

## Metrics (added 2026-11-19, Ting-Feng with Claude)
Two reasons to go beyond GPU-seconds and resolve rate:
- The 30B is a mixture-of-experts model with about 3.3B active parameters per token, close to the 4B's 4B; in FP8 it also reads fewer bytes per token. GPU-seconds per token may therefore be similar for the two solvers, or lower for the 30B. Their real difference is memory: the 30B needs a 48 GB card, while the 4B fits a 24 GB card.
- Each condition resolves only about 7–10 of 50 tasks, so resolve rate alone cannot separate conditions. Measures that every task has, resolved or not, give paired comparisons more power.

**Must have (P0).** Without these, the study cannot answer its question. Items 1–4 come from logs that every run must save, and item 2 must be built into the run logging (hardware test H5) before the 5-task pilot, because vLLM's server-side timings cannot be recovered afterwards. Items 5–7 are computed after the runs from saved outputs.

| # | Metric | Definition | Source |
|---|---|---|---|
| 1 | Resolve rate | Official SWE-bench harness | per-instance `report.json` |
| 2 | Cost per task and per resolved task, GPU-seconds | Retrieval GPU-seconds + solver GPU-seconds (the hardware plan's rule: sum of vLLM server-side time over the task's requests). Retrieval counts only the per-task (online) cost; one-off index building is reported separately. CPU retrieval (BM25) counts 0 GPU-seconds with its latency shown. `oracle` counts 0 and is labeled as not achievable in practice | Stage 1 outputs, vLLM metrics |
| 3 | Tokens, steps, wall time | Input tokens (bundle tokens shown separately), output tokens, agent steps, end-to-end wall time (queue wait and infrastructure reruns excluded and counted separately) | OpenHands output, Stage 1 bundle |
| 4 | Memory footprint and memory-time | Runs use concurrency 1 (one agent per GPU at a time, Ting-Feng 2026-11-19); higher concurrency only if time allows (P1 item 2). Footprint = model weights + the task's peak KV cache + fixed overhead, in GB. Peak KV = the longest request of the task (prompt + output tokens) × KV bytes per token (144 KiB for the 4B, 96 KiB for the 30B, decision 0014); vLLM's KV-usage gauge is only a cross-check, because polling can miss the peak. Memory-time is reported two ways, per task and per resolved task: footprint × solver GPU-seconds (GB·s, primary: what a shared, busy server pays) and footprint × wall time (what a concurrency-1 run actually holds, including the time the agent's tools run) | token counts, model config, serving config |
| 5 | Patch location | File-level and function-level F1 between the locations the model's patch edits and the gold patch's locations, with CodeScout's evaluation method (as in the T10 file-F1 check), so the numbers are comparable with CodeScout's published F1. No patch scores 0 | Model patch vs gold locations (`OpenHands/SWE-bench_Verified-locagent`) |
| 6 | Partial test pass | Fraction of FAIL_TO_PASS tests that pass; number of PASS_TO_PASS tests broken. No patch, or a patch that does not apply, scores 0 passed | per-instance `report.json` |
| 7 | Automatic failure type | One per unresolved task: no patch; patch does not apply; step or context limit; wrong file (file F1 = 0); right file, wrong fix | items 5–6, OpenHands output |

Statistics: every comparison is paired on the same tasks. **Primary comparisons, fixed before the runs:** each bundle condition against `tool` on the 4B, for resolve rate (McNemar's test) and for cost per resolved task in GPU-seconds and in memory-time (paired bootstrap 95% intervals), with a Holm correction across these comparisons. Everything else (items 3, 5–7 and all P1 items) is reported descriptively with paired bootstrap 95% intervals and is not used to claim significance.

**Nice to have (P1), in this order.** None of them may delay the 4B grid. Items 1, 3 and 4 need only the saved outputs, so they can be added after the runs; item 2 needs its own runs.

| # | Metric | Extra work |
|---|---|---|
| 1 | Steps and tokens before the first edit (how much exploration a bundle saves) | Trajectory parser from T12 (PR #24, not yet merged) |
| 2 | Throughput: tasks per GPU-hour at the largest concurrency that fits on one card. If it is run, weights in item P0-4 are shared: weights ÷ concurrency per task | A concurrency sweep (1, 2, 4, 8 agents) per solver, about half a day to a day of Insomnia time; no credit |
| 3 | Dollar estimate on the cheapest card that fits each solver (L4 for the 4B, a 48 GB card for the 30B) | Arithmetic only. Labeled a proxy, because the time is measured on the timed card, not on that card |
| 4 | Prefill vs decode GPU time | vLLM metrics, if H2 shows they are split |
| 5 | Hand-read failure trajectories, about 10 per solver | Reading time |

## Options considered
- The spec's full matrix (2 × 5 × 50 + 100 runs): does not fit the credit without an A100, and most of its runs serve RQ2 (gap closed), which this study no longer centres on.
- 4B only, no 30B: loses the capacity comparison that motivates the project.
- 30B in BF16 (decision 0001): needs ~60 GB of weights, so an A100 80GB; FP8 (~30 GB) fits smaller GPUs.
- E1 with no extra runs (only the 4B `tool` rate against the published 13.4%): saves 50 runs, but 50 tasks give a 95% interval of about ±10 points, so it catches only large harness errors and cannot reproduce Table 6's gain from gold locations.

## Accepted cost
- RQ2 (`gap_closed`) is no longer measured as designed; any capacity comparison rests on one 30B point, possibly from published numbers.
- The 30B is a quantized deployment, not the exact model of decision 0001.
- With 50 tasks and a 13–20% resolve rate, each condition resolves only about 7–10 tasks, so small differences are inconclusive.
- E1's `oracle-loc` adds 50 4B runs (4B total: 250–300 with BM25) and needs the `oracle-loc` prompt builder before it can run. The 30B rows of Table 6 are not reproduced.

## Revisit if
An A100 80GB becomes available with enough credit for both solvers, or the 5-task pilot shows the 4B grid itself does not fit the budget.
