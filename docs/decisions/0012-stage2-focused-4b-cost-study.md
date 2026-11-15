# 0012: Stage 2 is a focused cost study on the 4B solver; the 30B is one FP8 reference point

- Status: proposed
- Date: 2026-11-14 · Decided by: the team, in the midpoint report draft (`paper/SLLM___Midpoint_Check_Draft_1_0.pdf`, §IV-C, Tables IV and V), after the instructor check-in; Ting-Feng to confirm
- Affects: spec §4.3 run counts (2 solvers × 5 conditions, 600 runs), §4.6 cost, §4.7 compute; decisions 0001 (30B in BF16) and 0003 (BM25 Stage 1 only); plan "After the midpoint"

## Context
The spec's Stage 2 is 2 solvers × 5 conditions × 50 tasks plus 100 `oracle-loc` runs (600 agent runs). There is still no A100 80GB (decision 0004), the cloud credit is about $400 across four accounts, and the midpoint check-in with the instructor pointed toward a smaller study that answers the main cost question.

## Decision
- **Solver:** Qwen3-4B-Instruct-2507 only, as an agentic OpenHands solver (up to 100 steps). The bundle is prepended to the issue; the solver may still inspect other code.
- **Conditions on the same 50 tasks:** `tool` (control), semantic, CodeScout, `oracle` (gold context, upper bound), and BM25 if time allows. RepoMap does not enter Stage 2.
- **Bundles** are reused from Stage 1, so only one model is on the GPU at a time.
- **Metric:** cost per resolved task = Σ(retrieval cost + solver cost) over the 50 tasks ÷ resolved tasks, in GPU-seconds, with tokens, steps, peak GPU memory and number of GPUs.
- **30B reference:** Qwen3-Coder-30B-A3B-Instruct in the official FP8 checkpoint, `tool` condition only, run after the 4B grid. Its accuracy is checked against BF16 on a few tasks. If the budget is short: 10–15 tasks, or CodeScout's published numbers, clearly labeled.
- **Order:** a 5-task budget pilot (`tool`, `oracle`) first, to project the cost of the grid.

## Options considered
- The spec's full matrix (2 × 5 × 50 + 100 runs): does not fit the credit without an A100, and most of its runs serve RQ2 (gap closed), which this study no longer centres on.
- 4B only, no 30B: loses the capacity comparison that motivates the project.
- 30B in BF16 (decision 0001): needs ~60 GB of weights, so an A100 80GB; FP8 (~30 GB) fits smaller GPUs.

## Accepted cost
- RQ2 (`gap_closed`) is no longer measured as designed; any capacity comparison rests on one 30B point, possibly from published numbers.
- The 30B is a quantized deployment, not the exact model of decision 0001.
- With 50 tasks and a 13–20% resolve rate, each condition resolves only about 7–10 tasks, so small differences are inconclusive.

## Revisit if
An A100 80GB becomes available with enough credit for both solvers, or the 5-task pilot shows the 4B grid itself does not fit the budget.
