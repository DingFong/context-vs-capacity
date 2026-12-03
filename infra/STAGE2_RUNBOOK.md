# Stage 2 Runbook (Decision 0016: Insomnia L40S + GCP CPU VM)

Reproducible launch procedure for **Gate G3 (budget pilot)**, **H6 (tunnel-drop check)**, **Phases 4–5 (4B and 30B FP8 runs)**, and **W6/H7 (Stage 1 L40S re-timing)**.

- **Fixed GPU card:** Insomnia `burst` NVIDIA L40S 46 GB (`--gres=gpu:l40s:1`). Do not mix card types.
- **Agent VM:** GCP CPU-only VM `cvc-dev-cpu` (`n2-standard-8`, no GPU), running OpenHands from `~/benchmarks` and the official SWE-bench scorer.
- **Serving pin:** vLLM `0.10.2`, PyTorch `2.8.0+cu128`, `transformers<5` (`4.57.6`), `--max-model-len 65536 --max-num-seqs 1 --dtype bfloat16 --seed 0`, and OpenHands `max_output_tokens: 4096`.

---

## 1. Start Insomnia L40S server + reverse SSH tunnel

On an Insomnia login node:
```bash
# 4B BF16 (or add --export=ALL,SOLVER=30b for 30B FP8)
sbatch infra/insomnia/split-test/serve_l40s.sbatch
# Wait until "Application startup complete" in /insomnia001/depts/edu/users/$USER/split-test/vllm-<J>.out

# Open the reverse tunnel from the compute node (inside tmux):
tmux new -s tunnel
srun --jobid=<J> --overlap --pty ssh -i ~/.ssh/cvc_gcp -N -o ServerAliveInterval=30 \
  -R 127.0.0.1:8001:localhost:8000 cvctunnel@<GCP_VM_EXTERNAL_IP>
```

On the GCP VM (`cvc-dev-cpu`):
```bash
tmux new -d -s relay 'socat TCP-LISTEN:8000,bind=172.17.0.1,fork,reuseaddr TCP:127.0.0.1:8001'
curl -sS --max-time 10 http://172.17.0.1:8000/v1/models
```

---

## 2. Prepare prompts and LLM configs (`scripts/run_stage2.py prepare`)

On the GCP VM inside `context-vs-capacity`:
```bash
# Gate G3 (first 5 tasks of subset50.jsonl)
uv run python scripts/run_stage2.py prepare \
  --subset data/subset50.jsonl --condition tool --limit 5 --out-dir runs/g3/tool

# For bundle conditions (semantic, codescout, oracle, bm25), pass --bundles <*.bundles.jsonl>:
uv run python scripts/run_stage2.py prepare \
  --subset data/subset50.jsonl --condition oracle --bundles runs/stage1/oracle.bundles.jsonl \
  --limit 5 --out-dir runs/g3/oracle

# For E1 oracle-loc (Phase 4):
uv run python scripts/run_stage2.py prepare \
  --subset data/subset50.jsonl --condition oracle-loc --gold-locations runs/stage1/gt_locations.jsonl \
  --out-dir runs/stage2/oracle-loc
```
This writes `instances.txt`, `<condition>.prompts.jsonl`, `llm_4b_l40s.json`, and `llm_30b_fp8_l40s.json` (both with `max_output_tokens: 4096`).

---

## 3. Run one task with W1 `/metrics` capture + W4 infra check

Always run `swebench-infer` from `~/benchmarks` (submodule check requires it), scraping `/metrics` immediately before and after each task at concurrency 1:

```bash
curl -sS http://172.17.0.1:8000/metrics > "$CVC_REPO/runs/g3/tool/metrics_before_${INST}.prom"
T0=$(date +%s)
(cd ~/benchmarks && uv run swebench-infer "$CVC_REPO/runs/g3/tool/llm_4b_l40s.json" \
  --dataset princeton-nlp/SWE-bench_Verified --split test \
  --max-iterations 100 --workspace docker --select "$CVC_REPO/runs/g3/tool/one_instance.txt")
WALL_S=$(( $(date +%s) - T0 ))
curl -sS http://172.17.0.1:8000/metrics > "$CVC_REPO/runs/g3/tool/metrics_after_${INST}.prom"

# W4 infra check (exits non-zero if tunnel dropped, VM crashed, or output truncated):
PYTHONPATH=src uv run python -m cvc.infra_check "$OUT_JSONL" --instances "$CVC_REPO/runs/g3/tool/one_instance.txt"

# W1 RunRecord capture (feeds W7 budget projection and Decision 0012 tables):
uv run python scripts/run_stage2.py record \
  --output "$OUT_JSONL" --solver 4b --condition tool --wall-s "$WALL_S" --setup-s "$SETUP_S" \
  --metrics-before "$CVC_REPO/runs/g3/tool/metrics_before_${INST}.prom" \
  --metrics-after "$CVC_REPO/runs/g3/tool/metrics_after_${INST}.prom" \
  --report "$EVAL_REPORT_JSON" --subset data/subset50.jsonl \
  --out "$CVC_REPO/runs/g3/tool/record_${INST}.jsonl"
```

---

## 4. H6 tunnel-drop check & Gate G3 budget check (`scripts/estimate_budget.py`)

- **H6 check:** during one run, stop the SSH tunnel (`Ctrl-C` in `tmux`), then run `PYTHONPATH=src uv run python -m cvc.infra_check <output.jsonl> --instances <instances.txt>`. Pass means it exits `1` and labels the task `RERUN`.
- **Gate G3 check (after 10 pilot runs: 5 `tool` + 5 `oracle`):**
  ```bash
  cat runs/g3/tool/record_*.jsonl runs/g3/oracle/record_*.jsonl > runs/g3/pilot_records.jsonl
  uv run python scripts/estimate_budget.py \
    --records runs/g3/pilot_records.jsonl \
    --price-per-h 0.388 --credit-usd <REMAINING_CREDIT_USD> \
    --n-tasks 50 --conditions-4b 5 --conditions-30b 1
  ```
  Pass means exit code `0` (projected billed GCP VM USD ≤ 80% of remaining credit). Always stop `cvc-dev-cpu` and `scancel` Insomnia jobs when finished.
