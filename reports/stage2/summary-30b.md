| Condition | Tasks | Resolved | Rate (95% CI) | Retrieval GPU-s/task | Solver GPU-s/task | GPU-s per resolved | GB·s per resolved | GB·s (wall) per resolved | Input tokens | Output tokens | Steps | Wall s | Tool s | Other s | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `tool` | 50 of 50 | 20 | 40.0% (27.6–53.8) | 0.00 | 223.3 | 558.1 | 18,875 | 26,447 | 1,522,272 | 13,761 | 53.1 | 313.7 | 35.0 | 55.4 | context_limit 11, ok 39 |
| `codescout` | 50 of 50 | 20 | 40.0% (27.6–53.8) | 8.06 | 217.8 | 564.7 | 18,308 | 25,493 | 1,474,984 | 13,841 | 52.7 | 304.0 | 29.8 | 56.4 | context_limit 9, max_steps 1, ok 40 |

GB·s = memory footprint x solver GPU-seconds (decision 0012, item 4); the wall column uses wall time. Retrieval GPU-seconds count in the GPU-s columns only. Wall s = solver GPU-s + Tool s + Other s.

Paired comparisons against `tool` on the tasks both conditions have. Difference = condition minus `tool`; interval from 10,000 paired bootstrap resamples of tasks (seed 0). Holm p covers `codescout`; the other rows are descriptive.

| Condition | Paired tasks | Resolved only by condition | Resolved only by baseline | McNemar p | Holm p | GPU-s per resolved, difference (95% interval) | GB·s per resolved, difference (95% interval) |
|---|---|---|---|---|---|---|---|
| `codescout` | 50 | 4 | 4 | 1.000 | 1.000 | 6.5 (-219.4 to 211.2) | -567 (-8,271 to 6,157) |
