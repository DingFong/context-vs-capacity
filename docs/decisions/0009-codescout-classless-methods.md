# 0009: CodeScout names that do not match exactly resolve to the one definition of that name in the file

- Status: accepted
- Date: 2026-11-08 · Decided by: Ting-Feng
- Affects: T10 adapter (`src/cvc/methods/codescout.py`); CodeScout rows in Stage 1 and its bundles in E2

## Context
CodeScout reports names, not lines, and our adapter turns them into line ranges with `ast`. On our 313-task run, 60 tasks came out with no spans. Only 9 had no answer, and 28 named something that does not exist in the file. The rest named real code in a form an exact lookup misses:
- a global, not a function (`django/utils/dateparse.py`, `standard_duration_re`): 3 tasks
- the class repeated as the function (`Avg`, `Avg`): 1 task
- a missing or wrong class whose method is the only one of that name in the file (`_convert_data_to_col` for `Table._convert_data_to_col`; `HttpResponse.make_bytes` for `HttpResponseBase.make_bytes`): 14 tasks

An empty bundle scores 0 in Stage 1 and gives the solver nothing in E2, so this would measure our parser, not CodeScout. The paper check (file-level F1: ours 68.65, published 69.24 on our pool, paper 68.52 on all 500) uses names only and is unaffected. The rules were fixed before any Stage 1 or Stage 2 score was computed.

## Decision
Exact names win; module- and class-level assignments count as names. Otherwise a class repeated as the function is the class, and a name with a missing or wrong class resolves to the one definition of that name in the same file. If several exist (e.g. `as_sql`, `__repr__`), the location is skipped; names absent from the file stay unresolved. This is the primary setting. `--strict-names` keeps exact names only; the report gives both, with the number of locations recovered.

## Options considered
- Exact names only (CodeScout's own entity scoring): penalizes formatting habits and our parser's blind spot for globals. The other methods output lines and never face this.
- Include every same-named definition when ambiguous: inflates bundles with code CodeScout did not point to.
- Fall back to the whole named class when the method is absent: guesses, and can add hundreds of lines.

## Accepted cost
CodeScout is resolved more generously than its own evaluation does; a unique name could in principle be a different definition than the one it meant.

## Revisit if
The strict and lenient Stage 1 numbers differ enough to change the ranking of methods.
