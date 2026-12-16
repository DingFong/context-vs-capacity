# H7 (partial): Stage 1 `semantic` re-run on the 50 Stage 2 tasks, on an L40S

2026-12-08, Siri (UNI xd2179). This is the `semantic` part of H7 / W6 on the 50 tasks of `data/subset50.jsonl`. CodeScout, BM25 and RepoMap are not re-timed here, and decision 0017's 313-task run is not done.

## Setup
- Model: `Qwen/Qwen3-Embedding-0.6B`, `max_seq_length = 512` (PR #37), unchanged `semantic.py` from `main` at efa29f3 (includes PR #35, so `gpu_s` is recorded).
- Hardware: Insomnia `burst`, node ins060, NVIDIA L40S 46068 MiB, driver 550.54.14; Intel Xeon Platinum 8460Y+; `--cpus-per-task=4 --mem=16G --gres=gpu:l40s:1`; one job, nothing else on the GPU.
- Software: torch 2.6.0+cu124, sentence-transformers 6.1.0, transformers 5.20.1 (same as the Stage 1 run).
- Job 14316821 (re-run, 1 h 02 min, exit 0). Scoring: job 14319080 (CPU only, `scripts/pack_and_score.py`, 8,192-token budget). The Stage 1 baseline is the 50 rows of `semantic.ranked.FINAL.jsonl` for the same tasks, scored by the same job with the same code.
- Model loading (4.7 s) and two warm-up calls are timed separately and are not part of any task. Index building is inside each task's time (decision 0017).
- Checked: 50 rows, 50 unique ids equal to `subset50.jsonl`, no empty bundles, `gpu_s > 0` on all 50, model on `cuda:0`.

## Retrieval quality (50 tasks, mean, 95% bootstrap interval)
| Metric | L40S re-run | Stage 1 (same 50) | Difference |
|---|---|---|---|
| line recall | 0.4455 (0.352–0.548) | 0.4495 (0.354–0.546) | −0.004 |
| file F1 | 0.2126 (0.173–0.256) | 0.2119 (0.173–0.256) | +0.001 |
| file recall | 0.7098 | 0.7098 | 0 |
| useful per token | 0.0594 (0.043–0.076) | 0.0600 (0.043–0.078) | −0.0006 |
| tokens in the bundle | 8,184.9 | 8,186.5 | −1.6 |

## Cost
| Metric | L40S re-run | Stage 1 (A6000, same 50) |
|---|---|---|
| mean `latency_s` | 69.6 s (57.3–80.5) | 90.5 s (73.9–106.4) |
| mean `gpu_s` | 64.9 s (53.6–74.3) | 0 (not recorded) |
| `gpu_s` / `latency_s` | 93.3% | n/a |
| sum of `latency_s` | 3,479 s | 4,526 s |

## How equal are the two runs?
- Same candidate spans on 50/50 tasks; the top-50 spans overlap 98.2% on average.
- Identical full ranking on 1/50 tasks; identical top-10 order on 14/50; the bundle score differs on 31/50 (mostly small; the largest line-recall difference on one task is 0.493 vs 0.625).
- Likely cause: floating-point differences between GPUs reorder spans with nearly equal scores. I did not test this.
- Stage 2 is not affected: it uses the Stage 1 bundles.

## Limits
- The latency drop (−23%) is not a pure GPU effect: the CPU differs (Stage 1 ran on an A6000 node, and three jobs shared storage then).
- 50 tasks, one run per setting, no repeat on the same card, so run-to-run noise is not measured.
- `gpu_s` is the time inside `encode()` (wall time of the call); it includes tokenization and host-device copies.

## Found on the way (both are local changes from my Stage 1 checkout that were never committed)
1. `max_seq_length = 512`: PR #37 (merged).
2. torch build: `uv.lock` on `main` gave torch 2.14.1+cu130, which a driver-550 node cannot use (silent CPU fallback). Stage 1 used torch 2.6.0+cu124. PR #42 commits that. Smoke test on the L40S: job 14316659, `cuda_available: True`, `GPU OK`.

## Files
In `reports/stage1/retime-l40s-50/`: `semantic_summary_l40s_gpu.csv` (one row per run: the L40S re-run and the Stage 1 baseline), `semantic50.l40s.scores.jsonl` (L40S re-run, per task), `semantic50_a6000stage1.scores.jsonl` (the Stage 1 output for the same 50 tasks, scored by the same code), `semantic50.l40s.meta.json`, and the job logs `sem50-14316821.out` and `score50-14319080.out`. The scripts (`sem50.sbatch`, `score50.sbatch`, `run_semantic_timed.py`) are in `infra/insomnia/semantic-retime-l40s-50/`. The full 90 MB ranked file `semantic50.l40s.ranked.jsonl` is not committed (raw run output); it stays on Insomnia in `/insomnia001/depts/edu/users/xd2179/semantic-rerun/`.
