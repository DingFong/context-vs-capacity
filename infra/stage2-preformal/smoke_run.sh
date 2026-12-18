#!/bin/bash
set -euo pipefail
export PATH=$HOME/.local/bin:$PATH
cd ~/context-vs-capacity
CVC_REPO=$PWD; SOLVER=4b; CONDITION=semantic; INST=django__django-12419
RUN_DIR="$CVC_REPO/runs/smoke/$CONDITION"; PROMPTS="$RUN_DIR/$CONDITION.prompts.jsonl"; LLM_CFG="$RUN_DIR/llm_4b_l40s.json"
ATTEMPT=$(mktemp -d "$RUN_DIR/$INST.XXXXXX"); echo "ATTEMPT=$ATTEMPT"
printf '%s\n' "$INST" > "$ATTEMPT/one_instance.txt"
curl -fsS http://172.17.0.1:8000/metrics > "$ATTEMPT/before.prom"
T0=$(date +%s)
(cd ~/benchmarks && uv run swebench-infer "$LLM_CFG" --dataset "$PROMPTS" --split test --select "$ATTEMPT/one_instance.txt" \
  --num-workers 1 --max-attempts 1 --max-retries 0 --output-dir "$ATTEMPT/infer" --max-iterations 100 --workspace docker)
WALL_S=$(( $(date +%s) - T0 )); echo "WALL_S=$WALL_S"
curl -fsS http://172.17.0.1:8000/metrics > "$ATTEMPT/after.prom"
shopt -s globstar nullglob; outputs=("$ATTEMPT"/infer/**/output.jsonl); test "${#outputs[@]}" -eq 1; OUT_JSONL=${outputs[0]}
uv run python -m cvc.infra_check "$OUT_JSONL" --instances "$ATTEMPT/one_instance.txt" || echo "infra_check exit $?"
T1=$(date +%s)
(cd ~/benchmarks && uv run swebench-eval "$OUT_JSONL" --skip-evaluation --model-name "$SOLVER" --output-file "$ATTEMPT/predictions.jsonl")
(cd "$ATTEMPT" && "$HOME/benchmarks/.venv/bin/python" -m swebench.harness.run_evaluation --dataset_name princeton-nlp/SWE-bench_Verified \
  --instance_ids "$INST" --predictions_path predictions.jsonl --max_workers 1 --run_id stage2)
SETUP_S=$(( $(date +%s) - T1 )); echo "SETUP_S=$SETUP_S"
uv run python scripts/run_stage2.py record --output "$OUT_JSONL" --solver "$SOLVER" --condition "$CONDITION" --wall-s "$WALL_S" --setup-s "$SETUP_S" \
  --prompts "$PROMPTS" --metrics-before "$ATTEMPT/before.prom" --metrics-after "$ATTEMPT/after.prom" --report "$ATTEMPT/${SOLVER}.stage2.json" \
  --subset data/subset50.jsonl --bundles "$CVC_REPO/runs/stage1/semantic.bundles.jsonl" --out "$ATTEMPT/record.jsonl"
echo SMOKE_DONE
