# 0009: CodeScout locations that omit the class resolve to the unique method of that name

- Status: accepted
- Date: 2026-11-06 · Decided by: Ting-Feng
- Affects: T10 adapter (`src/cvc/methods/codescout.py`); CodeScout rows in Stage 1 and its bundles in E2

## Context
CodeScout reports names, not lines. In the 3-task smoke run, it named the right file and function but left out the class (`astropy/table/table.py`, `_convert_data_to_col`, which is `Table._convert_data_to_col`). A strict lookup finds no top-level function of that name, so the bundle is empty: Stage 1 scores 0 and the solver gets no context. That would measure our parser, not CodeScout. CodeScout's own entity F1 counts such answers as wrong, but our Stage 1 is line overlap, and we check against the paper with file-level F1 (68.52), which this rule does not touch. The rule was fixed before any Stage 1 or Stage 2 score was seen.

## Decision
A function name with no class resolves to the method of that name in the same file if exactly one exists; if several do (e.g. `__init__`), it is skipped. A top-level function of that name still wins. This is the primary setting. `--strict-names` turns it off, and the report gives both, with the number of locations recovered by this rule.

## Options considered
- Strict lookup only (CodeScout's own scoring) — penalizes CodeScout for a formatting habit; the other methods output lines and never face this.
- Include every same-named method when ambiguous — inflates bundles with code CodeScout did not point to.

## Accepted cost
CodeScout is resolved more generously than its own evaluation does; a unique name could in principle be a different method than the one it meant.

## Revisit if
The strict and lenient Stage 1 numbers differ enough to change the ranking of methods, or ambiguous names are a large share of CodeScout's locations.
