# 0024: Stage 2 conditions are split between the two VMs, with no condition run twice

- Status: accepted
- Date: 2026-12-14 · Decided by: Ting-Feng Huang; Chun-Yi (Victor) Tsai agreed (relayed by Ting-Feng)
- Affects: decision 0012 (which conditions run), decision 0013 (30B with the best bundle), decision 0023 (its accepted cost said two people may run the same condition), Stage 2 plan Phases 4–5, `infra/gcp/stage2-grid/`.

## Context
Everything, slides included, is due on 2026-12-15, and the team wants comparable numbers by noon that day. On the evening of 2026-12-14 two people each had one CPU VM and one L40S server job: Victor on `cvc-dev-cpu`, Ting-Feng on `cvc-dev-cpu-2` (decision 0023). A VM does one run at a time, because a second run on the same machine changes the wall time and tool time of the first. All six conditions on one VM would have taken about 20 hours.

## Decision
Each condition is run once, by one person. The two sides compare their settings instead of repeating each other's runs.

| Who | VM | Runs (50 Stage 2 tasks each) |
|---|---|---|
| Victor | `cvc-dev-cpu` | 4B `tool`, then 4B `oracle-loc` |
| Ting-Feng | `cvc-dev-cpu-2` | 4B `codescout`, `semantic`, `oracle`, then 30B FP8 `tool` |

- Not run in Stage 2: `bm25` (decision 0012 had it "if time allows") and the 30B with the best 4B bundle (decision 0013). Both are named as future work in the report.
- One run at a time on each VM, each with one solver server at one request at a time (decision 0016). Nothing else runs on a VM during a timed run.
- Runs that `cvc-dev-cpu-2` had already finished before the split (4B `tool`, `oracle-loc` and `bm25` on the first 9 tasks) are kept. The `tool` and `oracle-loc` ones are the cross-check between the two VMs; none of them goes into the main table.

Settings compared on 2026-12-14 (Victor's VM output against `cvc-dev-cpu-2`):

| Item | Result |
|---|---|
| `tool` prompt file (50 rows) | same SHA-256 (`1510f7f93a90…`) |
| `scripts/run_stage2.py`, `src/cvc/{cost,oracle_loc,prompt,stage2_metrics}.py`, `data/subset50.jsonl` | same files as `main` on both sides |
| `src/cvc/infra_check.py` | differs: `cvc-dev-cpu-2` uses the version of branch `stage2-grid-cpu2`, which also counts a solver timeout or a dropped connection as `infra_error`; Victor uses `main` |
| OpenHands fork | `7cf83b8` on both |
| Solver server | vLLM 0.10.2, 65,536-token context, one request at a time, the same 4B model snapshot (`cdbee75f…`) |
| `llm_4b_l40s.json` | same model name, `max_output_tokens` 4096, seed 0; only the relay port differs |
| `swebench-infer` flags | same (`--num-workers 1 --max-attempts 1 --max-retries 0 --max-iterations 100 --workspace docker`) |
| Timing | same definitions: `wall_s` around `swebench-infer`, `setup_s` = total − `wall_s`, server metrics read before and after each run |
| Machine | both VMs are `n2-standard-8` (Intel Cascade Lake) in the same zone |
| GPU speed on two tasks both sides ran (`sympy__sympy-15875`, `pytest-dev__pytest-7432`) | decode time per output token 20.4 and 15.8 ms (Victor) against 19.1 and 16.2 ms |

## Options considered
- Ting-Feng runs all six conditions on `cvc-dev-cpu-2`, so every comparison is on one VM: about 20 hours, which misses the deadline.
- Several runs at a time on one VM, each with its own solver server: built and set aside the same day, because concurrent runs change the times being measured.
- Both sides run `tool` and `oracle` so each side has its own baseline: doubles the work for a check that comparing the settings gives more cheaply.
- Drop `oracle-loc`: it does not enter the cost comparison, but it is the reproduction check against CodeScout's published 4B numbers (decision 0012), and Victor's server job had enough hours left for it.

## Accepted cost
The `tool` baseline and the three bundle conditions come from different VMs and different server jobs. Resolve rate, token counts and solver GPU seconds do not depend on the VM; wall time, tool time and set-up time can, so the paired cost comparisons against `tool` rest on the two VMs being alike. The 9 tasks that both VMs ran with `tool` are the only direct check of that. `bm25` has Stage 1 quality and retrieval cost but no Stage 2 row, and the 30B has no bundle row.

## Revisit if
The tasks run on both VMs show a consistent difference in `tool_time_s`, `setup_s` or `wall_s` between the VMs, or there is time after 2026-12-15 for `bm25` and the 30B bundle run.
