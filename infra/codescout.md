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
- Full pool (313 tasks, 4 workers): started 10:05:29Z.

## Convert (on a laptop)
```bash
uv run python -m cvc.methods.codescout --locations <out>/.../output.jsonl \
  --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/codescout.ranked.jsonl
# add --strict-names for the sensitivity check (decision 0009)
```
