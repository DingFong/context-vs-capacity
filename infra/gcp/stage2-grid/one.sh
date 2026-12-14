#!/usr/bin/env bash
# The timed half of one Stage 2 run on the GCP CPU VM: one task, one condition, one solver.
# Same steps as infra/STAGE2_RUNBOOK.md section 3 up to the predictions file; score.sh does the
# rest (official scoring and the record), so the GPU can start the next run meanwhile.
# Additions to the December 8 pilot's script: the solver argument; the solver's port comes from
# SOLVER_PORT, so several streams can each use their own server; and what the server says it is
# serving is saved next to the metrics.
# Leaves behind either a file `scoring` (inference finished, score.sh takes over) or `exit-code`
# (it failed).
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
trap 'rc=$?; date +%s > "$attempt/infer-phase-end.epoch"
      if [ "$rc" = 0 ]; then : > "$attempt/scoring"; else echo "$rc" > "$attempt/exit-code"; fi
      exit "$rc"' EXIT
date +%s > "$attempt/start.epoch"
printf '%s\n' "$inst" > "$attempt/id"
printf '%s\n' "${STREAM:-main}" > "$attempt/stream"
base=http://${SOLVER_HOST:-172.17.0.1}:${SOLVER_PORT:-8000}
# The prepared settings with this stream's server address; everything else is unchanged.
python3 - "$d/$cfg" "$base/v1" > "$attempt/llm.json" <<'PY'
import json
import sys

cfg = json.load(open(sys.argv[1]))
cfg["base_url"] = sys.argv[2]
json.dump(cfg, sys.stdout, indent=2)
PY
curl -fsS --max-time 10 "$base/v1/models" > "$attempt/served-models.json"
curl -fsS --max-time 10 "$base/version" > "$attempt/served-version.json"
curl -fsS --max-time 10 "$base/metrics" > "$attempt/before.prom"
cat /proc/loadavg > "$attempt/loadavg-before"   # how busy the VM was (other streams and scorers)
date +%s > "$attempt/infer-start.epoch"
(cd "$fork" && swebench-infer "$attempt/llm.json" --dataset "$prompts" --split test --select "$attempt/id" \
    --num-workers 1 --max-attempts 1 --max-retries 0 --output-dir "$attempt/infer" \
    --max-iterations 100 --workspace docker)
date +%s > "$attempt/infer-end.epoch"
cat /proc/loadavg > "$attempt/loadavg-after"
curl -fsS --max-time 10 "$base/metrics" > "$attempt/after.prom"
shopt -s globstar nullglob
outputs=("$attempt"/infer/**/output.jsonl)
test "${#outputs[@]}" -eq 1
out="${outputs[0]}"
cd "$root"
PYTHONPATH=src "$fork/.venv/bin/python" -m cvc.infra_check "$out" --instances "$attempt/id"
(cd "$fork" && swebench-eval "$out" --skip-evaluation --model-name "$solver" --output-file "$attempt/predictions.jsonl")
test -s "$attempt/predictions.jsonl"
