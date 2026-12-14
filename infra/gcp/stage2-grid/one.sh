#!/usr/bin/env bash
# One Stage 2 run on the GCP CPU VM: one task, one condition, one solver.
# Same steps as infra/STAGE2_RUNBOOK.md section 3 and the December 8 pilot. Additions: the solver
# argument; every attempt leaves its exit code behind for grid.sh; the scorer's run ID is unique
# per attempt (its container name contains it, so a leftover container cannot block a retry); and
# what the server says it is serving is saved next to the metrics.
#   CVC_ROOT=<checkout with src/, scripts/, data/ and runs/stage2/<condition>/> one.sh <4b|30b> <condition> <instance_id>
set -eu -o pipefail
root=${CVC_ROOT:?set to the project checkout on the VM}
fork="$HOME/codescout/benchmarks"          # OpenHands fork, pinned to 7cf83b8
export PATH="$fork/.venv/bin:$HOME/.local/bin:$PATH"
solver=$1
condition=$2
inst=$3
case "$solver" in
    4b) cfg=llm_4b_l40s.json ;;
    30b) cfg=llm_30b_fp8_l40s.json ;;
    *) echo "unknown solver $solver"; exit 2 ;;
esac
case "$condition" in tool|oracle-loc|semantic|codescout|oracle|bm25) ;; *) echo "unknown condition $condition"; exit 2 ;; esac
test "$(git -C "$fork" rev-parse --short=7 HEAD)" = 7cf83b8
d="$root/runs/stage2/$condition"
prompts="$d/$condition.prompts.jsonl"
test -s "$prompts"
test -s "$d/$cfg"
grep -Fxq -- "$inst" "$d/instances.txt"
attempt=$(mktemp -d "$d/$inst.$solver.XXXXXX")
echo "$attempt"
exec > "$attempt/run.log" 2>&1
trap 'rc=$?; date +%s > "$attempt/end.epoch"; echo "$rc" > "$attempt/exit-code"; exit "$rc"' EXIT
date +%s > "$attempt/start.epoch"
printf '%s\n' "$inst" > "$attempt/id"
base=http://172.17.0.1:8000
run_id="stage2-${attempt##*.}"
curl -fsS --max-time 10 "$base/v1/models" > "$attempt/served-models.json"
curl -fsS --max-time 10 "$base/version" > "$attempt/served-version.json"
curl -fsS --max-time 10 "$base/metrics" > "$attempt/before.prom"
date +%s > "$attempt/infer-start.epoch"
(cd "$fork" && swebench-infer "$d/$cfg" --dataset "$prompts" --split test --select "$attempt/id" \
    --num-workers 1 --max-attempts 1 --max-retries 0 --output-dir "$attempt/infer" \
    --max-iterations 100 --workspace docker)
date +%s > "$attempt/infer-end.epoch"
curl -fsS --max-time 10 "$base/metrics" > "$attempt/after.prom"
shopt -s globstar nullglob
outputs=("$attempt"/infer/**/output.jsonl)
test "${#outputs[@]}" -eq 1
out="${outputs[0]}"
cd "$root"
PYTHONPATH=src "$fork/.venv/bin/python" -m cvc.infra_check "$out" --instances "$attempt/id"
(cd "$fork" && swebench-eval "$out" --skip-evaluation --model-name "$solver" --output-file "$attempt/predictions.jsonl")
(cd "$attempt" && "$fork/.venv/bin/python" -m swebench.harness.run_evaluation \
    --dataset_name princeton-nlp/SWE-bench_Verified --instance_ids "$inst" \
    --predictions_path "$attempt/predictions.jsonl" --max_workers 1 --run_id "$run_id")
test -s "$attempt/$solver.$run_id.json"
wall=$(( $(cat "$attempt/infer-end.epoch") - $(cat "$attempt/infer-start.epoch") ))
setup=$(( $(date +%s) - $(cat "$attempt/start.epoch") - wall ))
bundle=()
case "$condition" in
    oracle|semantic|codescout|bm25) bundle=(--bundles "$root/runs/stage1/$condition.bundles.jsonl") ;;
esac
PYTHONPATH=src "$fork/.venv/bin/python" scripts/run_stage2.py record --output "$out" --solver "$solver" \
    --condition "$condition" --wall-s "$wall" --setup-s "$setup" --prompts "$prompts" \
    --metrics-before "$attempt/before.prom" --metrics-after "$attempt/after.prom" \
    --report "$attempt/$solver.$run_id.json" --subset data/subset50.jsonl "${bundle[@]}" \
    --out "$attempt/record.jsonl"
python3 - "$attempt/record.jsonl" "$solver" "$condition" "$inst" <<'PY'
import json
import sys
from pathlib import Path

record = json.loads(Path(sys.argv[1]).read_text())
if (record["solver"], record["condition"], record["instance_id"]) != tuple(sys.argv[2:]):
    raise ValueError("record solver, condition or ID differs from the scheduled run")
if record["status"] == "infra_error" or type(record["resolved"]) is not bool:
    raise ValueError("record needs a rerun")
if not 0 < record["gpu_s"] <= record["wall_s"] + 1:
    raise ValueError("invalid solver time for a serial run")
PY
