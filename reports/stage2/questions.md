Cost against success (spec Q1).

| Configuration | Runs | Rate (95% CI) | GPU-s per task | GB·s per task | GPU-s per resolved | On the frontier (GPU-s) | On the frontier (GB·s) |
|---|---|---|---|---|---|---|---|
| `4B tool` | 50 of 50 | 14.0% (7.0–26.2) | 64.2 | 826 | 458.3 | yes | yes |
| `4B bm25` | 50 of 50 | 12.0% (5.6–23.8) | 62.7 | 833 | 522.6 | yes | no |
| `4B codescout` | 50 of 50 | 10.0% (4.3–21.4) | 59.6 | 601 | 595.9 | yes | yes |
| `4B oracle` | 50 of 50 | 16.0% (8.3–28.5) | 60.8 | 783 | 380.2 | reference (uses gold context) | reference (uses gold context) |
| `4B oracle-loc` | 50 of 50 | 14.0% (7.0–26.2) | 93.2 | 1,170 | 666.1 | reference (uses gold context) | reference (uses gold context) |
| `4B semantic` | 50 of 50 | 10.0% (4.3–21.4) | 122.5 | 756 | 1,224.9 | no | no |
| `30B tool` | 50 of 50 | 40.0% (27.6–53.8) | 223.3 | 7,550 | 558.1 | yes | yes |
| `30B codescout` | 48 of 50 | 39.6% (27.0–53.7) | 204.8 | 6,585 | 517.3 | yes | yes |

GPU-s per task = solver GPU-seconds plus the condition's retrieval GPU-seconds, mean over its runs. GB·s = memory footprint x solver GPU-seconds. A configuration is on the frontier when no other one is at least as cheap and at least as successful, and better on one of the two; the rows built from the gold answer are left out of that comparison.

The rows are not all on the same tasks, so their comparison is not paired.

Gap closed (spec Q2) = (4B condition rate − 4B `tool` rate) / (30B `tool` rate − 4B `tool` rate). 30B `tool` rate: our 30B `tool` runs, on the tasks they share with the 4B runs. Interval from 10,000 paired bootstrap resamples of tasks (seed 0).

| Condition | Tasks | 4B condition rate | 4B `tool` rate | 30B `tool` rate | Gap closed (95% interval) |
|---|---|---|---|---|---|
| `bm25` | 50 | 12.0% | 14.0% | 40.0% | -0.08 (-0.57 to 0.17); not defined in 3 resamples |
| `codescout` | 50 | 10.0% | 14.0% | 40.0% | -0.15 (-0.80 to 0.11); not defined in 3 resamples |
| `oracle` | 50 | 16.0% | 14.0% | 40.0% | 0.08 (-0.50 to 0.42); not defined in 3 resamples |
| `oracle-loc` | 50 | 14.0% | 14.0% | 40.0% | 0.00 (-0.60 to 0.33); not defined in 3 resamples |
| `semantic` | 50 | 10.0% | 14.0% | 40.0% | -0.15 (-0.91 to 0.18); not defined in 3 resamples |

Stage 1 quality against Stage 2 success on the same task (4B). Recall is that of the condition's Stage 1 bundle; r is its correlation with resolved (0 or 1) and p is two-sided, from 10,000 random reassignments of the resolved tasks (seed 0).

| Condition | Tasks | Resolved | Line recall, resolved tasks | Line recall, unresolved tasks | r (line) | p (line) | File recall, resolved tasks | File recall, unresolved tasks | r (file) | p (file) |
|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | 50 | 6 | 0.347 | 0.209 | 0.16 | 0.270 | 0.583 | 0.569 | 0.01 | 0.982 |
| `codescout` | 50 | 5 | 0.319 | 0.172 | 0.18 | 0.201 | 0.900 | 0.468 | 0.31 | 0.028 |
| `oracle` | 50 | 8 | 1.000 | 0.999 | 0.09 | 0.741 | 1.000 | 1.000 | — | — |
| `semantic` | 50 | 5 | 0.672 | 0.425 | 0.21 | 0.143 | 0.700 | 0.711 | -0.01 | 0.969 |
| all of the above | 200 | 24 | 0.626 | 0.443 | 0.14 | 0.044 | 0.812 | 0.682 | 0.11 | 0.133 |

The last row pools the conditions, so each task counts once per condition; its p treats those as independent.
