# CodeScout-4B: our parsing vs. the paper (T10 step 4, from published runs)

Date: 2026-11-06. No GPU run yet; this checks the adapter's reading of CodeScout's output.

- Source: `OpenHands/CodeScout_Eval_Rollouts`, config `codescout_4b`, split `swe_bench_verified`
  (494 of 500 tasks; 1 without a `localization_finish` call). Ground truth: `file_changes[].file`
  of `OpenHands/SWE-bench_Verified-locagent`, as in the fork's `benchmarks/agentic_code_search/eval_infer.py`
  (per-task set F1, averaged with denominator 500, missing tasks count 0).
- Predictions read with `cvc.methods.codescout.load_locations`.

| Scope | File-level F1 |
|---|---|
| SWE-bench Verified (paper / model card: 68.52) | **68.52** |
| Our pool (313 tasks; 311 have a run) | 69.24 |

Output shape (same source): 1.18 locations per task on average (max 12); 421 class+function,
157 function only, 3 file only, 0 class only; 4 put `Class.method` in `function_name` with an
empty `class_name`. Mean model time 38 s per task over 4.8 LLM turns (their hardware).
