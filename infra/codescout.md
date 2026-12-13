# CodeScout-4B run on the pool (T10 step 1b)

Commands as actually run on 2026-11-06 (UTC times). Separate from `infra/RUNBOOK.md` (G1) so the two do not conflict.

## Machine
- GCP project `cvc-siri-2026`, VM `cvc-dev-l4` (g2-standard-12, 1× NVIDIA L4 24 GB, driver 620.70.06, Debian 13), zone `northamerica-northeast2-b`. The NVIDIA driver repair from G1 persists across reboots.
- Own Linux user (`gcloud compute ssh` creates it); nothing under other users' homes is used.
- No Docker: the fork's `--runtime local` clones each repo into `--workspace_base_dir` and runs the model's shell commands **directly on the host**, then deletes the clone. Use a throwaway VM only.

## Setup (about 15 min)
```bash
sudo apt-get install -y ripgrep tmux python3-venv
python3 -m venv ~/.uvenv && ~/.uvenv/bin/pip install uv && ln -sf ~/.uvenv/bin/uv ~/.local/bin/uv
mkdir -p ~/codescout && cd ~/codescout
git clone -b agentic_code_search https://github.com/adityasoni9998/benchmarks.git && cd benchmarks
git checkout 7cf83b841010d1cc939745a155dc53d99ff8bf22 && git submodule update --init --recursive
uv sync --dev                       # the fork does not include vLLM
# vLLM in its own env. Pin transformers < 5: vllm 0.10.2 only says >=4.55.2, and
# transformers 5.x removed `all_special_tokens_extended`, so the server crashes at startup.
uv venv ~/vllm-env --python 3.12 --seed
VIRTUAL_ENV=~/vllm-env uv pip install vllm==0.10.2 "transformers>=4.55.2,<5"   # got 4.57.6
```

## Serve
```bash
~/vllm-env/bin/vllm serve OpenHands/CodeScout-4B --max-model-len 40960 --seed 0 \
  --enable-auto-tool-choice --tool-call-parser hermes --gpu-memory-utilization 0.9 --port 8000
# KV cache 10.85 GiB = 79,024 tokens; max concurrency at 40,960 tokens: 1.93x
```
40,960 is CodeScout-4B's training context.

`~/codescout/codescout-4b.json` sets the decoding to the paper's non-thinking setting (§4.2):
```json
{"model": "openai/OpenHands/CodeScout-4B", "base_url": "http://localhost:8000/v1", "api_key": "EMPTY", "temperature": 0.7, "top_p": 0.8, "top_k": 20}
```

## Run
`ids` = `original_inst_id` of `data/pool.jsonl` (313 lines). The fork's `run_infer.sh` names prompt files that do not exist at this commit; the 6-turn prompt matches the published 4B runs (inferred, not confirmed).
```bash
cd ~/codescout/benchmarks
uv run python -m benchmarks.agentic_code_search.run_infer \
  --dataset adityasoni17/SWE-bench_Verified-code-search \
  --llm-config-path ~/codescout/codescout-4b.json \
  --system_prompt_file benchmarks/agentic_code_search/prompts/system_prompt_custom_finish_6turns.j2 \
  --user_prompt_file benchmarks/agentic_code_search/prompts/file_module_custom_finish.j2 \
  --tools terminal localization_finish --max-iterations 15 --num-workers 4 \
  --select <ids> --runtime local --workspace_base_dir /tmp/cs_testbed/ --output-dir <out>
```
- Smoke (3 tasks, 3 workers): 10:03:19–10:04:27Z. No errors; 4–6 steps, 31–40 s each; 2 of 3 had the right file.
- Full pool, first attempt (4 workers), started 10:05:29Z: **hung after 54 tasks (23 min) and sat at 100% CPU for 24 h** before anyone noticed (about $25–30 of VM time).
  - Cause (py-spy): the SDK's default conversation visualizer pretty-prints every event with `rich`; a multi-MB terminal observation on large repos (django) makes its line wrapping effectively never finish. The model was idle.
  - Fix: one local patch to the fork, display only, no effect on the agent:
    ```python
    # benchmarks/agentic_code_search/run_infer.py, in Conversation(...)
    visualizer=None,  # cvc: rich printing of multi-MB observations hangs for hours
    ```
- Second attempt (2026-11-08): `northamerica-northeast2-b` had no L4 (STOCKOUT; zone `-a` too, `-c` has no g2). The disk was snapshotted (`cvc-dev-l4-snap-20261107`) and a VM `cvc-cs-l4` created from it in **`us-west4-c`** (us-central1-a/b/c, us-east1-b/c/d, us-east4-a, us-west1-a/b, us-west4-a were all out). Remaining 261 tasks (the 3 hung django tasks first, as a check of the fix): 02:50–03:54Z, no errors.
- Merged result: 313/313 tasks, 0 errors, 9 with an empty answer; mean 1.10 locations per task. Against the published 4B runs on the 311 shared tasks: identical file sets on 246, at least one shared file on 257 (sampling at temperature 0.7, so not identical).
- Raw outputs (git-ignored): `runs/codescout/pool313_output.jsonl`, plus the two partial runs.
- Timing in the ranked files (2026-11-13): `latency_s` = the task's `wall_time_seconds` (mean 38.7 s, 4 workers sharing the GPU) plus the conversion; `gpu_s` = batch wall time / tasks (spec §4.6): 14.75 s for every task (2026-11-18, `--timing-batch 1`). That is the rate of the second attempt's batch (261 tasks; mean 2.74 tasks running at once, 70 s with none running). The first attempt's batch (52 tasks, 24.75 s each) is not used: its workers hung, so on average 1.22 tasks ran at once and for 315 s none ran, and spec §4.6 assumes a fixed concurrency. Batches are found from the event timestamps. These are provisional L4 numbers (4 workers on one GPU); the final timing is re-measured on the Stage 2 GPU (test H7 in `docs/plans/2026-11-18-stage2-hardware.md`). Before this fix `latency_s` held only the conversion (~0.007 s) and `gpu_s` the per-task wall time.
- Paper check (file-level F1, the fork's `eval_infer.py` method, gold files from `OpenHands/SWE-bench_Verified-locagent`): **ours 68.65** vs published 69.24 on our 313 tasks; published 68.52 on all 500 = paper.
- Converted to spans (`reports/stage1/codescout.ranked.jsonl`, committed for the T11 runner; decision 0009): 311 spans; 38 tasks get none (9 no answer, 24 name code that is not there, 5 ambiguous name). They score 0 in Stage 1 (decision 0010). `--strict-names` (`reports/stage1/codescout.strict.ranked.jsonl`): 269 spans, 69 tasks with none.

## Re-timing on an Insomnia L40S (decision 0017, H7)
Files in [`infra/insomnia/codescout-retime-l40s-50/`](insomnia/codescout-retime-l40s-50/). The job serves CodeScout-4B with vLLM on one L40S (the Stage 1 flags above, bound to loopback) and runs the agent on the same node, so no GCP VM and no tunnel are involved.
```bash
bash infra/insomnia/codescout-retime-l40s-50/setup.sh        # once, on a login node (needs internet)
sbatch --export=ALL,N_TASKS=3,RUN=smoke infra/insomnia/codescout-retime-l40s-50/cs50.sbatch   # check
sbatch infra/insomnia/codescout-retime-l40s-50/cs50.sbatch   # the 50 Stage 2 tasks; resubmit to continue
```
- **One task at a time.** `run_codescout_timed.py` starts the fork's runner once per task with one worker and reads vLLM's `/metrics` before and after. `gpu_s` is the change in the request-time sum (the Stage 2 rule in `cvc.cost`); `latency_s` is the task's `wall_time_seconds`, as in Stage 1. Cloning the repo, Python start-up and dataset loading are outside both. Server start-up and two warm-up requests are timed apart from the tasks.
- **Unusable tasks are set aside, not scored.** A task goes to `failures.jsonl` when the fork reports an error, the conversation lost the server, or `gpu_s` is not within (0, wall time]. The job exits non-zero until all tasks are in `timing.jsonl`.
- **A task that runs out of context is not a failure.** When the model fills its 40,960 tokens, the conversation ends without an answer. That is the model's own outcome, so the task is timed and kept as an empty answer (`context_overflow` in `timing.jsonl`), as in Stage 1 (decision 0010). Re-running it until it answers would keep only the lucky samples.
- **Exactly 4 CPUs (decision 0017).** `burst` allows 6,400 MB per CPU, so asking for more than 25,600 MB (25G) with 4 CPUs makes Slurm add CPUs (32G gave 6). The job asks for 16G and stops unless `nproc` is 4; one run peaked at 4.3 GiB.
- **Convert** as above, with `--timing-file <out>/timing.jsonl` in place of `--timing-batch`. The conversion stops if a task has no measurement.
- **The model's shell commands run on the compute node as the submitting user** (the fork's `--runtime local`, the same as on the throwaway VM above). Clones go to `/tmp/cs_testbed_<job>` and are removed when the job ends.

## Guarding long runs
On a GCP VM, run [`infra/watchdog.sh`](watchdog.sh) in its own tmux session next to the run. It powers the machine off, so not on Insomnia or a laptop. It stops the run and schedules a shutdown (+30 min, `sudo shutdown -c` cancels) when the run finishes, makes no progress for 20 min, or passes 4 h. Do not rely on polling from a laptop: Columbia's gcloud login expires after about an hour.
```bash
tmux new-session -d -s watchdog "bash ~/codescout/watchdog.sh ~/codescout/run.log <out_dir> > ~/codescout/watchdog.log 2>&1"
```
The first version used `cat $(find ...)`; with no output file yet, `cat` read stdin and blocked, so it was silent the whole run. The fixed script was checked with `DRY_RUN=1 INTERVAL_S=1 STALL_S=3`: it reports a stall with an empty output dir, and stops on `RUN_DONE`.

## Convert (on a laptop)
```bash
uv run python -m cvc.methods.codescout --locations <out>/.../output.jsonl \
  --timing-batch 1 --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/codescout.ranked.jsonl
# run outside a sandbox that blocks writing .gitmodules (task checkouts need it)
# add --strict-names for the sensitivity check (decision 0009)
```
