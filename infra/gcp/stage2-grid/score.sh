#!/usr/bin/env bash
# The untimed half of one Stage 2 run: official scoring and the record, for an attempt that
# one.sh left with a file `scoring`. Needs no GPU. grid.sh starts it in the background.
#   CVC_ROOT=<checkout> score.sh <4b|30b> <condition> <attempt folder>
# At most SCORERS (default 4) of these work at the same time. Scorers of the same task share its
# test image (about 3 GB, downloaded from Docker Hub): the scorer is told to keep images
# (`--cache_level instance`), and the image is removed here once no other scorer uses it and no
# stream is running the same task. Left to itself, the scorer's clean-up deletes every test image
# that appeared since it started, including one that another scorer has just downloaded.
# Docker Hub allows this VM 100 downloads an hour, so the download happens here and is tried
# again every five minutes, for about an hour, before the attempt counts as failed.
# Ends by writing `exit-code`; 0 means the record passed the checks at the end of this file.
set -eu -o pipefail
root=${CVC_ROOT:?set to the project checkout on the VM}
fork="$HOME/codescout/benchmarks"
export PATH="$fork/.venv/bin:$HOME/.local/bin:$PATH"
solver=$1
condition=$2
attempt=$(readlink -f "$3")
exec >> "$attempt/run.log" 2>&1
exec 8> "$attempt/score.lock"
flock -n 8 || { echo "another scorer has this attempt"; exit 0; }
if [ -e "$attempt/exit-code" ]; then exit 0; fi
trap 'rc=$?; date +%s > "$attempt/end.epoch"; echo "$rc" > "$attempt/exit-code"
      echo "$(date -u +%FT%TZ) scored rc=$rc $attempt" >> "$root/scorer.log"; exit "$rc"' EXIT
inst=$(cat "$attempt/id")
d="$root/runs/stage2/$condition"
prompts="$d/$condition.prompts.jsonl"
run_id="stage2-${attempt##*.}"
mkdir -p "$root/locks"
while :; do
    for slot in $(seq "${SCORERS:-4}"); do
        exec 7> "$root/locks/score-slot.$slot"
        flock -n 7 && break 2
    done
    sleep 5
done
image="swebench/sweb.eval.x86_64.$(printf '%s' "$inst" | sed 's/__/_1776_/g' | tr '[:upper:]' '[:lower:]'):latest"
exec 6> "$root/locks/image.$inst"
flock -s 6
date +%s > "$attempt/score-start.epoch"
tries=0
until docker image inspect "$image" > /dev/null 2>&1 || docker pull -q "$image"; do
    tries=$((tries + 1))
    if (( tries >= 13 )); then echo "could not download $image"; exit 1; fi
    sleep 300
done
rc=0
(cd "$attempt" && "$fork/.venv/bin/python" -m swebench.harness.run_evaluation \
    --dataset_name princeton-nlp/SWE-bench_Verified --instance_ids "$inst" \
    --predictions_path "$attempt/predictions.jsonl" --max_workers 1 --run_id "$run_id" \
    --cache_level instance) || rc=$?
date +%s > "$attempt/score-end.epoch"
if flock -n -x 6; then                      # nobody else is scoring this task right now
    soon=false                              # a stream is running this task: its scorer comes next
    for claim in "$root"/locks/run.*."$inst"; do
        flock -n "$claim" true || soon=true
    done
    "$soon" || docker rmi "$image" > /dev/null 2>&1 || echo "note: $image was not removed"
fi
exec 6>&-
[ "$rc" = 0 ] || exit "$rc"
test -s "$attempt/$solver.$run_id.json"
shopt -s globstar nullglob
outputs=("$attempt"/infer/**/output.jsonl)
test "${#outputs[@]}" -eq 1
out="${outputs[0]}"
cd "$root"
wall=$(( $(cat "$attempt/infer-end.epoch") - $(cat "$attempt/infer-start.epoch") ))
# Time on the VM outside inference: before and after it in one.sh, plus the scoring itself
# (not the wait for a free scorer).
setup=$(( $(cat "$attempt/infer-phase-end.epoch") - $(cat "$attempt/start.epoch") - wall
          + $(cat "$attempt/score-end.epoch") - $(cat "$attempt/score-start.epoch") ))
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
