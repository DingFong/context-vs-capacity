# Stage 2 hardware: current thinking and a test plan for the team

- Status: draft test plan (2026-11-18, Ting-Feng with Claude). Not a decision: when the tests are done, decision 0016 (not yet written) records the setup and supersedes or confirms decision 0014.
- Related: decisions 0004, 0006, 0012–0014; spec §4.6 (cost) and §4.7 (compute); scripts in `infra/insomnia/split-test/`; G1 procedure in `infra/RUNBOOK.md` on branch `t6-harness-spike`.

## How to take part
1. **Get the files.** The plan and scripts are on `main`. On Insomnia, in your checkout of `context-vs-capacity` (department scratch, as for T11): `git switch main && git pull`. Run every command below from the repo root.
2. **Pick a test** from the table and say so in the issue, so two people do not run the same one. Tests on Insomnia need the Columbia VPN. The "Where" column says which machine each test needs.
3. **Report** in the GitHub issue "Stage 2 hardware tests": one comment per test, starting with its number and pass/fail (e.g. "H1: pass"), with the outputs the test asks for. A failure is a useful result: post the error. Ting-Feng copies the results into the table at the end.
4. **Spending:** only H3 uses credit (about $1–2, approved by Ting-Feng on 2026-11-18; no need to ask). Stop the VM when you finish.

## Why we need a test
Stage 2 needs four things from hardware:
1. **One GPU type for every timed number:** the 4B and 30B solver runs, plus the re-timing of semantic and CodeScout retrieval. GPU-seconds from different card types cannot be compared.
2. **Memory:** the 30B in FP8 (29.0 GiB of weights) at a 65,536-token context needs a 48 GB card (decision 0014). Both models in BF16 need an 80–96 GB card. The 80–96 GB setup is the best one, since the 30B then is the model of decision 0001 with no FP8 caveat.
3. **Docker on x86 Linux** for OpenHands and the SWE-bench scorer.
4. **Budget:** about $400 of GCP course credit across four accounts.

What we can get today (checked 2026-11-18 in GCP project `cvc-siri-2026`; options that need a new quota application are left out):

| Option | Result |
|---|---|
| GCP G4, full RTX PRO 6000 96 GB (`g4-standard-48`, about $4.50/h) | us-central1: out of stock (17:17 and 18:11). Other US regions: quota 0. |
| GCP G4, half card 48 GB (`g4-standard-24`) | us-central1: out of stock. Other US regions: not offered. |
| GCP A100 40/80 GB, H100 | Quota 0 everywhere. |
| GCP L4 24 GB | Available (G1 passed on `cvc-dev-l4`, `reports/g1.md` on `t6-harness-spike`), but the 30B does not fit. |
| Insomnia `burst` | A6000 48 GB, L40, L40S ×2, H100 80 GB ×2, R6000 ×8 (exact model unknown). Free, but no Docker. |

## The setup we want to test
**vLLM on Insomnia, OpenHands on GCP.** vLLM serves the solver on one Insomnia `burst` GPU. OpenHands, the task containers and the scorer run on a GCP VM with Docker. A reverse SSH tunnel joins the two, and the Insomnia side opens it, because a GCP VM cannot reach Insomnia without the Columbia VPN:

```
Insomnia GPU node                         GCP VM (Docker)
vLLM :8000  <-- ssh -R (opened here) -->  127.0.0.1:8001 --socat--> 172.17.0.1:8000 <-- OpenHands containers
```

- **Why:** 48–80 GB cards at no cost, and one GPU type for every timing. The GCP VM needs no GPU.
- **Card choice:** an H100 lets both models run in BF16 (the best setup). An L40S has native FP8 for the 30B. An A6000 has no FP8 hardware, so the 30B runs slower there, which biases the cost comparison against it. We use the best card that we can schedule reliably.
- **Risks:** queue wait and preemption on `burst`, tunnel drops, and Insomnia's December maintenance (date unknown; Stage 2 is planned to run until Dec 6).

**Fallbacks:** (B) GCP G4 if stock appears: `-48` gives the best setup, `-24` matches decision 0014. (C) A different card for each model, with cost compared in dollars at stated prices. This is the weakest option. (D) If H1 or H3 fails and H8 finds no G4 by Sun Nov 22: decision 0015 (proposed) applies, and Stage 2 runs the 4B only on GCP L4, with no 30B run.

## Measurement rules (for any setup; decision 0016 will fix them)
- **Solver GPU time** = the sum of vLLM's server-side processing time over a task's requests. The OpenHands tool time on the VM is not GPU time. End-to-end wall time and billed VM time are reported separately. This replaces spec §4.6's "batch GPU wall time ÷ tasks".
- **Peak memory** = weights + the largest KV-cache use during the run (vLLM `/metrics`) + overhead. Not `nvidia-smi`, because vLLM reserves memory up front.
- **Infrastructure failures** (preemption, tunnel drop, VM restart): rerun the task in full and count the reruns. They never count as unresolved.
- **Dollars:** Insomnia is free for us, so we state one reference price per GPU type. GPU-seconds stay the primary axis.
- **CPU-only retrieval** (BM25, RepoMap) counts as 0 GPU-seconds; its `latency_s` (about 7 s per task) is reported next to it. We do not convert CPU time to dollars: it is small next to the solver's GPU time (G1: 112 s of agent time on an L4).

## Tests
Target: H1–H3 by Fri Nov 20, H4–H7 by Sun Nov 22, then decision 0016 and the 5-task budget pilot (gate G3).

| # | Test | Where | Needs | Pass means |
|---|---|---|---|---|
| H1 | Compute-node network and GPU list | Insomnia | — | A compute node can SSH out, or can reach the login node on port 22 |
| H2 | 4B served by vLLM on Insomnia | Insomnia | — (can start now) | `/v1/models` answers; metric names recorded |
| H3 | G1 task end to end through the tunnel | Insomnia + GCP VM (one or two people) | H1, H2 | Official SWE-bench report for the task, zero infrastructure errors |
| H4 | 30B on the candidate cards | Insomnia | H2 | Loads at 65,536 tokens, tool calls parse, tokens/s recorded |
| H5 | Per-task metric capture | laptop (code) | H2 names, H3 run | GPU time, peak KV and wall time logged for the H3 task |
| H6 | Queue wait; tunnel-drop detection | Insomnia (+ GCP VM) | H3 for the drop part | Wait per card type recorded; a dropped run is flagged |
| H7 | Retrieval re-timing on the chosen card | Insomnia | H4 | Both run on that card without Docker |
| H8 | G4 retry in us-central1 (deleted at once) | GCP (gcloud) | — | A G4 machine is created |

If H1 fails both ways, H3 and H6 cannot work: stop and fall back to B, or to D if no G4 appears by Nov 22 (decision 0015: 4B only on L4; H4, H6 and H7 on Insomnia are then not needed).

### H1. Compute-node network
On a login node: `bash infra/insomnia/split-test/probe.sh 2>&1 | tee probe.out`, then post `probe.out`. It only lists nodes, holds one GPU for a few seconds, and tries huggingface.co and github.com. On the "outbound SSH" line, `Permission denied (publickey)` is the good result.

### H2. 4B on Insomnia
```
bash infra/insomnia/split-test/vllm_setup.sh            # login node: installs vLLM 0.10.2, downloads the 4B
sbatch infra/insomnia/split-test/vllm_serve.sbatch       # prints the job id J
L=/insomnia001/depts/edu/users/$USER/split-test
grep -m1 "Application startup complete" $L/vllm-J.out  # wait for this line: the server is up
N=$(cat $L/node-J.txt)
curl -s http://$N:8000/v1/models
curl -s http://$N:8000/metrics | grep -E '^vllm:(request_.*time|kv_cache_usage|gpu_cache_usage)' | cut -c1-120 | sort -u
scancel J                                                # when done, so the GPU is freed
```
Post: the GPU line and the "Model loading took" line from `vllm-J.out`, the two `curl` outputs, and "files in scratch env" from setup. If the login node cannot reach `$N:8000`, say so: then the tunnel in H3 must start on the compute node.

### H3. G1 through the tunnel (about $1–2)
Two roles, which one person can do alone: **Insomnia side** (vLLM job and tunnel) and **VM side** (GCP VM and the G1 run). If two people split them, agree on a time slot first: the vLLM job and the VM must run at the same time. Run long-lived commands (vLLM aside) inside `tmux`, so they survive a closed terminal.
1. **VM up (VM side):** `gcloud compute instances start cvc-dev-l4 --zone=northamerica-northeast2-b --project=cvc-siri-2026`. Give the Insomnia side the external IP (it changes on every start): `gcloud compute instances describe cvc-dev-l4 --zone=northamerica-northeast2-b --project=cvc-siri-2026 --format='value(networkInterfaces[0].accessConfigs[0].natIP)'`. Check that nothing listens on 172.17.0.1:8000 yet: `ss -ltn | grep 8000`.
2. **Tunnel key (Insomnia side, once):** on Insomnia, `ssh-keygen -t ed25519 -f ~/.ssh/cvc_gcp -N ""`; give the line in `~/.ssh/cvc_gcp.pub` to the VM side.
3. **Tunnel user and relay (VM side):** a user that can only forward one port, and a relay from the Docker bridge to it:
   ```
   sudo useradd -m -s /usr/sbin/nologin cvctunnel
   sudo -u cvctunnel mkdir -m 700 /home/cvctunnel/.ssh
   echo 'restrict,port-forwarding,permitlisten="127.0.0.1:8001" <the .pub line>' | sudo -u cvctunnel tee /home/cvctunnel/.ssh/authorized_keys
   sudo apt-get install -y socat
   tmux new -d -s relay 'socat TCP-LISTEN:8000,bind=172.17.0.1,fork,reuseaddr TCP:127.0.0.1:8001'
   ```
4. **Open the tunnel (Insomnia side):** start H2's server (job J on node N). Then, inside `tmux` on the login node:
   - if H1 showed the compute node can SSH out: `srun --jobid=J --overlap --pty ssh -i ~/.ssh/cvc_gcp -N -o ServerAliveInterval=30 -R 127.0.0.1:8001:localhost:8000 cvctunnel@<VM IP>`
   - otherwise, from the login node itself: `ssh -i ~/.ssh/cvc_gcp -N -o ServerAliveInterval=30 -R 127.0.0.1:8001:N:8000 cvctunnel@<VM IP>`
5. **Check (VM side):** `curl --max-time 10 http://172.17.0.1:8000/v1/models` lists the 4B.
6. **Run (VM side):** in `infra/RUNBOOK.md` on `t6-harness-spike`, repeat the as-run sections "Step 3 inference (2026-11-05)" and "Step 4 official evaluation (2026-11-05)", with the same config `runs/g1/qwen3-4b-docker.json` (it already points at 172.17.0.1:8000). Change only the names so nothing is overwritten: output directory `runs/g1/split-infer`, converted file `runs/g1/split.swebench.jsonl`, run ids `g1-split-gold` and `g1-split-model`. The gold check (`--predictions_path gold`) can be skipped; it does not use the tunnel. Post the official report, the `cvc.g1 inference`, `predictions` and `report` check results, and the inference wall time.
7. **Stop (VM side):** `gcloud compute instances stop cvc-dev-l4 --zone=northamerica-northeast2-b --project=cvc-siri-2026`. Insomnia side: `scancel J`.

### H4. 30B on the candidate cards
`MODELS="Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8" bash infra/insomnia/split-test/vllm_setup.sh` (29 GiB into scratch). Then, for each card you can get (`l40s`, `h100`, `A6000`):
```
sbatch --gres=gpu:l40s:1 --export=ALL,MODEL=Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8,TOOL_PARSER=qwen3_coder infra/insomnia/split-test/vllm_serve.sbatch
# when up (node N), time a 500-token reply:
time curl -s http://N:8000/v1/completions -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8","prompt":"Write a long Python tutorial.","max_tokens":500,"min_tokens":500}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["usage"])'
```
Do the same timing with the 4B on the same card. Post per card: loads or not (with the error if not), the log lines with "KV cache" and "Maximum concurrency", and both timings. If `qwen3_coder` is not a known parser in this vLLM version, post the error. On an H100, also try the BF16 checkpoint `Qwen/Qwen3-Coder-30B-A3B-Instruct` (57 GiB download; add `--mem=96G`).

### H5–H8
- **H5:** from the metric names found in H2, write the logging that turns vLLM's per-request timings and KV usage into per-task numbers. Check it on the H3 task.
- **H6, queue wait:** over two days, submit `vllm_serve.sbatch` for each card type a few times, `scancel` each job once it starts, and post `sacct -u $USER -S 2026-11-19 -n -o JobID,Submit,Start,NodeList,AllocTRES%40`.
- **H6, tunnel drop:** during one rerun of H3 step 6, stop the tunnel (Ctrl-C in its `tmux`). Then run the G1 check from the RUNBOOK on the output, `PYTHONPATH=src python3 -B -m cvc.g1 inference <output.jsonl> --instances runs/g1/instances.txt` (as in the RUNBOOK's Step 3). Pass means it rejects the run (an infrastructure failure we would rerun) instead of accepting a broken trajectory.
- **H7:** semantic and CodeScout on the card chosen after H4, on the same 5 tasks used before.
- **H8:** rerun the G4 creation check in us-central1 a few times; any VM created is deleted at once.

## Open questions
- Siri: did the Oct 22 A100 80GB + L4 quota request get approved? Which GPU did semantic retrieval run on, and why is its `gpu_s` 0 in `stage1_summary.csv` (93 s latency per task): CPU, or GPU time not recorded? When is Insomnia's December maintenance?
- Everyone: how much credit is left on each account?

## Results
| # | Date | Who | Result |
|---|---|---|---|
| H1 | 2026-11-19 | Siri (`heysiridu`) | Pass. `ins081` (RTX A6000) outbound SSH to github.com:22 and compute→login :22 open; queue wait 7 s; 6 H100s busy ([#33](https://github.com/DingFong/context-vs-capacity/issues/33#issuecomment-7022276508)). |
| H2 | 2026-11-23 | Siri (`heysiridu`) | Pass. L40S (`ins063`, job `14073363`): 4B BF16 7.6065 GiB (8.85 s), KV cache 31.70 GiB / 3.52x concurrency at 65,536 tokens; recorded `vllm:request_*` and cache metrics ([#33](https://github.com/DingFong/context-vs-capacity/issues/33#issuecomment-7119886850)). |
| H3 | 2026-12-01 | Byeolah (`Byeolah-Kwon`) | Pass. L40 (`ins037`, job `14222419`) + `cvc-dev-cpu` (`n2-standard-8`): `sympy__sympy-15875` (`g1-split-model`) completed 1, resolved 0, empty 0, errors 0 (~7 min infer, 82 s score). Notes: pin `transformers<5`, set `max_output_tokens: 4096`, run `swebench-infer` from `~/benchmarks` ([#33](https://github.com/DingFong/context-vs-capacity/issues/33#issuecomment-7332401962)). |
| H4 | 2026-12-02 | Ting-Feng (`th3192`) | Pass (L40S chosen for 0016). L40S (`ins059`): 30B FP8 `29.10 GiB`, `10.36 GiB` KV, `1.73x`, `qwen3_coder` parsed, 500 tok `6.01s`/`5.51s` (14m wait); 4B `7.61 GiB`, `32.18 GiB` KV, `3.58x`, `6.68s`/`6.66s` (30s wait). A6000 (`ins088`/`094`): 59–100m wait + Marlin non-native FP8 warning. H100: cancelled after >5m `PD` ([#33](https://github.com/DingFong/context-vs-capacity/issues/33#issuecomment-7363383374)). |
| H5 | 2026-12-08 | Ting-Feng (`th3192`) | Pass. `src/cvc/cost.py` + `scripts/run_stage2.py` logged all P0 metrics on Insomnia L40S (`ins039`, job `14308758`) + `cvc-dev-cpu` across 10 4B runs (`reports/2026-12-08-g3-pilot.json`) and 1 30B FP8 run (`reports/2026-12-08-30b-django.json`, job `14312337`). H3 task (`sympy__sympy-15875`, 4B `tool`): `gpu_s=43.86 s <= wall_s=77.0 s`, `tool_time_s=1.29 s`, `in_tokens=247,088`, `out_tokens=2,318`, `peak_mem_gb=12.03 GiB` (analytical per 0016; KV gauge `6` samples, max `13.6%`). All 11 runs satisfy `0 < gpu_s <= wall_s`; note KV gauge polling had `0` samples on the last 6 of 10 4B runs (cross-check only per 0016). |
| H6 | 2026-12-08 | Ting-Feng (`th3192`) | Pass (tunnel drop); queue wait covered by H1/H4 observations. Deliberate tunnel drop on `sympy__sympy-15875` (`ins039`, job `14308758`) logged `ConversationErrorEvent` (`LLMServiceUnavailableError`, `error: null`), missed by PR #38 `f2d3e56`. Patched `src/cvc/infra_check.py` + regression test (`tests/test_infra_check.py`): `cvc.infra_check runs/g3/session-14308758/h6-output.jsonl --instances ...` rejects with `RERUN sympy__sympy-15875: infra_error:ServiceUnavailableError` (`exit=1`). Separate multi-day `sacct` polling was skipped because decision 0016 already fixed L40S using H1/H4 queue observations (L40S `30 s` / `14 min`, A6000 `7 s`–`100 min`, H100 busy/`>5 min PD`). |
| H7 | | | |
| H8 | 2026-11-19 | Ting-Feng (Claude) | Attempt 1: fail. `g4-standard-48` and `-24` stockout in us-central1-b, -c, -f; no VM created ([#33](https://github.com/DingFong/context-vs-capacity/issues/33#issuecomment-7015533464)). Retry before Nov 22. |
