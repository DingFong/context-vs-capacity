# Pre-formal Stage 2 `semantic` run, 4B solver (partial: 33 of 50 tasks recorded)

**Not a formal result.** Under decision 0024 (branch `stage2-grid-cpu2`), the formal 4B `semantic` condition is run once, by Ting-Feng on `cvc-dev-cpu-2`. This is an earlier pre-run by Siri (xd2179) on 2026-12-12, shared so the pipeline, timings and failure modes can be checked against the formal run. It was not coordinated with that split and must not be merged into the formal grid without Ting-Feng's agreement.

## Setup
- Solver: `Qwen/Qwen3-4B-Instruct-2507`, vLLM 0.10.2 on an Insomnia L40S (job 14377853, node ins059), `--max-model-len 65536 --max-num-seqs 1 --dtype bfloat16 --seed 0`; one task at a time, nothing else on that GPU.
- Agent: OpenHands benchmarks commit `7cf83b8`, `--max-iterations 100`, `max_output_tokens 4096`; GCP VM `cvc-dev-cpu` (n2-standard-8); official SWE-bench scorer. Repo at `8c0339c` (main after PR #42).
- Context: `semantic` bundles packed (8,192-token budget, 4B tokenizer) from the **L40S re-run ranking** (PR #43, job 14316821), which Siri confirmed as the bundle source. Bundle file SHA-256 `a7656fd23c1f24323f380ae79d6a2381608184935e51a941e524ed459dc7b169`.
- Tasks in manifest order (`data/subset50.jsonl`), no selection. VM billed about 3.05 h (about US$1.30 at US$0.4277/h; an estimate, not read from the bill).

## What was recorded
| Group | Tasks |
|---|---|
| Recorded (33) | 29 `ok` (8 resolved), 3 `context_limit`, 1 `crash` |
| Attempted, no record (5) | matplotlib-23314, scikit-learn-14087, matplotlib-22871: the official scorer crashed while building the evaluation Docker image (patches saved; need re-scoring only). sphinx-7462: no OpenHands output. django-13925: interrupted when the vLLM job reached its 3 h limit (infra error; needs a re-run) |
| Not attempted (12) | sympy-13798, django-16819, xarray-3095, django-15572, pylint-8898, astropy-13398, xarray-3993, xarray-4695, django-13513, django-16502, django-13449, sphinx-7748 |

`context_limit`: matplotlib__matplotlib-24177, sphinx-doc__sphinx-8721, sympy__sympy-24539. `crash` (reached 100 steps): sympy__sympy-22456. These 4 are counted as not resolved here; how to count them in the final table is for the team to decide.

## Cost per task (29 `ok` tasks; mean | median | max)
| Metric | mean | median | max |
|---|---|---|---|
| `gpu_s` (vLLM server-side request time, from /metrics) | 41.5 | 31.5 | 125.4 |
| `wall_s` (around `swebench-infer`) | 135.4 | 117.0 | 298.0 |
| `setup_s` (scoring and bookkeeping) | 77.9 | 79.0 | 468.0 |
| `steps` | 13.6 | 11.0 | 52.0 |
| input tokens | 320,867.2 | 250,947.0 | 1,172,231.0 |

Resolved: 8 of 29 `ok` and 8 of 33 recorded. These are the first 38 tasks of the manifest only, so this is **not** an estimate for all 50.

## Files
- `semantic_preformal_per_task.csv`: one row per recorded task.
- `semantic_preformal_records.jsonl`: the 33 full RunRecords from `scripts/run_stage2.py record`.
- `preformal_loop.log`, `smoke_first_task.log`: run logs (UTC). Scripts in `infra/stage2-preformal/` (the loop stops on a dead model, at a time cutoff, or at the end of the list, removes the temporary tunnel key, then powers the VM off).
