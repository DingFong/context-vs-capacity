# H7 (partial): Stage 1 `codescout` re-run on the 50 Stage 2 tasks, on an L40S

2026-12-13, Ting-Feng (UNI th3192). This is the CodeScout part of H7 / W6 on the 50 tasks of `data/subset50.jsonl`. BM25 (PR #41) and semantic (PR #43) are separate; RepoMap is not re-timed here, and decision 0017's 313-task run is not done.

**Status: this run had 6 CPUs, not the 4 that decision 0017 fixes** (see Limits). A repeat with exactly 4 CPUs is queued as job 14398575; treat the numbers below as provisional until it is in.

## Setup
- Model: `OpenHands/CodeScout-4B` served by vLLM 0.10.2 (torch 2.8.0+cu128, transformers 4.57.6) with the Stage 1 flags of `infra/codescout.md`: `--max-model-len 40960 --seed 0 --enable-auto-tool-choice --tool-call-parser hermes`. Sampling: temperature 0.7, top_p 0.8, top_k 20.
- Agent: the CodeScout fork at `7cf83b8`, `--runtime local`, 15 iterations, the two Stage 1 prompt files, ripgrep 14.1.1. **One task at a time** (Stage 1 ran 4 at once).
- Hardware: Insomnia `burst`, node ins059, NVIDIA L40S 46068 MiB, driver 550.54.14; Intel Xeon Platinum 8460Y+; `--cpus-per-task=4 --mem=32G --gres=gpu:l40s:1`, for which Slurm allocated 6 CPUs; nothing else on the GPU.
- Job 14392441, 2026-12-13 10:15–10:47 (31 min 03 s), repo at `038f2a4`.
- `gpu_s` per task = the change in vLLM's `vllm:request_inference_time_seconds_sum` across the task (the Stage 2 rule, `cvc.cost`). `latency_s` = the fork's `wall_time_seconds` for the conversation. Server start-up (78.4 s, of which 3.6 s loads the weights) and two warm-up requests are outside every task.
- The Stage 1 baseline is the 50 rows of `reports/stage1/codescout.ranked.jsonl` for the same tasks, scored by the same code (`scripts/pack_and_score.py`, 8,192-token budget).
- Checked: 50 rows, 50 unique ids equal to `subset50.jsonl`; `0 < gpu_s <= latency_s` on all 50; mean queue time inside vLLM 0.0003 s per task, so requests never overlapped. Two plausibility checks: the model generated 455 tokens per task at 66 tokens/s, and the request times the agent itself recorded add up to 8.93 s per task against the server's 8.43 s.

## Retrieval quality (50 tasks, mean, 95% bootstrap interval)
| Metric | L40S re-run | Stage 1 (L4, same 50) | Difference |
|---|---|---|---|
| line recall | 0.1708 (0.109–0.246) | 0.1864 (0.120–0.264) | −0.016 |
| file F1 | 0.4675 (0.354–0.580) | 0.5708 (0.457–0.677) | −0.103 |
| file recall | 0.4215 | 0.5115 | −0.090 |
| useful per token | 0.3502 (0.249–0.458) | 0.3848 (0.285–0.490) | −0.035 |
| tokens in the bundle | 323.8 | 433.9 | −110.1 |
| tasks with an answer | 38 | 44 | −6 |
| file F1, answered tasks only | 0.6151 | 0.6487 | −0.034 |
| line recall, answered tasks only | 0.2248 | 0.2118 | +0.013 |

Empty answers score 0 in the all-task rows (decision 0010). The drop comes from the empty answers, not from worse answers: see the next section.

## Cost
| Metric | L40S re-run | Stage 1 (L4, 4 workers, same 50) |
|---|---|---|
| mean `latency_s` | 15.72 s (14.89–16.48) | 39.07 s (35.67–43.00) |
| mean `gpu_s` | 8.43 s (7.88–8.97) | 14.75 s (one batch average, the same for every task) |
| `gpu_s` / `latency_s` | 53.6% | n/a (no per-task value) |
| sum of `latency_s` | 786 s | 1,953 s |
| model requests per task | 4.78 | not recorded |

- Inside `gpu_s`, per task: 1.55 s reading the prompt (prefill), 6.88 s generating (decode).
- Range over the 50 tasks: `gpu_s` 4.4–12.5 s (median 8.0), `latency_s` 9.2–22.3 s (median 15.4).
- `latency_s` leaves out what the runner does around the conversation (start Python, load the dataset, clone the repository). With that, one task took 35.0 s on average (1,749 s for all 50). Stage 1's `latency_s` uses the same definition.

## How equal are the two runs?
- What I compared in the two raw outputs: the system prompt and the tool definitions are byte-identical, the model settings are identical (including the 30,000-character cap on a tool result), and both servers reject at 40,960 tokens. Every command that occurs in both runs for a task returned output of the same length (cat 59/59, rg 78/78, find 30/30); for `find` and `rg` the lines often come in another order (27 of 30 and 22 of 78), with the same lines. One known difference: the working directory named in the first message is `/tmp/cs_testbed_<job>/...` here and `/tmp/cs_testbed/...` in Stage 1.
- The answers still differ, as expected when sampling at temperature 0.7: identical ranked spans on 26/50 tasks, same set of files on 33/50 (both counts include 4 tasks that are empty in both runs), a different bundle line recall on 15/50. So the spans differ on 24/50 tasks, the number decision 0017 asks for; its "revisit if" line names many differing tasks, so the team should look at this.
- **More tasks ran out of context here: 8/50, against 2/50 in Stage 1** (7/313 over all of Stage 1). In these the model asked for very large outputs (for example `rg -A 100 -B 100` over a big file) until the next request exceeded 40,960 tokens; the conversation ends without an answer. The other 4 empty answers here name code the converter does not resolve (3 name a function that is not in the file, 1 a name with several matches, which decision 0009 skips); Stage 1 also has 4 (2 and 2).
- I have no cause for the higher count; I found no difference in the set-up beyond the two above. Whether it is chance is open: 8/50 against Stage 1's 2/50 alone gives Fisher exact p = 0.09; against the 12/8 run below (same set-up as this one, 1/50) p = 0.03; against both together (3/100) p = 0.007. The queued repeat will show whether it happens again.
- What this means for Stage 2: its bundles and quality come from Stage 1 (decision 0017), so they are not affected. Its per-task retrieval cost comes from the re-timing, and 6 of the 8 out-of-context tasks have an answer in Stage 1. For those, an answered bundle would be paired with the time of a run that did not answer. Out-of-context tasks cost more (see Limits); without the 8 the mean `gpu_s` would be 8.01 s, so the effect on the mean is at most about 0.4 s.

## Limits
- **6 CPUs, not 4.** `burst` allows at most 6,400 MB per CPU, so `--mem=32G` made Slurm raise 4 CPUs to 6. The BM25 and semantic jobs asked for 16G and had 4. The job script now asks for 16G and stops unless it has exactly 4 CPUs (`9232d75`). The job's peak memory was 4.3 GiB.
- **Timing on 50 tasks, quality on 313.** The cross-method table still pairs Stage 1 quality (313 tasks) with timing from these 50; decision 0017 asks for all 313 to be re-timed. With 50 tasks the timing intervals are narrow (about ±0.5 s on `gpu_s`), but the quality intervals above are wide (about ±0.11 on file F1), so read this run's quality numbers as a check, not as a result.
- **One task at a time gives a clean per-task cost, not the cost under load.** A server that handles several tasks at once spends less GPU time per task. vLLM's prefix cache was on, as in Stage 1 (hit rate 72% at the end of the run: the system prompt is shared by all tasks and each request repeats the conversation so far). BM25 and semantic have no such server.
- The 2.5× drop in latency is not a pure GPU effect. Stage 1 ran 4 tasks at once on one L4, so its tasks waited on each other; the CPU differs too.
- Tasks that ran out of context cost more than the others (mean `gpu_s` 10.64 s against 8.01 s), so the higher count here raises the mean a little.
- One run per setting. For run-to-run noise there is one earlier run of the same 50 tasks on another L40S node, by Chun-Yi Tsai (job 14316804, 2026-12-08, ins061, also 6 CPUs, one task at a time; not on GitHub yet): mean `gpu_s` 8.46 s (7.92–9.02), mean `latency_s` 16.35 s (15.14–17.77), 1 task out of context. The means agree within 0.03 s and 0.6 s. Single tasks do not: the per-task `gpu_s` difference has a standard deviation of 2.0 s (correlation 0.48).
- `gpu_s` is the time vLLM spent on the task's requests. It is not GPU utilisation, and it leaves out the agent's own work between requests.

## Found on the way
1. The driver first set the 8 out-of-context tasks aside as failures to be re-run. Re-running them until they answer would keep only the lucky samples, and Stage 1 kept such tasks as empty answers, so the driver now times and keeps them (`9232d75`, with a test). Nothing was re-run for this report: the 8 rows were taken from each task's own output file and from the job's `failures.jsonl`, with the measured values unchanged. `recorded_status` in the timing file shows which rows these are. This is also why the job log ends with `exit 1`.
2. Compute nodes have no `bc`. The 3-task check (job 14392248) therefore wrote no start-up time; fixed before this run (`038f2a4`).
3. The 6 CPUs above.

## Files
In `reports/stage1/retime-l40s-50/`: `codescout_summary_l40s_gpu.csv` (the L40S re-run and the Stage 1 baseline, each over all 50 tasks and over the answered tasks), `codescout50.l40s-6cpu.ranked.jsonl` and `codescout50.l40s-6cpu.scores.jsonl` (this run, per task), `codescout50_l4stage1.scores.jsonl` (the Stage 1 rows for the same 50 tasks, scored by the same code), `codescout50.l40s-6cpu.timing.jsonl` (per task: `gpu_s`, requests, prefill and decode time, `context_overflow`), `codescout50.l40s-6cpu.meta.json`, and the job log `cs50-14392441.out`. The scripts (`setup.sh`, `cs50.sbatch`, `run_codescout_timed.py`) are in `infra/insomnia/codescout-retime-l40s-50/`; how to run them is in `infra/codescout.md`. The raw conversations (`output.jsonl`, 7 MB with the 8 set-aside rows) are not committed; they stay on Insomnia in `/insomnia001/depts/edu/users/th3192/codescout-rerun/l40s50/`.
