# Runbook

Exact commands **as they were actually run**, with dates and results. Commands below are planned and marked NOT YET RUN until someone runs them; then replace the plan with what really happened.

## G1: harness spike (plan Task 6, issue #6, joint session, Byeolah drives)

**What G1 proves:** our setup can take one SWE-bench task through the whole path: the solver writes a patch, then the official harness scores it. **Pass = an official report that lists the task as resolved or unresolved.** Whether the 4B actually solves it does not matter. Timebox: 3 working days from GPU access, then fall back to mini-swe-agent (decision 0003).

**The pieces, in plain words**

| Piece | What it does |
|---|---|
| **Docker** | Every SWE-bench task ships as its own container with the repo and its dependencies. Both the agent and the scorer run code inside it |
| **vLLM** | Serves the model on the GPU as an OpenAI-compatible web API on `localhost:8000` |
| **CodeScout's OpenHands fork** (`adityasoni9998/benchmarks`, branch `agentic_code_search`) | The agent harness. `swebench-infer` lets the model read, edit and test the repo inside the task's container; `swebench-eval` converts the output and runs the official scorer |
| **`swebench` harness** | The official scorer: applies a patch in a fresh container and runs the hidden tests |

**Which machine:** the shared GCP dev VM. An L4 GPU is enough for the 4B; for Part A any x86 Linux VM with Docker works. Not Insomnia, which has no Docker, and not a Mac, because the task images are x86.

**Before the session, check:** the VM exists, `docker run hello-world` works, `uv --version` works, and there is at least 100 GB of free disk for task images. Keep everything for this repo in a checkout of `context-vs-capacity` on the VM; run fork commands inside the fork's own checkout and write outputs to `context-vs-capacity/runs/g1/` using absolute paths.

### Part A: no GPU needed, so do it even if the quota is still pending

**G1 status (2026-11-04): NOT PASS**

- Qwen3-4B-Instruct-2507 served successfully through vLLM.
- Direct LiteLLM inference succeeded.
- OpenHands inference on `sympy__sympy-15875` failed with HTTP 404 (`litellm.NotFoundError`).
- No model patch was generated.
- November 5 diagnosis: Docker-local `localhost:8000` reached the agent server, not host vLLM. The corrected configuration and remaining commands are below. Decision 0003 still requires mini-swe-agent if the three-working-day deadline has expired.

1. Pick the task, `mkdir -p runs/g1`, and save its SWE-bench id:
   ```bash
   cd context-vs-capacity && mkdir -p runs/g1
   head -1 data/subset50.jsonl | python3 -c "import json,sys; print(json.load(sys.stdin)['original_inst_id'])" > runs/g1/instances.txt
   ```
2. Prove Docker and scoring work by scoring that task's **gold patch** (the real fix), which should come out *resolved*:
   ```bash
   uv run --with swebench python -m swebench.harness.run_evaluation \
       --dataset_name princeton-nlp/SWE-bench_Verified --predictions_path gold \
       --instance_ids $(cat runs/g1/instances.txt) --run_id g1-gold --max_workers 1
   ```
3. Set up the CodeScout OpenHands fork.

   - Repository: https://github.com/adityasoni9998/benchmarks
   - Branch: `agentic_code_search`
   - Commit SHA: `7cf83b841010d1cc939745a155dc53d99ff8bf22`
   - Environment: GCP `cvc-dev-l4`
   - Status: checkout and SDK submodule are present; retained logs prove the Python environment and task container ran. The exact `make build` result was not retained.

### Part B: needs a GPU

Status: inference was attempted and failed; the original commands below are historical instructions, superseded by the November 5 recovery procedure.

4. Serve the 4B (leave it running in its own terminal):
   ```bash
   vllm serve Qwen/Qwen3-4B-Instruct-2507 --max-model-len 131072 --seed 0
   ```
5. Historical configuration (caused the Docker-local 404; do not reuse for Docker inference). Point the fork at it. Create `.llm_config/qwen3-4b.json` inside the fork. The `openai/` prefix is how the fork's LiteLLM layer names an OpenAI-compatible server; verify it with `validate-cfg` and adjust if it complains:
   ```json
   {"model": "openai/Qwen/Qwen3-4B-Instruct-2507", "base_url": "http://localhost:8000/v1", "api_key": "EMPTY"}
   ```
   ```bash
   uv run validate-cfg .llm_config/qwen3-4b.json
   ```
6. Run the agent on the one task. Its output path is printed at the end; record it here: `<infer output.jsonl>`.
   ```bash
   uv run swebench-infer .llm_config/qwen3-4b.json --dataset princeton-nlp/SWE-bench_Verified \
       --split test --max-iterations 100 --workspace docker --select /abs/path/to/context-vs-capacity/runs/g1/instances.txt
   ```
7. Convert and score it officially, then check the predictions file in the cvc repo:
   ```bash
   uv run swebench-eval <infer output.jsonl> --output-file /abs/path/to/context-vs-capacity/runs/g1/results.swebench.jsonl
   # in context-vs-capacity: uv run python -c "from cvc.predictions import validate_predictions; ..."
   ```
8. Copy one trajectory to `tests/fixtures/openhands_traj.json` (needed by T12) and write `reports/g1.md`: pass or fail, wall time, and the paths above.

## November 5 recovery: Docker model endpoint and evidence checks

### Actually run (2026-11-05)

From `/home/byeolahkwon/context-vs-capacity`:

```bash
docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'
# 172.17.0.1
PYTHONPATH=src python3 -B -m cvc.g1 config \
  /home/byeolahkwon/benchmarks/.llm_config/qwen3-4b.json \
  runs/g1/qwen3-4b-docker.json --base-url http://172.17.0.1:8000/v1
# config: OK; original config preserved
uv run --offline --frozen pytest tests/test_g1.py -v
# Before implementation: collection failed because cvc.g1 did not exist.
uv run --offline --frozen pytest tests/test_g1.py tests/test_predictions.py -v
# After implementation: 19 passed.
uv run --offline --frozen pytest
# Collection failed: rank_bm25 missing from existing environment. No install performed.
uv run --offline --frozen pytest --ignore=tests/methods/test_bm25.py
# 61 passed, 3 deselected, 5 xfailed. Full suite remains blocked by missing rank_bm25.
```

From `/home/byeolahkwon/benchmarks`:

```bash
PYTHONDONTWRITEBYTECODE=1 /home/byeolahkwon/benchmarks/.venv/bin/python \
  -m benchmarks.scripts.validate_cfg \
  /home/byeolahkwon/context-vs-capacity/runs/g1/qwen3-4b-docker.json
# LLM configuration is valid. This validates schema, not connectivity.
```

The corrected config is an ignored local run artifact. Recreate it with the
`config` command on another machine, using that machine's bridge gateway.
Exclusive creation prevents accidentally replacing earlier configurations.
The pinned SDK starts a bridge-networked agent server on container port 8000.
Its `localhost:8000` cannot address host vLLM; `host.docker.internal` is also
not automatically configured by this Linux launcher. No fork source edit is
needed when vLLM binds to the reachable bridge address.

### Planned next commands — NOT YET RUN; require approval for cloud usage

Do not start a second server if vLLM is already running. Check the existing bind
address and serving flags first. The commands below retain BF16, seed 0, 128K,
and 100 iterations. If 128K fails on the L4, retain the error and record any cap
change through the decision process rather than silently reducing it. If the
three-working-day deadline has expired, use decision 0003's fallback instead.

1. Recheck the bridge gateway above. The following commands use the inspected
   `172.17.0.1`; update both the config and commands if it has changed. In a
   dedicated terminal, after cloud approval:

   ```bash
   set -o pipefail
   /home/byeolahkwon/vllm-env/bin/vllm serve Qwen/Qwen3-4B-Instruct-2507 \
     --host 172.17.0.1 --port 8000 --dtype bfloat16 \
     --max-model-len 131072 --seed 0 \
     --enable-auto-tool-choice --tool-call-parser hermes \
     2>&1 | tee /home/byeolahkwon/context-vs-capacity/runs/g1/vllm-recovery.log
   ```

   Native tool calls need automatic tool choice and a compatible parser; see
   [vLLM 0.10.2 tool-calling documentation](https://docs.vllm.ai/en/v0.10.2/features/tool_calling.html).
   The actual Qwen3 tool response must still be checked before the agent run.

2. Verify model listing from the host **and inside the same default Docker
   network**. This uses the task image already used by the prior attempt and
   creates a temporary container; do not run until approved:

   ```bash
   curl --fail --max-time 10 http://172.17.0.1:8000/v1/models
   docker run --rm --pull=never --network bridge \
     --entrypoint /agent-server/.venv/bin/python \
     ghcr.io/openhands/eval-agent-server:85ecfd9-sweb.eval.x86_64.sympy_1776_sympy-15875-source-minimal \
     -c 'import urllib.request; print(urllib.request.urlopen("http://172.17.0.1:8000/v1/models", timeout=10).read().decode())'
   ```

   Both must list `Qwen/Qwen3-4B-Instruct-2507`. A successful host request alone
   is insufficient. In the fork directory, check an actual tool call next:

   ```bash
   /home/byeolahkwon/benchmarks/.venv/bin/python - <<'PY'
   import litellm
   response = litellm.completion(
       model="openai/Qwen/Qwen3-4B-Instruct-2507",
       api_base="http://172.17.0.1:8000/v1", api_key="EMPTY",
       messages=[{"role": "user", "content": "Call terminal to execute: printf hello"}],
       tools=[{"type": "function", "function": {
           "name": "terminal", "description": "Execute a shell command",
           "parameters": {"type": "object", "properties": {
               "command": {"type": "string"}}, "required": ["command"]}}}],
       tool_choice="auto", max_tokens=256, seed=0,
   )
   print(response.choices[0].message)
   assert response.choices[0].message.tool_calls, "No structured tool call returned"
   PY
   ```

3. In `/home/byeolahkwon/benchmarks`, run one fresh attempt. Keep the new
   `recovery-infer` directory exclusive to this attempt; use another directory
   for subsequent retries so resume logic cannot reuse the failed output.

   ```bash
   set -o pipefail
   /home/byeolahkwon/benchmarks/.venv/bin/swebench-infer \
     /home/byeolahkwon/context-vs-capacity/runs/g1/qwen3-4b-docker.json \
     --dataset princeton-nlp/SWE-bench_Verified --split test \
     --max-iterations 100 --workspace docker --num-workers 1 --max-attempts 1 \
     --select /home/byeolahkwon/context-vs-capacity/runs/g1/instances.txt \
     --output-dir /home/byeolahkwon/context-vs-capacity/runs/g1/recovery-infer \
     2>&1 | tee /home/byeolahkwon/context-vs-capacity/runs/g1/infer-recovery.log
   ```

4. In the cvc repo, set `g1_infer` to the printed output.jsonl path and check
   it **before conversion**. The upstream fork can save `error: null` despite a
   `ConversationErrorEvent`; its exit message is not sufficient evidence.

   ```bash
   # Set g1_infer to the actual absolute output.jsonl path first.
   uv run --offline --frozen python -m cvc.g1 inference "$g1_infer" --instances runs/g1/instances.txt
   /home/byeolahkwon/benchmarks/.venv/bin/swebench-eval "$g1_infer" \
     --skip-evaluation --model-name Qwen3-4B-Instruct-2507 \
     --output-file /home/byeolahkwon/context-vs-capacity/runs/g1/recovery.swebench.jsonl
   uv run --offline --frozen python -m cvc.g1 predictions runs/g1/recovery.swebench.jsonl \
     --instances runs/g1/instances.txt
   ```

   Stop if any command fails. An empty patch stays valid for failed-run
   bookkeeping but does not exercise official tests in the installed evaluator.
   Do not invent a patch to force evaluation.

5. Use the fork's pinned SWE-bench 4.1.0 explicitly, avoiding the wrapper's
   `uv run` subprocess selecting cvc's locally installed 5.0.2. First run the
   isolated gold control, then score the actual model output. Commands run in
   `runs/g1/` so raw reports and logs stay there:

   ```bash
   cd /home/byeolahkwon/context-vs-capacity/runs/g1
   set -o pipefail
   /home/byeolahkwon/benchmarks/.venv/bin/python -m swebench.harness.run_evaluation \
     --dataset_name princeton-nlp/SWE-bench_Verified --predictions_path gold \
     --instance_ids sympy__sympy-15875 --run_id g1-gold-recovery --max_workers 1 \
     2>&1 | tee gold-recovery.log
   /home/byeolahkwon/benchmarks/.venv/bin/python -m swebench.harness.run_evaluation \
     --dataset_name princeton-nlp/SWE-bench_Verified --predictions_path recovery.swebench.jsonl \
     --instance_ids sympy__sympy-15875 --run_id g1-model-recovery --max_workers 1 \
     2>&1 | tee eval-recovery.log
   cd /home/byeolahkwon/context-vs-capacity
   uv run --offline --frozen python -m cvc.g1 report \
     runs/g1/Qwen3-4B-Instruct-2507.g1-model-recovery.json --instances runs/g1/instances.txt
   ```

   Check the gold control is resolved before running the model evaluation.
   Retain the actual report path if the installed harness names it differently,
   and inspect per-instance test logs as well as the aggregate report.

6. Capture the full agent event history, including actual file-read actions and
   observations, into `tests/fixtures/openhands_traj.json` for T12. Do not use the
   failed seven-event archive as proof of successful exploration. Update
   `reports/g1.md` with the official result, actual wall time and artifact paths.
   Run `uv run pytest` with the already-declared `bm25` group available, commit
   explicit paths, and append the finished task to `reports/PROGRESS.md`.
   Ask before pushing or closing #6. A mini-swe-agent switch also needs a numbered
   decision record, spec §7 entry, and an explicit T12 fixture-format update.

### Step 2 live preflight (2026-11-05): blocked by kernel/driver mismatch

Byeolah approved starting vLLM and Step 2 checks. No server or container was started
because the GPU driver preflight failed. Commands actually run:

```bash
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv
# Failed: could not communicate with the NVIDIA driver.
lspci -nn
# 00:03.0 NVIDIA Corporation AD104GL [L4] [10de:27b8]
uname -r
# 6.12.115+deb13.1-cloud-amd64
ls -l /dev/nvidia*
# No NVIDIA device nodes.
/usr/sbin/modinfo nvidia
# Module nvidia not found for the running kernel.
/usr/sbin/dkms status
# nvidia/620.70.06, 6.12.115+deb13-cloud-amd64, x86_64: installed
find /lib/modules -name '*nvidia*.ko*'
# NVIDIA modules exist only under 6.12.115+deb13-cloud-amd64/updates/dkms/.
ls -ld /lib/modules/6.12.115+deb13.1-cloud-amd64/build
# Missing: running kernel has no build link.
docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'
# 172.17.0.1, matching the prepared config.
docker ps --format '{{.Names}} {{.Status}}'
# No running containers.
ss -ltn 'sport = :8000'
# No listener.
```

The GPU is present, but the installed driver module targets a different kernel
release. Repair the host's kernel/driver alignment before starting vLLM. No
packages, boot configuration, or driver modules were changed. System repair or
reboot needs separate approval; do not copy a module built for another kernel.
Step 2 remains incomplete and G1 remains NOT PASS.

### Driver repair (2026-11-05): GPU access restored without reboot

Byeolah approved kernel/driver repair. APT simulation showed four new packages,
zero upgrades and zero removals. Commands actually run:

```bash
sudo -n apt-get --simulate install linux-headers-6.12.115+deb13.1-cloud-amd64 linux-headers-cloud-amd64
sudo -n apt-get install -y linux-headers-6.12.115+deb13.1-cloud-amd64 linux-headers-cloud-amd64
# Installed matching cloud/common headers, kbuild, and tracking headers metapackage.
# DKMS automatically built and installed existing nvidia/620.70.06 for the running kernel.
sudo -n /usr/sbin/modprobe nvidia
sudo -n /usr/sbin/modprobe nvidia_uvm
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used --format=csv
# NVIDIA L4, 620.70.06, 23034 MiB, 0 MiB
/usr/sbin/dkms status
# NVIDIA 620.70.06 installed for both 6.12.115+deb13 and 6.12.115+deb13.1 cloud kernels.
```

The driver version was retained. Missing headers for the running kernel had
prevented its module from being built. No reboot or service restart was needed.
The headers metapackage was added to track future cloud-kernel header updates.

### Step 2 startup after driver repair (2026-11-05)

Commands actually run from the cvc checkout:

```bash
set -o pipefail
/home/byeolahkwon/vllm-env/bin/vllm serve Qwen/Qwen3-4B-Instruct-2507 \
  --host 172.17.0.1 --port 8000 --dtype bfloat16 --max-model-len 131072 \
  --seed 0 --enable-auto-tool-choice --tool-call-parser hermes \
  2>&1 | tee runs/g1/vllm-step2.log
# Exited 1: 18.00 GiB KV cache needed; 10.85 GiB available; estimated max length 79008.
/home/byeolahkwon/vllm-env/bin/vllm serve Qwen/Qwen3-4B-Instruct-2507 \
  --host 172.17.0.1 --port 8000 --dtype bfloat16 --max-model-len 65536 \
  --max-num-seqs 1 --seed 0 --enable-auto-tool-choice --tool-call-parser hermes \
  2>&1 | tee runs/g1/vllm-step2-64k.log
```

The 65,536-token retry is a G1-only dev deviation (decision 0006), not a
validation of the original 128K Step 2 configuration. Do not include L4 pilot
measurements in the A100 comparison. Original run logs were preserved.

### Step 2 host and Docker smoke checks: PASS at 65,536 tokens

Commands actually run after the 64K server reached application startup:

```bash
set -o pipefail
/home/byeolahkwon/benchmarks/.venv/bin/python runs/g1/step2-smoke.py \
  2>&1 | tee runs/g1/step2-host-check.log
docker run --rm --pull=never --network bridge -i \
  --entrypoint /agent-server/.venv/bin/python \
  ghcr.io/openhands/eval-agent-server:85ecfd9-sweb.eval.x86_64.sympy_1776_sympy-15875-source-minimal \
  - < runs/g1/step2-smoke.py 2>&1 | tee runs/g1/step2-docker-check.log
```

Both exited 0 and printed `Step 2 models + LiteLLM structured tool call: PASS`.
The saved smoke script checks `/v1/models`, then calls LiteLLM with a terminal
tool and validates its returned JSON arguments. Both host and Docker requests
listed the expected Qwen model with `max_model_len=65536` and returned
`terminal(command="printf hello")` (151 prompt tokens, 20 completion tokens).
The tool is declared for the model response; the smoke test does not execute it.
This confirms the old container-local 404 route is corrected for these requests.

The vLLM server remains running at `http://172.17.0.1:8000/v1` (launch session
48076; API process 28383 at verification). Do not start another copy. Step 2's
functional checks pass under decision 0006; its literal 128K requirement remains
unmet on this L4. Step 3 inference and official scoring have not been rerun.

### Step 3 inference (2026-11-05): completed, patch produced

Preflight confirmed the server still advertised Qwen3-4B and max_model_len=65536.
From `/home/byeolahkwon/benchmarks`, actually ran:

```bash
set -o pipefail
/home/byeolahkwon/benchmarks/.venv/bin/swebench-infer \
  /home/byeolahkwon/context-vs-capacity/runs/g1/qwen3-4b-docker.json \
  --dataset princeton-nlp/SWE-bench_Verified --split test \
  --max-iterations 100 --workspace docker --num-workers 1 --max-attempts 1 \
  --select /home/byeolahkwon/context-vs-capacity/runs/g1/instances.txt \
  --output-dir /home/byeolahkwon/context-vs-capacity/runs/g1/recovery-infer \
  2>&1 | tee /home/byeolahkwon/context-vs-capacity/runs/g1/infer-recovery.log
```

Exit code 0. Worker ran 18:12:52.828–18:15:12.009 UTC (13:12:52–13:15:12
New York), approximately 139.2 seconds including cleanup; orchestrator progress
reported 140.48 seconds. Agent conversation finished in 112.5 seconds.

Output: `runs/g1/recovery-infer/princeton-nlp__SWE-bench_Verified-test/openai/Qwen/Qwen3-4B-Instruct-2507_sdk_85ecfd9_maxiter_100_N_initial/output.jsonl`.
The same directory contains metadata, per-instance logs and a full conversation
archive. The instance is `sympy__sympy-15875`; its 871-byte patch modifies
`sympy/functions/elementary/complexes.py`. Conversation status is `finished`.
There is one recovered AgentErrorEvent (the model called nonexistent tool
`grep`, then used the available terminal tool); no ConversationErrorEvent.

From the cvc checkout, actually ran:

```bash
set -o pipefail
PYTHONPATH=src python3 -B -m cvc.g1 inference \
  runs/g1/recovery-infer/princeton-nlp__SWE-bench_Verified-test/openai/Qwen/Qwen3-4B-Instruct-2507_sdk_85ecfd9_maxiter_100_N_initial/output.jsonl \
  --instances runs/g1/instances.txt | tee runs/g1/step3-validation.log
# inference: OK
```

Recorded usage: 245,247 cumulative prompt tokens and 2,017 completion tokens
across 11 model responses (cumulative usage is not a single context length).
The trajectory contains actual file views and an edit. Step 3 is complete with
decision 0006's 65,536-token development cap. Patch correctness is unverified;
Step 4 conversion and official evaluation have not run. G1 remains NOT PASS.

### Step 4 official evaluation (2026-11-05): G1 PASS at 65,536 tokens

From the cvc checkout, actually ran conversion and validation:

```bash
set -o pipefail
/home/byeolahkwon/benchmarks/.venv/bin/swebench-eval \
  /home/byeolahkwon/context-vs-capacity/runs/g1/recovery-infer/princeton-nlp__SWE-bench_Verified-test/openai/Qwen/Qwen3-4B-Instruct-2507_sdk_85ecfd9_maxiter_100_N_initial/output.jsonl \
  --skip-evaluation --model-name Qwen3-4B-Instruct-2507 \
  --output-file /home/byeolahkwon/context-vs-capacity/runs/g1/recovery.swebench.jsonl \
  2>&1 | tee runs/g1/step4-conversion.log
PYTHONPATH=src python3 -B -m cvc.g1 predictions runs/g1/recovery.swebench.jsonl \
  --instances runs/g1/instances.txt | tee runs/g1/step4-prediction-validation.log
# One converted entry, zero errors; predictions: OK.
```

From `/home/byeolahkwon/context-vs-capacity/runs/g1`, actually ran:

```bash
set -o pipefail
/home/byeolahkwon/benchmarks/.venv/bin/python -m swebench.harness.run_evaluation \
  --dataset_name princeton-nlp/SWE-bench_Verified --predictions_path gold \
  --instance_ids sympy__sympy-15875 --run_id g1-gold-recovery --max_workers 1 \
  2>&1 | tee gold-recovery.log
# Exit 0; resolved=1; completed=1; errors=0; evaluation progress duration 85.05s.
/home/byeolahkwon/benchmarks/.venv/bin/python -m swebench.harness.run_evaluation \
  --dataset_name princeton-nlp/SWE-bench_Verified --predictions_path recovery.swebench.jsonl \
  --instance_ids sympy__sympy-15875 --run_id g1-model-recovery --max_workers 1 \
  2>&1 | tee eval-recovery.log
# Exit 0; unresolved=1; completed=1; errors=0; evaluation progress duration 85.48s.
```

From the cvc checkout, actually ran:

```bash
set -o pipefail
PYTHONPATH=src python3 -B -m cvc.g1 report \
  runs/g1/Qwen3-4B-Instruct-2507.g1-model-recovery.json \
  --instances runs/g1/instances.txt | tee runs/g1/step4-report-validation.log
# report: OK
```

The official aggregate report explicitly lists `sympy__sympy-15875` under
`unresolved_ids`, with no errors or empty patches. Per-instance report confirms
patch application and completed test scoring (81 passed, 1 failed, 3 expected
failures). This meets the G1 criterion; it does not mean the model solved the
issue. Small report copy: `reports/g1-official-model.json`. Full report:
`runs/g1/Qwen3-4B-Instruct-2507.g1-model-recovery.json`. Per-instance evidence:
`runs/g1/logs/run_evaluation/g1-model-recovery/Qwen3-4B-Instruct-2507/sympy__sympy-15875/`.

Historical NOT PASS statuses above are superseded by this official result.
Decision 0006's context deviation remains: this is a 65,536-token L4 pilot,
not validation of the original 128K setting. Step 5 fixture and final task
bookkeeping remain pending. vLLM was left running; no new agent run was made.

### Step 5 trajectory fixture and final report (2026-11-05): complete

Created `tests/fixtures/openhands_traj.json` from the recovery `output.jsonl`:
parsed its single JSON row, copied `instance_id` and the complete `history`, and
added provenance (source path, SHA-256, SDK revision, and context limit). The
fixture preserves all 39 native history events in their original order. It is
not a copy of the surrounding benchmark instance or gold fields. Source SHA-256:
`4f5e5a0a31f9c4b39247e06b4a4cf98279430d1e0b6827e42b2bb11d39293876`.

Verification actually run with `python3 -B`: loaded the fixture and source,
asserted history equality, linked both file-view actions to successful
observations by `action_id`, checked the recovered AgentErrorEvent and finish
action were retained, and checked no ConversationErrorEvent existed. Result:
39 unchanged events, 2 successful file views, 259,725-byte fixture. The fixture
was created exclusively (`open('x')`) so existing files would not be overwritten.
No inference or evaluation was rerun for Step 5.

Command actually run:

```bash
.venv/bin/python -m pytest tests/test_g1.py tests/test_predictions.py -v
# 19 passed.
```

Rewrote `reports/g1.md` as the final current report: G1 PASS with decision 0006's
65,536-token deviation, durations, serving/evaluator configuration, official
unresolved result, artifact paths, fixture format, and validation limits.
The original OpenHands inference harness was retained; official SWE-bench 4.1.0
scored the patch. Mini-SWE-agent was not needed. Steps 1–5 are complete with the
context deviation. Commit/progress bookkeeping remains; pushing and closing #6
still require Byeolah's approval. Full-suite collection remains blocked by the
previously identified missing optional BM25 dependency.

### Step 6 final local validation (2026-11-05)

Commands actually run:

```bash
uv sync --frozen --group bm25 --dry-run
# Plain sync would remove 36 experimental packages, so it was not executed.
uv sync --frozen --group bm25 --inexact
# Installed only rank-bm25==0.2.2; preserved existing experimental packages.
uv run --frozen pytest
# 63 passed, 3 deselected, 5 xfailed in 1.18s.
git diff --check
# Passed.
```

The final full suite supersedes the historical missing-BM25 blocker above.
`pyproject.toml` and `uv.lock` are unchanged. No fallback was required: original
OpenHands inference and official SWE-bench evaluation achieved G1 PASS under
decision 0006. Local implementation and progress commits finish local
bookkeeping. No changes are merged to main; pushing and closing #6 await Byeolah's
approval under AGENTS.md. Raw runs remain ignored and available on this VM.

## T16 E1 4B tool-only Step 1 preflight (2026-11-05)

Byeolah confirmed: G1 only; current VM is L4; no A100 yet. **Batch NOT LAUNCHED.**
G2/G3 and A100 configuration are prerequisites under spec §4.8 and decision
0004. The G1 L4/64K exception (0006) is not extended to T16.

Preparation actually performed with `python3 -B`: parsed the committed
`data/subset50.jsonl`, asserted 50 unique `original_inst_id` values, checked
membership in `data/pool.jsonl`, and wrote the IDs in original subset order to
`runs/e1_4b/tool/instances.txt` using exclusive creation. Wrote configuration
status, source/selection hashes and repo counts to
`runs/e1_4b/tool/preflight.json`. See `reports/e1_4b_tool_preflight.md` for hashes
and prerequisites. No inference, scoring, or new experiment spending occurred.

Planned tool-only inference command — **NOT RUN**. Set `t16_cvc_root`,
`t16_fork_root`, `t16_llm_config`, and `t16_workers` to the actual A100 checkout,
fork, validated G2 model configuration and concurrency. Use a fresh output
path and capture serving configuration and billed VM times before launch.

```bash
cd "$t16_fork_root"
set -o pipefail
"$t16_fork_root/.venv/bin/swebench-infer" "$t16_llm_config" \
  --dataset princeton-nlp/SWE-bench_Verified --split test \
  --max-iterations 100 --workspace docker --num-workers "$t16_workers" \
  --max-attempts 1 --max-retries 0 --note e1_4b_tool \
  --select "$t16_cvc_root/runs/e1_4b/tool/instances.txt" \
  --output-dir "$t16_cvc_root/runs/e1_4b/tool/infer" \
  2>&1 | tee "$t16_cvc_root/runs/e1_4b/tool/infer.log"
```

No gold-location source or oracle prompt is supplied for `tool`. Both attempt
and crash-retry counts are bounded to avoid silently rerunning task/condition
pairs. Preserve failure outputs and their costs; do not drop them from the
50-task denominator. The default fork prompt is the same one used by G1.
The teammate's oracle-loc path must preserve that baseline except for its
explicit gold-location addition. Do not claim Step 1 complete until all 50
intended tasks have attempted runs with retained trajectories and failure logs.
