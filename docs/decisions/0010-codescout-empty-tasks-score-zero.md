# 0010: CodeScout's empty tasks score 0 in Stage 1; an answered-only row goes alongside

- Status: accepted
- Date: 2026-11-08 · Decided by: Ting-Feng
- Affects: T11 runner and `reports/stage1_summary.csv`; CodeScout rows in the midpoint report

## Context
After name resolution (decision 0009), 38 of CodeScout's 313 tasks give no spans:
- 9 with no answer (step limit reached, or an empty list)
- 24 that name code that is not there (one names a file that does not exist)
- 5 whose name matches several definitions in the file

The other methods return something for every task, so the denominator matters only for CodeScout. Computed with `cvc.stage1` (before T11 exists), file F1 is 58.7 over all 313 tasks vs 66.8 over the 275 answered. Line F1 is 26.0 vs 29.6.

Correction to 0009's Context: its counts (60 empty tasks, 28 naming absent code) came from an earlier version of the adapter. With the current one, exact names only (`--strict-names`) leaves 69 tasks empty and the primary rule leaves 38. That version also parses functions nested in functions (django's `urlize.trim_punctuation`) and definitions under `try`/`if`; before that it was 42. 0009's rule is unchanged.

## Decision
An empty task scores 0 and stays in the mean over all 313 tasks, as for any method (plan T4: an empty prediction scores 0). This is CodeScout's headline number. The CodeScout row also reports the mean over its answered tasks (275), labeled as a supplement. The `--strict-names` sensitivity row (0009) is also averaged over all 313.

## Options considered
- Answered-only as the headline: rewards abstaining, and in E2 a solver given an empty bundle still has to solve the task.
- Fill empty tasks from another method (e.g. BM25): the row would measure a hybrid, not CodeScout.

## Accepted cost
CodeScout's headline is about 8 points of file F1 below its answered-only number, and readers may not see abstaining as the same failure as a wrong answer.

## Revisit if
The all-task and answered-only numbers rank the methods differently.
