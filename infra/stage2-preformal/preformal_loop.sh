#!/bin/bash
# Pre-formal semantic run (NOT confirmed by Ting-Feng). One task at a time; stops on dead model, 22:35 UTC cutoff, or end of list; then removes temp tunnel key and powers off.
export PATH=$HOME/.local/bin:$PATH
cd ~/context-vs-capacity
CVC_REPO=$PWD; SOLVER=4b; CONDITION=semantic
RUN_DIR="$CVC_REPO/runs/smoke/$CONDITION"; PROMPTS="$RUN_DIR/$CONDITION.prompts.jsonl"; LLM_CFG="$RUN_DIR/llm_4b_l40s.json"
LOG=~/preformal.log; : > "$LOG"
say(){ echo "$(date -u +%T) $*" | tee -a "$LOG"; }
healthy(){ curl -fsS --max-time 8 http://172.17.0.1:8000/health >/dev/null 2>&1; }
run_one(){
  set -euo pipefail
  INST=$1
  ATTEMPT=$(mktemp -d "$RUN_DIR/$INST.XXXXXX"); printf '%s\n' "$INST" > "$ATTEMPT/one_instance.txt"
  curl -fsS http://172.17.0.1:8000/metrics > "$ATTEMPT/before.prom"
  T0=$(date +%s)
  (cd ~/benchmarks && uv run swebench-infer "$LLM_CFG" --dataset "$PROMPTS" --split test --select "$ATTEMPT/one_instance.txt" \
    --num-workers 1 --max-attempts 1 --max-retries 0 --output-dir "$ATTEMPT/infer" --max-iterations 100 --workspace docker) > "$ATTEMPT/infer.log" 2>&1
  WALL_S=$(( $(date +%s) - T0 ))
  curl -fsS http://172.17.0.1:8000/metrics > "$ATTEMPT/after.prom"
  shopt -s globstar nullglob; outputs=("$ATTEMPT"/infer/**/output.jsonl); test "${#outputs[@]}" -eq 1; OUT_JSONL=${outputs[0]}
  uv run python -m cvc.infra_check "$OUT_JSONL" --instances "$ATTEMPT/one_instance.txt" > "$ATTEMPT/infra.log" 2>&1
  T1=$(date +%s)
  (cd ~/benchmarks && uv run swebench-eval "$OUT_JSONL" --skip-evaluation --model-name "$SOLVER" --output-file "$ATTEMPT/predictions.jsonl") > "$ATTEMPT/eval1.log" 2>&1
  (cd "$ATTEMPT" && "$HOME/benchmarks/.venv/bin/python" -m swebench.harness.run_evaluation --dataset_name princeton-nlp/SWE-bench_Verified \
    --instance_ids "$INST" --predictions_path predictions.jsonl --max_workers 1 --run_id stage2) > "$ATTEMPT/eval2.log" 2>&1
  SETUP_S=$(( $(date +%s) - T1 ))
  uv run python scripts/run_stage2.py record --output "$OUT_JSONL" --solver "$SOLVER" --condition "$CONDITION" --wall-s "$WALL_S" --setup-s "$SETUP_S" \
    --prompts "$PROMPTS" --metrics-before "$ATTEMPT/before.prom" --metrics-after "$ATTEMPT/after.prom" --report "$ATTEMPT/${SOLVER}.stage2.json" \
    --subset data/subset50.jsonl --bundles "$CVC_REPO/runs/stage1/semantic.bundles.jsonl" --out "$ATTEMPT/record.jsonl" > "$ATTEMPT/record.log" 2>&1
}
STOP=none
while read -r INST; do
  if ls "$RUN_DIR/$INST".*/record.jsonl >/dev/null 2>&1; then say "skip $INST (record exists)"; continue; fi
  if [ "$(date -u +%H%M)" -ge 2235 ] && [ "$(date -u +%H%M)" -lt 2359 ]; then STOP=time_cutoff; break; fi
  if ! healthy; then STOP=model_unreachable; break; fi
  say "start $INST"
  if ( run_one "$INST" ); then say "done  $INST"; else say "FAILED $INST"; fi
done < "$RUN_DIR/instances.txt"
[ "$STOP" = none ] && STOP=end_of_list
say "STOP reason: $STOP"
cat "$RUN_DIR"/*/record.jsonl > "$RUN_DIR/all_records.jsonl" 2>/dev/null || true
say "records: $(wc -l < "$RUN_DIR/all_records.jsonl")"
sudo sed -i '/cvc-smoke-temp/d' /home/cvctunnel/.ssh/authorized_keys; say "temp key removed from VM"
touch ~/PREFORMAL_FINISHED
sleep 5; sudo poweroff
