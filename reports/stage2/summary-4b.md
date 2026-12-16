| Condition | Tasks | Resolved | Rate (95% CI) | Retrieval GPU-s/task | Solver GPU-s/task | GPU-s per resolved | GB·s per resolved | GB·s (wall) per resolved | Input tokens | Output tokens | Steps | Wall s | Tool s | Other s | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `tool` | 50 of 50 | 7 | 14.0% (7.0–26.2) | 0.00 | 64.2 | 458.3 | 5,903 | 10,587 | 419,717 | 3,254 | 18.7 | 120.6 | 8.2 | 48.2 | context_limit 3, ok 47 |
| `bm25` | 50 of 50 | 6 | 12.0% (5.6–23.8) | 0.00 | 62.7 | 522.6 | 6,939 | 12,228 | 480,816 | 3,009 | 18.3 | 112.7 | 31.5 | 44.1 | context_limit 7, max_steps 2, ok 41 |
| `codescout` | 50 of 50 | 5 | 10.0% (4.3–21.4) | 8.06 | 51.5 | 595.9 | 6,010 | 10,376 | 227,652 | 2,795 | 12.8 | 92.1 | 3.5 | 37.1 | context_limit 1, ok 49 |
| `oracle` | 50 of 50 | 8 | 16.0% (8.3–28.5) | 0.00 | 60.8 | 380.2 | 4,896 | 7,961 | 384,703 | 3,136 | 17.0 | 102.9 | 4.4 | 37.7 | context_limit 4, ok 46 |
| `oracle-loc` | 50 of 50 | 7 | 14.0% (7.0–26.2) | 0.00 | 93.2 | 666.1 | 8,359 | 13,480 | 545,715 | 4,922 | 26.2 | 157.0 | 13.9 | 49.9 | context_limit 1, max_steps 5, ok 44 |
| `semantic` | 50 of 50 | 5 | 10.0% (4.3–21.4) | 64.92 | 57.6 | 1,224.9 | 7,560 | 13,170 | 473,712 | 2,773 | 18.0 | 103.2 | 7.2 | 38.4 | context_limit 5, max_steps 2, ok 43 |

GB·s = memory footprint x solver GPU-seconds (decision 0012, item 4); the wall column uses wall time. Retrieval GPU-seconds count in the GPU-s columns only. Wall s = solver GPU-s + Tool s + Other s.

Paired comparisons against `tool` on the tasks both conditions have. Difference = condition minus `tool`; interval from 10,000 paired bootstrap resamples of tasks (seed 0). Holm p covers `bm25`, `codescout`, `oracle`, `semantic`; the other rows are descriptive.

| Condition | Paired tasks | Resolved only by condition | Resolved only by baseline | McNemar p | Holm p | GPU-s per resolved, difference (95% interval) | GB·s per resolved, difference (95% interval) |
|---|---|---|---|---|---|---|---|
| `bm25` | 50 | 1 | 2 | 1.000 | 1.000 | 64.3 (-429.2 to 932.5) | 1,036 (-5,698 to 12,841) |
| `codescout` | 50 | 1 | 3 | 0.625 | 1.000 | 137.6 (-335.2 to 1,907.8) | 108 (-6,590 to 16,077) |
| `oracle` | 50 | 4 | 3 | 1.000 | 1.000 | -78.1 (-829.0 to 466.3) | -1,006 (-11,242 to 6,541) |
| `oracle-loc` | 50 | 3 | 3 | 1.000 | — | 207.8 (-463.3 to 1,250.8) | 2,456 (-6,608 to 16,001) |
| `semantic` | 50 | 2 | 4 | 0.688 | 1.000 | 766.6 (9.5 to 4,952.1) | 1,658 (-7,277 to 23,320) |
