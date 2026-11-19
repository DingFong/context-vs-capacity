# CodeScout-4B: our run vs. the paper (T10)

Updated 2026-11-08 with our own GPU run. How it was run: `infra/codescout.md`.

## 1. Does our run reproduce the paper?
File-level F1, the paper's method: the fork's `benchmarks/agentic_code_search/eval_infer.py`, gold files = `file_changes[].file` of `OpenHands/SWE-bench_Verified-locagent`, per-task set F1 averaged with missing tasks counted as 0.

| Run | Tasks | File-level F1 |
|---|---|---|
| Paper / model card | 500 | 68.52 |
| Authors' published runs (`OpenHands/CodeScout_Eval_Rollouts`, `codescout_4b`) | 500 | **68.52** |
| Authors' published runs, our pool | 313 (311 have a run) | 69.24 |
| **Our run** (L4, temperature 0.7, 6-turn prompt) | 313 | **68.65** |

Yes, within sampling noise. Our run and the published one name the same file set on 246 of 311 shared tasks and share at least one file on 257.

## 2. Stage 1 scores (ContextBench gold)
Computed with `cvc.stage1` (T4) on the 8K-packed bundles. T11's runner is the official source.

| Row | Tasks averaged | File P / R / F1 | Line P / R / F1 |
|---|---|---|---|
| **CodeScout (headline, decision 0010)** | 313 | 73.6 / 53.7 / **58.7** | 53.5 / 23.3 / **26.0** |
| CodeScout, answered tasks only (supplement) | 275 | 83.8 / 61.1 / 66.8 | 60.9 / 26.5 / 29.6 |
| CodeScout `--strict-names` (sensitivity, decision 0009) | 313 | 64.7 / 46.5 / 51.0 | 47.4 / 20.0 / 22.5 |
| `--strict-names`, answered only | 244 | 83.0 / 59.6 / 65.5 | 60.8 / 25.6 / 28.9 |

- **58.7 vs. 68.65: about half is the gold, half our name-to-line conversion.**
  - Section 1 scores CodeScout's raw file names against the files the fix edits: 1.17 per task on our pool. ContextBench's gold is the context needed for the fix: 2.03 files per task. It contains the edited files on all 312 tasks that have both, and adds more on 130.
  - The same raw file names against ContextBench's gold: 63.0 (−5.6).
  - Our adapter's spans against the edited files: 64.4 (−4.3). Names that do not match the code (a class or function missing from the file, or matching several) give no spans. The 9 tasks with no answer score 0 either way, so they are not part of the gap.
  - Both together: 58.7.
- High precision, low recall: CodeScout names about one function per task (1.10 locations), so its bundles are small. Packed, they are 268 tokens at the median and 470 on average over the 275 non-empty tasks, max 6,071 (Qwen3-4B-Instruct-2507 tokenizer, the solver's). None reaches the 8K budget.
- The 38 empty tasks (decision 0010): 9 with no answer, 24 naming code that is not there, 5 with a name that matches several definitions.

## 3. Output shape (authors' published runs, all 500)
1.18 locations per task on average (max 12): 421 class+function, 157 function only, 3 file only, 0 class only; 4 put `Class.method` in `function_name` with an empty `class_name`. Mean model time 38 s per task over 4.8 LLM turns (their hardware). 494 of 500 tasks have a run; 1 has no `localization_finish` call.
