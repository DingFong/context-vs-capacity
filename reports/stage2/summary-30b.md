| Condition | Tasks | Resolved | Rate (95% CI) | Retrieval GPU-s/task | Solver GPU-s/task | GPU-s per resolved | GB·s per resolved | GB·s (wall) per resolved | Input tokens | Output tokens | Steps | Wall s | Tool s | Other s | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `tool` | 50 of 50 | 20 | 40.0% (27.6–53.8) | 0.00 | 223.3 | 558.1 | 18,875 | 26,447 | 1,522,272 | 13,761 | 53.1 | 313.7 | 35.0 | 55.4 | context_limit 11, ok 39 |
| `codescout` | 48 of 50 | 19 | 39.6% (27.0–53.7) | 8.10 | 196.7 | 517.3 | 16,635 | 23,598 | 1,379,873 | 12,477 | 50.0 | 279.5 | 28.5 | 54.4 | context_limit 9, ok 39 |

GB·s = memory footprint x solver GPU-seconds (decision 0012, item 4); the wall column uses wall time. Retrieval GPU-seconds count in the GPU-s columns only. Wall s = solver GPU-s + Tool s + Other s.

- `codescout` has no scored run for 2 of 50 tasks: django__django-13449, sphinx-doc__sphinx-7748

Paired comparisons against `tool` on the tasks both conditions have. Difference = condition minus `tool`; interval from 10,000 paired bootstrap resamples of tasks (seed 0). Holm p covers `codescout`; the other rows are descriptive.

| Condition | Paired tasks | Resolved only by condition | Resolved only by baseline | McNemar p | Holm p | GPU-s per resolved, difference (95% interval) | GB·s per resolved, difference (95% interval) |
|---|---|---|---|---|---|---|---|
| `codescout` | 48 | 4 | 5 | 1.000 | 1.000 | -1.5 (-266.6 to 266.1) | -888 (-10,014 to 8,137) |
