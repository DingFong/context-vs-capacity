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
- Next step: switch to mini-swe-agent per the Day 3 fallback plan.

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
   - Status: Cloned successfully on November 4, 2026. Build pending.

### Part B: needs a GPU

Status: NOT YET RUN

4. Serve the 4B (leave it running in its own terminal):
   ```bash
   vllm serve Qwen/Qwen3-4B-Instruct-2507 --max-model-len 131072 --seed 0
   ```
5. Point the fork at it. Create `.llm_config/qwen3-4b.json` inside the fork. The `openai/` prefix is how the fork's LiteLLM layer names an OpenAI-compatible server; verify it with `validate-cfg` and adjust if it complains:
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
