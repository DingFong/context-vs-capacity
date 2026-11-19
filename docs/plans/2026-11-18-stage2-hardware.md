# Stage 2 hardware: current thinking and a test plan for the team

- Status: draft test plan (2026-11-18, Ting-Feng with Claude). Not a decision: when the tests are done, decision 0015 records the setup and supersedes or confirms decision 0014.
- Related: decisions 0004, 0012–0014; spec §4.6 (cost) and §4.7 (compute); scripts in `infra/insomnia/split-test/`; G1 procedure in `infra/RUNBOOK.md` (branch `t6-harness-spike`).
- **How to take part:** pick up the test with your name, follow its steps, and post the output in the Stage 2 hardware issue (one comment per test, starting with its number, e.g. "H1: pass"). Ting-Feng copies the results into the table at the end.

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
| GCP L4 24 GB | Available (G1 passed on `cvc-dev-l4`), but the 30B does not fit. |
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

**Fallbacks:** (B) GCP G4 if stock appears: `-48` gives the best setup, `-24` matches decision 0014. (C) A different card for each model, with cost compared in dollars at stated prices. This is the weakest option.

## Measurement rules (for any setup; decision 0015 will fix them)
- **Solver GPU time** = the sum of vLLM's server-side processing time over a task's requests. The OpenHands tool time on the VM is not GPU time. End-to-end wall time and billed VM time are reported separately. This replaces spec §4.6's "batch GPU wall time ÷ tasks".
- **Peak memory** = weights + the largest KV-cache use during the run (vLLM `/metrics`) + overhead. Not `nvidia-smi`, because vLLM reserves memory up front.
- **Infrastructure failures** (preemption, tunnel drop, VM restart): rerun the task in full and count the reruns. They never count as unresolved.
- **Dollars:** Insomnia is free for us, so we state one reference price per GPU type. GPU-seconds stay the primary axis.

## Tests
Owners are proposed; swap among yourselves if needed. Target: H1–H3 by Fri Nov 20, H4–H7 by Sun Nov 22, then decision 0015 and the 5-task budget pilot (gate G3).

| # | Test | Proposed owner | Cost | Pass means |
|---|---|---|---|---|
| H1 | Compute-node network and GPU list | Siri | free | A compute node can SSH out, or can reach the login node on port 22 |
| H2 | 4B served by vLLM on Insomnia | Victor | free | `/v1/models` answers; metric names recorded |
| H3 | G1 task end to end through the tunnel | Victor (Insomnia) + Byeolah (VM) | about $1–2 | Official SWE-bench report for the task, zero infrastructure errors |
| H4 | 30B on the candidate cards | Victor | free | Loads at 65,536 tokens, tool calls parse, tokens/s recorded |
| H5 | Per-task metric capture | Ting-Feng | free | GPU time, peak KV and wall time logged for the H3 task |
| H6 | Queue wait and tunnel-drop recovery | Victor | free | Wait per card type recorded; a dropped run is detected |
| H7 | Retrieval re-timing on the chosen card | Siri (semantic), Ting-Feng (CodeScout) | free | Both run on that card without Docker |
| H8 | G4 retry in us-central1 (deleted at once) | Ting-Feng | cents if created | A G4 machine is created |

H2–H7 depend on H1. If H1 fails both ways, stop and fall back to B or C.

### H1. Compute-node network (Siri)
On a login node: `bash infra/insomnia/split-test/probe.sh 2>&1 | tee probe.out`, then post `probe.out`. It only lists nodes, holds one GPU for a few seconds, and tries huggingface.co and github.com. On the "outbound SSH" line, `Permission denied (publickey)` is the good result.

### H2. 4B on Insomnia (Victor)
```
# login node, repo root (compute nodes may have no internet, so install here)
bash infra/insomnia/split-test/vllm_setup.sh
sbatch infra/insomnia/split-test/vllm_serve.sbatch
# when the job log in /insomnia001/depts/edu/users/$USER/split-test/ shows the server is up:
N=$(cat /insomnia001/depts/edu/users/$USER/split-test/node.txt)
curl -s http://$N:8000/v1/models
curl -s http://$N:8000/metrics | grep -E '^vllm:(request_.*time|kv_cache_usage|gpu_cache_usage)' | cut -c1-120 | sort -u
```
Post: the GPU line from the job log, the model-loading time, the `curl` outputs, and the line "files in scratch env" from setup. If the login node cannot reach `$N:8000`, say so: then the tunnel must start on the compute node.

### H3. G1 through the tunnel (Victor + Byeolah, about $1–2)
1. **VM up (Byeolah or Ting-Feng):** `gcloud compute instances start cvc-dev-l4 --zone=northamerica-northeast2-b --project=cvc-siri-2026`. Note its external IP. Check that nothing else listens on 172.17.0.1:8000 (`ss -ltn`).
2. **Tunnel key (Victor):** on Insomnia, `ssh-keygen -t ed25519 -f ~/.ssh/cvc_gcp -N ""`, then send the `.pub` line to Byeolah.
3. **Tunnel user (Byeolah, on the VM):** create a user that can only forward one port:
   ```
   sudo useradd -m -s /usr/sbin/nologin cvctunnel
   sudo -u cvctunnel mkdir -m 700 /home/cvctunnel/.ssh
   echo 'restrict,port-forwarding,permitlisten="127.0.0.1:8001" <the .pub line>' | sudo -u cvctunnel tee /home/cvctunnel/.ssh/authorized_keys
   sudo apt-get install -y socat
   socat TCP-LISTEN:8000,bind=172.17.0.1,fork,reuseaddr TCP:127.0.0.1:8001 &
   ```
4. **Open the tunnel (Victor):** with H2's server running, from the compute node (`srun --jobid=<vLLM job id> --overlap --pty bash`) or the login node, depending on H1:
   `ssh -i ~/.ssh/cvc_gcp -N -o ServerAliveInterval=30 -R 127.0.0.1:8001:<node or localhost>:8000 cvctunnel@<VM IP>`
5. **Check (Byeolah):** `curl --max-time 10 http://172.17.0.1:8000/v1/models` lists the 4B.
6. **Run (Byeolah):** repeat steps 3–5 of the "November 5 recovery" in `infra/RUNBOOK.md` (`t6-harness-spike`) with a new output directory, `runs/g1/split-infer`. Post the official report and how long the inference took.
7. **Stop the VM** when done: `gcloud compute instances stop cvc-dev-l4 --zone=northamerica-northeast2-b --project=cvc-siri-2026`.

### H4. 30B on the candidate cards (Victor)
`MODELS="Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8" bash infra/insomnia/split-test/vllm_setup.sh`, then for each card you can get (`l40s`, `h100`, `A6000`):
`sbatch --gres=gpu:l40s:1 --export=ALL,MODEL=Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8,TOOL_PARSER=qwen3_coder infra/insomnia/split-test/vllm_serve.sbatch`
Post: whether it loads, the "KV cache" and "maximum concurrency" lines from the log, and tokens/s for a 500-token reply. If `qwen3_coder` is not a known parser in this vLLM version, post the error. On an H100, also try the BF16 checkpoint `Qwen/Qwen3-Coder-30B-A3B-Instruct` (57 GiB).

### H5–H8
- **H5 (Ting-Feng):** from the H2 metric names, write the logging that turns vLLM's per-request timings and KV usage into per-task numbers. Check it on the H3 task.
- **H6 (Victor):** submit vLLM jobs for each card type several times over two days and post the queue waits. During one H3 rerun, kill the tunnel and check that our runner marks the task as an infrastructure failure.
- **H7:** semantic (Siri) and CodeScout (Ting-Feng) on the card chosen after H4, on the same 5 tasks used before.
- **H8 (Ting-Feng):** rerun the G4 creation check in us-central1 a few times; any VM created is deleted at once.

## Open questions
- Siri: did the Oct 22 A100 80GB + L4 quota request get approved? Which GPU did semantic retrieval run on? When is Insomnia's December maintenance?
- Everyone: how much credit is left on each account?

## Results
| # | Date | Who | Result |
|---|---|---|---|
| H1 | | | |
| H2 | | | |
| H3 | | | |
| H4 | | | |
| H5 | | | |
| H6 | | | |
| H7 | | | |
| H8 | | | |
