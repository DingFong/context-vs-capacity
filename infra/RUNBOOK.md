# Runbook

Exact commands **as they were actually run**, with dates and results. Planned commands
below come from the midpoint plan and are marked NOT YET RUN until someone runs them.

## G1 — harness spike (plan Task 5, timebox 3 working days from GPU availability)

Status: NOT YET RUN

1. Fork checkout (record the SHA here: `<sha>`)
   ```bash
   git clone -b agentic_code_search https://github.com/adityasoni9998/benchmarks.git
   cd benchmarks && git rev-parse HEAD
   git submodule update --init --recursive && make build && source .venv/bin/activate
   ```
2. Serve the 4B and validate the LLM config
   ```bash
   vllm serve Qwen/Qwen3-4B-Instruct-2507 --max-model-len 131072 --seed 0
   # .llm_config/qwen3-4b.json: {"model": ..., "base_url": "http://localhost:8000/v1", "api_key": ...}
   uv run validate-cfg .llm_config/qwen3-4b.json
   ```
3. One instance (first `original_inst_id` in `data/subset50.jsonl`)
   ```bash
   head -1 data/subset50.jsonl | python -c "import json,sys; print(json.load(sys.stdin)['original_inst_id'])" > runs/g1/instances.txt
   uv run swebench-infer .llm_config/qwen3-4b.json --dataset princeton-nlp/SWE-bench_Verified \
       --split test --max-iterations 100 --workspace docker --select runs/g1/instances.txt
   ```
4. Convert + official scoring, then check the predictions
   ```bash
   uv run swebench-eval <infer output.jsonl> --output-file runs/g1/results.swebench.jsonl
   # in this repo: validate_predictions(<converted preds>, {<that original_inst_id>})
   ```
5. Copy one trajectory to `tests/fixtures/openhands_traj.json`; write `reports/g1.md`.
