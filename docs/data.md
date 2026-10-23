# Data

How our task pool is built, why Stage 1 and Stage 2 use different sizes, whether the sample is representative, and what it cannot tell us. Numbers below were computed on 2026-10-19 from the pinned datasets.

## What one task contains

Example `psf__requests-1142`:

| Field | Value | Source |
|---|---|---|
| Issue | "requests.get is ALWAYS sending Content-Length", so amazon.com returns 503 | SWE-bench |
| Code | `psf/requests` at the issue's base commit | SWE-bench |
| Gold context | `requests/models.py` lines 332–387 and 386–398 (`prepare_body`, `prepare_content_length`) | ContextBench (human-annotated) |
| Gold patch, hidden tests, Docker image | the real fix and the tests that must pass | SWE-bench |

Methods see only the issue and the code. Gold context is used for Stage 1 scoring and the oracle condition; gold patches and tests only for Stage 2 scoring.

## How the pool is built

1. **SWE-bench Verified** (`princeton-nlp/SWE-bench_Verified`): 500 real GitHub issues from 12 Python repositories, each checked by humans to be solvable and fairly tested.
2. **ContextBench** (`Contextbench/ContextBench`, config `default`, pinned revision `c2855792`): 1,136 issue-resolution tasks with human-annotated gold context. **313 of them come from SWE-bench Verified** (`source == "Verified"`), all Python, none with empty gold. The config named `contextbench_verified` is *not* this set: it mixes four sources and eight languages.
3. **Pool = those 313 tasks** → `data/pool.jsonl`. Gold context is the `start_line`–`end_line` range re-read from the file at the base commit; ContextBench's `content` field is ignored, because it disagrees with its own range in 630 of 1,813 spans and ContextBench's evaluator also uses only the ranges.
4. **Stage 2 subset = 50 tasks drawn from the pool**, stratified by repository (largest-remainder quotas, seed 0) → `data/subset50.jsonl`.

Rebuild with `uv run python scripts/build_pool.py`; the output is byte-identical at the pinned revision.

## Why 313 tasks in Stage 1 but 50 in Stage 2

| | Stage 1: is the context right? | Stage 2: does it get fixed, at what cost? |
|---|---|---|
| Work per task | run a retrieval method, compare with gold | agent takes up to 100 steps on a GPU, then Docker runs the tests |
| Time per task | seconds, little or no GPU | minutes of a full GPU |
| Runs | 4 methods × 313 tasks | 2 solvers × 6 conditions × N tasks |

At N = 50, Stage 2 is about 600 agent runs, which we roughly estimate will use most of the ~$400 GCP credit, i.e. 4 × $100 (gate G3 measures it). All 313 tasks would be about 3,750 runs, roughly six times the cost. So Stage 1 carries the statistics, and Stage 2 is a cost profile reported with confidence intervals and paired tests. Gate G3 may raise N if the budget allows.

## Why the 50 tasks come from inside the 313

- **To separate finding from fixing.** Each Stage 2 task also has a Stage 1 score, so a failure can be traced to bad context (the gold code was never retrieved) or to the model (it had the gold code and still failed).
- **The oracle condition needs gold context.** The other 187 Verified tasks have no ContextBench annotation, so their oracle bundle could not be built.

## Is it representative?

Percent of tasks:

| | SWE-bench Verified (500) | Pool (313) | Subset (50) |
|---|---|---|---|
| Difficulty "<15 min" / "15 min–1 h" / "1–4 h" / ">4 h" | 39 / 52 / 8 / 1 | 41 / 52 / 7 / 0 | 36 / 54 / 10 / 0 |
| django / sympy / sphinx / matplotlib / scikit-learn | 46 / 15 / 9 / 7 / 6 | 41 / 17 / 8 / 9 / 7 | 42 / 16 / 8 / 8 / 8 |
| Issues from 2019–2022 | 79 | 76 | 78 |

The pool and the subset track SWE-bench Verified closely on difficulty, repository and age, so ContextBench's selection does not appear to skew the sample.

## Limitations to report

1. **django is about 42% of the tasks**, so pooled results lean toward one codebase. Report per-repository breakdowns.
2. **Possible training-data contamination.** All issues date from 2013–2023, before the Qwen3 models were trained, so absolute resolve rates may be inflated. Comparisons between conditions on the same model and the same tasks are less affected.
3. **50 tasks give wide intervals** (about ±10 points at a 15% resolve rate). Use paired tests on the same tasks and do not claim differences the intervals do not support.
4. **Python only**; findings may not transfer to other languages.
5. **Annotation noise.** Gold context is human-annotated, and 35% of spans have text that does not match their line range. We follow ContextBench's evaluator and use the ranges.
