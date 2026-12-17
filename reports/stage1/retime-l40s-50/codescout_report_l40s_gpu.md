# H7 (partial): Stage 1 `codescout` re-run on the 50 Stage 2 tasks, on an L40S

2026-12-14, Ting-Feng (UNI th3192). This is the CodeScout part of the re-timing of the retrieval methods on the Stage 2 GPU (task H7 of the Stage 2 plan, housekeeping item W6; decision 0017), on the 50 tasks of `data/subset50.jsonl`. BM25 (PR #41, branch `stage2-prep`) and semantic (PR #43, branch `semantic-retime-l40s-50`) are separate; RepoMap is not re-timed here, and decision 0017's 313-task run is not done.

**Result: mean `gpu_s` 8.06 s and mean `latency_s` 15.40 s per task, with 4 CPUs and one task at a time.** Two other L40S runs of the same 50 tasks give 8.43 s and 8.46 s.

**For the cross-method table, use the rows named `codescout50.l40s`** (not `codescout50.l40s-6cpu`) in `codescout_summary_l40s_gpu.csv`:

| Column | Value (50 tasks, mean) | What it counts |
|---|---|---|
| `latency_s` | 15.40 s (14.36–16.49) | The agent's conversation for one task: model requests plus the agent's shell commands. This is CodeScout's whole retrieval step, as `retrieve()` is for BM25 and semantic. Like theirs, it leaves out checking out the repository and starting the program. |
| `gpu_s` | 8.06 s (7.47–8.61) | Time the vLLM server spent on the task's requests. Semantic's `gpu_s` is the wall time of its `encode()` calls and BM25 has none, so this column needs a footnote if the three share it. |

Footnotes the row needs: 27 of the 50 tasks ran on a node with another CPU model; the first task of each job is slow (mean `latency_s` is 15.04 s without those two); quality in the table comes from Stage 1 (313 tasks), timing from these 50.

## Setup
- Model: `OpenHands/CodeScout-4B` served by vLLM 0.10.2 (torch 2.8.0+cu128, transformers 4.57.6) with the Stage 1 flags of `infra/codescout.md`: `--max-model-len 40960 --seed 0 --enable-auto-tool-choice --tool-call-parser hermes`. Sampling: temperature 0.7, top_p 0.8, top_k 20.
- Agent: the CodeScout fork at `7cf83b8`, `--runtime local`, 15 iterations, the two Stage 1 prompt files, ripgrep 14.1.1. **One task at a time** (Stage 1 ran 4 at once).
- Hardware: Insomnia `burst`, NVIDIA L40S 46068 MiB, driver 550.54.14; `--cpus-per-task=4 --mem=16G --gres=gpu:l40s:1`, checked inside the job (`nproc` = 4); nothing else on the GPU.
- **The 50 tasks ran in two jobs on two nodes**, because the first job stopped when the course's shared file system was full (see Found on the way):
  - job 14398575, 2026-12-13 23:40–00:18, node ins039 (Intel Xeon Platinum 8452Y): tasks 1–27;
  - job 14408165, 2026-12-14 13:02–13:53, node ins059 (Intel Xeon Platinum 8460Y+, the CPU of the BM25 and semantic jobs): tasks 28–50.
  - Both at repo commit `9232d75`. Each row of the timing file names its job and node.
- `gpu_s` per task = the change in vLLM's `vllm:request_inference_time_seconds_sum` across the task (the Stage 2 rule, `cvc.cost`). `latency_s` = the fork's `wall_time_seconds` for the conversation, plus the few milliseconds the converter itself takes (which is why the timing file averages 15.397 s and the scores file 15.404 s). Server start-up (107 s and 76 s, of which 9.1 s and 3.7 s load the weights) and two warm-up requests are outside every task.
- The Stage 1 baseline is the 50 rows of `reports/stage1/codescout.ranked.jsonl` for the same tasks, scored by the same code (`scripts/pack_and_score.py`, 8,192-token budget).
- Checked: 50 rows, 50 unique ids equal to `subset50.jsonl`; `0 < gpu_s <= latency_s` on all 50; `gpu_s` in the ranked file equals the job's record on all 50; mean queue time inside vLLM 0.0004 s per task, so requests never overlapped. Two plausibility checks: the model generated 443 tokens per task at 65 tokens/s, and the request times the agent itself recorded add up to 8.84 s per task against the server's 8.06 s.

## Retrieval quality (50 tasks, mean, 95% bootstrap interval)
| Metric | L40S re-run | Stage 1 (L4, same 50) | Difference |
|---|---|---|---|
| line recall | 0.1689 (0.108–0.234) | 0.1864 (0.120–0.264) | −0.018 |
| file F1 | 0.5523 (0.430–0.661) | 0.5708 (0.457–0.677) | −0.019 |
| file recall | 0.4998 | 0.5115 | −0.012 |
| useful per token | 0.3803 (0.272–0.483) | 0.3848 (0.285–0.490) | −0.005 |
| tokens in the bundle | 492.6 | 433.9 | +58.7 |
| tasks with an answer | 42 | 44 | −2 |
| file F1, answered tasks only | 0.6574 | 0.6487 | +0.009 |
| line recall, answered tasks only | 0.2011 | 0.2118 | −0.011 |

Empty answers score 0 in the all-task rows (decision 0010). All differences are far inside the intervals: the re-run reproduces Stage 1's quality on these 50 tasks.

## Cost
| Metric | L40S, 4 CPUs (this run) | L40S, 6 CPUs (earlier run) | Stage 1 (L4, 4 workers, same 50) |
|---|---|---|---|
| mean `latency_s` | 15.40 s (14.36–16.49) | 15.72 s (14.89–16.48) | 39.07 s (35.67–43.00) |
| mean `gpu_s` | 8.06 s (7.47–8.61) | 8.43 s (7.88–8.97) | 14.75 s (one batch average, the same for every task) |
| `gpu_s` / `latency_s` | 52.3% | 53.6% | n/a (no per-task value) |
| sum of `latency_s` | 770 s | 786 s | 1,953 s |
| model requests per task | 4.66 | 4.78 | not recorded |
| tasks that ran out of context | 1 | 8 | 2 |

- Inside `gpu_s`, per task: 1.28 s reading the prompt (prefill), 6.77 s generating (decode).
- Range over the 50 tasks: `gpu_s` 5.0–13.3 s (median 7.8), `latency_s` 9.9–30.4 s (median 14.9).
- **The first task of each job is slow.** Task 1 (`sympy__sympy-15875`) took 30.4 s, the maximum, against 17.3 s in the 6-CPU run; task 28 (`django__django-11179`), the first of the second job, took 17.6 s against 13.8 s. Almost all of the extra time is outside the model. The likely cause is a cold start of the agent and of the file cache, which the two warm-up requests to the server do not cover; I did not look into it further. Without these two tasks the mean `latency_s` is 15.04 s and the mean `gpu_s` 8.02 s. The reported means keep all 50.
- `latency_s` leaves out what the runner does around the conversation (start Python, load the dataset, clone the repository); Stage 1's `latency_s` and the BM25 and semantic timings leave out the checkout too. That outside part varied a lot: 35 s per task in the 6-CPU job, 76 s and 129 s in the two jobs of this run. I did not look into why; the shared file system was almost full during this run.

## How equal are the runs?
- **This run against Stage 1.** Identical ranked spans on 28/50 tasks, same set of files on 34/50 (both counts include 2 tasks that are empty in both), a different bundle line recall on 14/50. So the spans differ on 22/50 tasks, the number decision 0017 asks for. Sampling at temperature 0.7 is enough to explain this: this run and the 6-CPU run, which differ only in the CPU count and the node, differ from each other about as much (identical spans on 30/50, of which 5 are empty in both).
- **What I compared between the set-ups** (in the raw outputs of the 6-CPU run and of Stage 1): the system prompt and the tool definitions are byte-identical, the model settings are identical (including the 30,000-character cap on a tool result), and both servers reject at 40,960 tokens. Every command that occurs in both runs for a task returned output of the same length (cat 59/59, rg 78/78, find 30/30); for `find` and `rg` the lines often come in another order (27 of 30 and 22 of 78), with the same lines. One known difference: the working directory named in the first message is `/tmp/cs_testbed_<job>/...` here and `/tmp/cs_testbed/...` in Stage 1.
- **Empty answers.** 8 here: 1 task ran out of context, and 7 name code the converter does not resolve (a function that is not in the file, or a name with several matches, which decision 0009 skips). Stage 1 has 6 (2 and 4).
- **4 CPUs against 6 CPUs.** The number of CPUs has no visible effect. The time outside the model (`latency_s` − `gpu_s`, the agent's own work and its shell commands) is 7.34 s per task with 4 CPUs and 7.29 s with 6. The 6-CPU run's higher mean `gpu_s` comes from its 8 out-of-context tasks: on the other 42 tasks the means are 7.82 s (4 CPUs) and 8.01 s (6 CPUs).
- **The two nodes of this run.** Mean `gpu_s` 8.02 s on ins039 (27 tasks) and 8.10 s on ins059 (23 tasks). The data show no effect of the CPU model, but they cannot rule out one of a few tenths of a second. Time outside the model on the 27 ins039 tasks: 7.43 s here against 7.28 s for the same tasks in the 6-CPU run (all on ins059), a difference of +0.15 s with a standard error of 0.49 s. All of that difference is task 1's slow start: on the other 26 tasks it is 6.96 s against 7.26 s (−0.30 s, standard error 0.22 s).
- **Tasks that run out of context.** In these the model asks for very large outputs (for example `rg -A 100 -B 100` over a big file) until the next request exceeds 40,960 tokens; the conversation ends without an answer. Four runs of these 50 tasks give 1 (this run), 8 (6-CPU run), 1 (the 12/8 run below) and 2 (Stage 1; 7/313 over all of Stage 1). **The 8 did not repeat and are not explained.** 8/50 against 4/150 in the other three runs is unlikely to be chance alone (Fisher's exact test, p = 0.002). The known differences of that job do not look like causes: it had 6 CPUs, but so did the 12/8 run with 1; its driver was the version before `9232d75`, which differs only in what it records after a conversation ends. For the cost numbers it matters little: the 6-CPU run's mean `gpu_s` is 0.38 s higher than this run's.
- **What this means for Stage 2.** Its bundles and quality come from Stage 1 (decision 0017); its per-task retrieval cost comes from this run. For one task (`django__django-15930`) an answered Stage 1 bundle is paired with the time of a run that did not answer (8.6 s, close to the mean).

## Limits
- **Timing on 50 tasks, quality on 313.** The cross-method table still pairs Stage 1 quality (313 tasks) with timing from these 50; decision 0017 asks for all 313 to be re-timed. With 50 tasks the timing intervals are narrow (about ±0.6 s on `gpu_s`), but the quality intervals above are wide (about ±0.11 on file F1), so read this run's quality numbers as a check, not as a result.
- **One task at a time gives a clean per-task cost, not the cost under load.** A server that handles several tasks at once spends less GPU time per task. vLLM's prefix cache was on, as in Stage 1 (hit rate 73% at the end of each job: the system prompt is shared by all tasks and each request repeats the conversation so far). BM25 and semantic have no such server.
- **Two jobs, two CPU models** (see above). The 23 tasks on ins059 match the BM25 and semantic nodes; the 27 on ins039 do not.
- The 2.5× drop in latency against Stage 1 is not a pure GPU effect. Stage 1 ran 4 tasks at once on one L4, so its tasks waited on each other; the CPU differs too.
- Single tasks are noisy. Between this run and the 6-CPU run the per-task `gpu_s` difference has a standard deviation of 1.7 s (mean −0.38 s). Use the means, not single tasks.
- A third run of the same 50 tasks exists, by Chun-Yi Tsai (job 14316804, 2026-12-08, ins061, 6 CPUs, one task at a time; not on GitHub yet): mean `gpu_s` 8.46 s (7.92–9.02), mean `latency_s` 16.35 s (15.14–17.77), 1 task out of context.
- `gpu_s` is the time vLLM spent on the task's requests. It is not GPU utilisation, and it leaves out the agent's own work between requests. Semantic's `gpu_s` is the wall time of its `encode()` calls, a slightly wider definition.

## Found on the way
1. **A full shared disk stopped the first job.** The `edu` file system (15T, shared by the course) was full at 00:17 on 2026-12-14, and the job stopped with `Disk quota exceeded` while saving task 28 (`django__django-11179`). The 27 saved tasks were complete. The second job continued from task 28, which was measured again; its first measurement was lost when the save failed and is not used.
2. **An earlier run had 6 CPUs** (job 14392441, 2026-12-13 10:15–10:47, ins059). `burst` allows at most 6,400 MB per CPU, so `--mem=32G` made Slurm raise 4 CPUs to 6. The job script now asks for 16G and stops unless it has exactly 4 CPUs (`9232d75`). That run is kept here as a repeat measurement (`codescout50.l40s-6cpu.*`).
3. **Out-of-context tasks are answers, not failures.** The driver first set the 8 out-of-context tasks of the 6-CPU run aside as failures to be re-run. Re-running them until they answer would keep only the lucky samples, and Stage 1 kept such tasks as empty answers, so the driver now times and keeps them (`9232d75`, with a test). For the 6-CPU run nothing was re-run: its 8 rows were taken from each task's own output file and from the job's `failures.jsonl`, with the measured values unchanged; `recorded_status` in its timing file shows which rows these are, and this is why its job log ends with `exit 1`.
4. Compute nodes have no `bc`. A 3-task check (job 14392248) therefore wrote no start-up time; fixed before the 50-task runs (`038f2a4`).

## Files
In `reports/stage1/retime-l40s-50/`:
- `codescout_summary_l40s_gpu.csv`: this run (`codescout50.l40s`), the 6-CPU run (`codescout50.l40s-6cpu`) and the Stage 1 baseline (`codescout50_l4stage1`), each over all 50 tasks and over the answered tasks.
- This run: `codescout50.l40s.ranked.jsonl`, `codescout50.l40s.scores.jsonl`, `codescout50.l40s.timing.jsonl` (per task: `gpu_s`, requests, prefill and decode time, `context_overflow`, job, node), `codescout50.l40s.meta.14398575.json` and `codescout50.l40s.meta.14408165.json`, and the job logs `cs50-14398575.out` and `cs50-14408165.out`.
- The 6-CPU run: `codescout50.l40s-6cpu.{ranked,scores,timing}.jsonl`, `codescout50.l40s-6cpu.meta.json`, `cs50-14392441.out`.
- `codescout50_l4stage1.scores.jsonl`: the Stage 1 rows for the same 50 tasks, scored by the same code.

The scripts (`setup.sh`, `cs50.sbatch`, `run_codescout_timed.py`) are in `infra/insomnia/codescout-retime-l40s-50/`; how to run them is in `infra/codescout.md`. The raw conversations (`output.jsonl`, 4 to 7 MB per run) are not committed; they stay on Insomnia in `/insomnia001/depts/edu/users/th3192/codescout-rerun/l40s50-4cpu/` and `.../l40s50/`.
