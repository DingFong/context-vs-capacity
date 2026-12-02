# Stage 1 Subset Comparison: All 313 vs. 50 Stage 2 Tasks

Experiment 3 compares retrieval scores for the selected subset (`data/subset50.jsonl`, n = 50) with the full input pool (`data/pool.jsonl`, n = 313) for the frozen Stage 1 retrieval scores, reproducing the CodeScout comparison format in `reports/2026-11-21-team-status.html` (Part 4).

## 1. Per-method comparison (Part 4 format)

Task-mean file F1 and line recall are reported with 95% percentile bootstrap confidence intervals (`n = 1,000`, `seed = 0`, matching `scripts/pack_and_score.py:bootstrap_ci`). Empty bundles (`n_spans == 0`) are counted explicitly and included as 0 in the means (decision 0010 convention). Rows are selected by `instance_id` in the tracked manifest order (`data/pool.jsonl` for the full pool, `data/subset50.jsonl` for the subset), so point estimates and bootstrap intervals are invariant to score-file row order.

### Semantic

| Semantic | All 313 (95% interval) | The 50 subset tasks (95% interval) |
|---|---|---|
| File F1 | 0.200 (0.182–0.217) | 0.212 (0.173–0.255) |
| Line recall | 0.485 (0.445–0.527) | 0.449 (0.355–0.554) |
| Empty bundles (`n_spans == 0`) | 0 of 313 (0.0%) | 0 of 50 (0.0%) |

### BM25

| BM25 | All 313 (95% interval) | The 50 subset tasks (95% interval) |
|---|---|---|
| File F1 | 0.133 (0.120–0.147) | 0.152 (0.119–0.186) |
| Line recall | 0.272 (0.235–0.310) | 0.225 (0.145–0.312) |
| Empty bundles (`n_spans == 0`) | 0 of 313 (0.0%) | 0 of 50 (0.0%) |

## 2. Method ranking on the full pool vs. the subset

| Metric | All 313 ranking | Subset 50 ranking | Ranking changed? |
|---|---|---|---|
| File F1 | Semantic > BM25 | Semantic > BM25 | No |
| Line recall | Semantic > BM25 | Semantic > BM25 | No |

Between the evaluated methods (Semantic, BM25), the file F1 ordering is **unchanged** (`Semantic > BM25` on all 313 vs. `Semantic > BM25` on the 50), and the line recall ordering is **unchanged** (`Semantic > BM25` on all 313 vs. `Semantic > BM25` on the 50).

| Method | File F1 change (subset − pool) | Line recall change (subset − pool) |
|---|---:|---:|
| Semantic | +0.012 | -0.036 |
| BM25 | +0.019 | -0.046 |

## 3. Interpretation limits

- **No significance or equivalence claims from overlapping CIs.** Overlapping 95% bootstrap intervals neither establish statistical equivalence between the 50-task subset and the 313-task pool nor act as a formal test of no difference. In addition, the 50 tasks are nested inside the 313-task pool, so the two groups are not independent samples.
- **Descriptive check only.** The full 313-task Stage 1 summary (`reports/stage1_summary.csv`) remains the authoritative basis for comparing Stage 1 retrieval quality.

## 4. Full-precision values and ordering note

| Method | Group | n | File F1 mean | Line recall mean | Empty (`n_spans == 0`) |
|---|---|---:|---:|---:|---:|
| Semantic | All 313 | 313 | 0.1998977050 | 0.4849934177 | 0 (0.0%) |
| Semantic | Subset 50 | 50 | 0.2119440479 | 0.4494834196 | 0 (0.0%) |
| BM25 | All 313 | 313 | 0.1334536011 | 0.2715715711 | 0 (0.0%) |
| BM25 | Subset 50 | 50 | 0.1521833293 | 0.2254873255 | 0 (0.0%) |

Bootstrap CIs are computed over rows selected in tracked manifest order (`data/pool.jsonl`, `data/subset50.jsonl`; `n = 1,000`, `seed = 0`), so estimates and intervals do not depend on input score-file row order.

## 5. Data sources, sample sizes, and reproducibility

- **Score inputs** (for the original experiment, copy from Insomnia `ct3316/context-vs-capacity/runs/stage1/full` under departmental users scratch into `runs/stage1/` before re-running):
  - `runs/stage1/semantic.scores.jsonl` (`n = 313` tasks).
  - `runs/stage1/bm25.scores.jsonl` (`n = 313` tasks).
- **Input manifests:**
  - Full pool: `data/pool.jsonl` (`n = 313` unique `instance_id` values).
  - Stage 2 subset: `data/subset50.jsonl` (`n = 50` unique `instance_id` values, verified subset of pool).
- **Reference files (read-only):** `scripts/pack_and_score.py`, `reports/stage1_summary.csv`, `reports/2026-11-21-team-status.html` (Part 4).
- **Reproducible command:**

```bash
uv run python scripts/compare_stage1_subset.py --scores-dir runs/stage1 --pool data/pool.jsonl --subset data/subset50.jsonl --report reports/stage1_subset50_comparison.md --methods semantic bm25 --n-resamples 1000 --seed 0
```
