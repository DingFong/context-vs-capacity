# Stage 1 review notes (2026-11-13)

Ting-Feng and Claude reviewed PR #30 (T11 runner, `reports/stage1_summary.csv`) and the CodeScout inputs. Use these notes when the Stage 1 table goes into the midpoint report.

## Where each Stage 1 row comes from
| Method | Ranking run by | Hardware | Scored by | Raw ranked file in git? |
|---|---|---|---|---|
| bm25 | Victor, Insomnia job 13837381 | Insomnia CPU | Victor | no (`runs/` on Insomnia) |
| repomap | Victor, same job | Insomnia CPU | Victor | no |
| semantic | Siri | Insomnia GPU, **type unknown**; `--gres=gpu:1` allows any type, and her jobs were preempted (PR #29), so tasks may have run on different GPUs | Victor, job 13854282 | no |
| codescout | Ting-Feng, fork `run_infer` on a GCP L4, 4 workers | GCP L4 | Victor, jobs 13839210 + 13839264 | yes, `reports/stage1/codescout*.ranked.jsonl` on `t10-codescout` |

The CodeScout input in PR #30 was checked to be exactly the `90ed8d3` ranked files: the mean `latency_s`, mean `gpu_s` and answered counts all match.

## Timing columns
- Times come from the ranked files; the runner passes them through. The shared CLI times only the `retrieve()` call.
- CodeScout's agent runs before `retrieve()`, so `latency_s` had only the conversion (0.007 s) and the per-task wall time sat in `gpu_s`. **Fixed** on `t10-codescout` (`60f79c3`, not pushed): `latency_s` = the agent's wall time (mean 38.7 s), `gpu_s` = batch wall time / tasks per spec §4.6 (mean 16.4 s). Spans are unchanged. PR #30's summary must be re-scored with the new files.
- semantic builds the repo index inside `retrieve()` (spec §4.6 says offline, recorded in `semantic.offline.json`) and reports `gpu_s` = 0. **Deferred** to the A100 re-timing.
- The rows ran on different hardware, so their times cannot be compared. Midpoint report: compare quality metrics and tokens only; describe cost qualitatively (CPU only / embedding model / 4B agent on a GPU), with the hardware in a footnote.

## Why CodeScout's bundles are small (~413 tokens of 8192)
Not a bug. CodeScout is a localizer: its prompt says "Prioritize precision", and its RL reward is localization F1.
- Raw answers: 1.10 locations per task (272 of 313 give exactly one); the authors' published 4B runs give 1.18. Almost all are functions (240 class+function, 103 function only, 0 whole files).
- Conversion: 345 locations become 311 spans (decisions 0009 and 0010). The packer never truncates.
- The other methods return their whole ranking and fill the budget, so the current table compares ~400 tokens with ~8,000.

## Other open PR #30 points (Ting-Feng is investigating)
- RepoMap is weak (line recall 0.05). Possible causes: a class definition expands to the whole class body, entries without a line become the whole file, and every word of the issue is passed as a mentioned identifier.
- `pack_and_score.py` does not check that a ranked file covers every pool task.

## Ideas, not decided
- A budget-matched comparison: score bm25 and semantic also at ~512 tokens, next to CodeScout. This needs only a `--budget` flag in `pack_and_score.py` and a re-score, with no GPU.
- Moving CodeScout to Insomnia: probably possible on an A6000. Victor's `infra/insomnia/setup.sh` covers uv, bm25, RepoMap and the repos, but not semantic or CodeScout. Open problems:
  - the fork clones repos from GitHub, and compute nodes may be offline
  - the agent runs shell commands on the host
  - there is no sudo for `ripgrep` or `tmux`
  - `burst` jobs can be preempted

  Recommended: not before the midpoint. Timed runs belong on the A100 (decision 0004).
