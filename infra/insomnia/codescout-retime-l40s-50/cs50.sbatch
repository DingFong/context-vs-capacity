#!/bin/bash
#SBATCH --job-name=cs50-l40s
#SBATCH --account=edu
#SBATCH --partition=burst
#SBATCH --gres=gpu:l40s:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=04:00:00
#SBATCH --output=/insomnia001/depts/edu/users/%u/codescout-rerun/cs50-%j.out
# Stage 1 CodeScout re-timing on the 50 Stage 2 tasks (decision 0017, H7): one L40S, 4 CPUs,
# CodeScout-4B served by vLLM on the same node, one task at a time. After setup.sh, from the repo root:
#   sbatch --export=ALL,N_TASKS=3,RUN=smoke infra/insomnia/codescout-retime-l40s-50/cs50.sbatch   # check
#   sbatch infra/insomnia/codescout-retime-l40s-50/cs50.sbatch                                     # 50 tasks
# Resubmitting with the same RUN continues after the tasks already timed.
# All 313 tasks (decision 0017), continuing from the 50 already timed: copy output.jsonl and timing.jsonl of the
# 50-task run into a new folder codescout-rerun/l40s313, then
#   sbatch --time=16:00:00 --job-name=cs313-l40s --export=ALL,RUN=l40s313,POOL=data/pool.jsonl infra/insomnia/codescout-retime-l40s-50/cs50.sbatch
# The model's shell commands run on this node as the submitting user (the fork's --runtime local).
set -uo pipefail
export CVC_SCRATCH="/insomnia001/depts/edu/users/$USER"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface" HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1
export LITELLM_LOCAL_MODEL_COST_MAP=True TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1
export PATH="$CVC_SCRATCH/.local/bin:$PATH"
PROJ="${PROJ:-${SLURM_SUBMIT_DIR:-$PWD}}"
D="$CVC_SCRATCH/codescout-rerun"; FORK="$D/benchmarks"; OUT="$D/${RUN:-l40s50}"
POOL="$PROJ/${POOL:-data/subset50.jsonl}"   # task list, relative to the repo root
[ -s "$POOL" ] || { echo "task list not found: $POOL"; exit 2; }
VLLM_ENV="${VLLM_ENV:-/insomnia001/depts/edu/users/xd2179/envs/vllm}"
[ -x "$VLLM_ENV/bin/vllm" ] || VLLM_ENV="$CVC_SCRATCH/envs/vllm"
MODEL=OpenHands/CodeScout-4B
PORT=$((20000 + SLURM_JOB_ID % 10000))
WORK="/tmp/cs_testbed_$SLURM_JOB_ID"
VLOG="$D/vllm-$SLURM_JOB_ID.log"
mkdir -p "$OUT" "$WORK"

echo "job $SLURM_JOB_ID node $(hostname) start $(date '+%F %T') repo $(git -C "$PROJ" rev-parse --short HEAD) dirty $(git -C "$PROJ" status --porcelain | wc -l) fork $(git -C "$FORK" rev-parse --short HEAD)"
echo "cpus-per-task ${SLURM_CPUS_PER_TASK:-unset} nproc $(nproc) out $OUT pool $POOL ($(wc -l < "$POOL") tasks) limit ${N_TASKS:-none}"
# Decision 0017 fixes 4 CPUs. Slurm on `burst` raises the CPU count when --mem exceeds 6400 MB per CPU
# (job 14392441 asked for 32G and got 6 CPUs), so check what the job really has.
[ "$(nproc)" = 4 ] || { echo "this job has $(nproc) CPUs, not 4"; exit 2; }
nvidia-smi
lscpu | grep -E "Model name|^CPU\(s\)|Thread|Socket"
"$VLLM_ENV/bin/python" -c "import vllm,torch,transformers;print('vllm',vllm.__version__,'torch',torch.__version__,'transformers',transformers.__version__)"
command -v rg >/dev/null || { echo "ripgrep missing: run setup.sh"; exit 2; }
echo "$(rg --version | head -1); tmux: $(tmux -V 2>/dev/null || echo none)"

# Same serving flags as the Stage 1 run (infra/codescout.md), bound to loopback.
t0=$(date +%s.%N)
"$VLLM_ENV/bin/vllm" serve "$MODEL" --host 127.0.0.1 --port "$PORT" --max-model-len 40960 --seed 0 \
  --enable-auto-tool-choice --tool-call-parser hermes --gpu-memory-utilization 0.9 > "$VLOG" 2>&1 &
VPID=$!
trap 'kill $VPID 2>/dev/null; rm -rf "$WORK"' EXIT
until curl -sf "http://127.0.0.1:$PORT/health" >/dev/null; do
  kill -0 $VPID 2>/dev/null || { echo "vLLM exited:"; tail -30 "$VLOG"; exit 3; }
  sleep 2
done
READY_S=$("$FORK/.venv/bin/python" -c "import sys; print(round(float(sys.argv[2]) - float(sys.argv[1]), 2))" "$t0" "$(date +%s.%N)") \
  || { echo "could not compute the server start-up time"; exit 3; }   # compute nodes have no bc
grep -E "Model loading took|KV cache|Maximum concurrency" "$VLOG"
echo "server ready after ${READY_S}s (start-up and model loading; not part of any task)"

# Two warm-up requests, not part of any task: each task's GPU-seconds is a /metrics difference.
for _ in 1 2; do
  curl -sf "http://127.0.0.1:$PORT/v1/chat/completions" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Say OK.\"}],\"max_tokens\":16}" >/dev/null \
    || { echo "warm-up request failed"; exit 3; }
done

CFG="$OUT/codescout-4b.$SLURM_JOB_ID.json"   # the paper's non-thinking decoding (infra/codescout.md)
echo "{\"model\": \"openai/$MODEL\", \"base_url\": \"http://127.0.0.1:$PORT/v1\", \"api_key\": \"EMPTY\", \"temperature\": 0.7, \"top_p\": 0.8, \"top_k\": 20}" > "$CFG"
"$FORK/.venv/bin/python" - > "$OUT/meta.$SLURM_JOB_ID.json" <<PY
import json, subprocess
gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
                     capture_output=True, text=True).stdout.strip()
print(json.dumps({"model": "$MODEL", "max_model_len": 40960, "seed": 0, "tool_call_parser": "hermes",
                  "decoding": json.load(open("$CFG")), "workers": 1, "gpu": gpu, "node": "$(hostname)",
                  "job": "$SLURM_JOB_ID", "cpus_per_task": "${SLURM_CPUS_PER_TASK:-}", "server_ready_s": float("$READY_S"),
                  "fork_commit": "$(git -C "$FORK" rev-parse HEAD)", "repo_commit": "$(git -C "$PROJ" rev-parse HEAD)"}, indent=1))
PY
[ -s "$OUT/meta.$SLURM_JOB_ID.json" ] || { echo "meta file was not written"; exit 3; }

PYTHONPATH="$PROJ/src" "$FORK/.venv/bin/python" "$PROJ/infra/insomnia/codescout-retime-l40s-50/run_codescout_timed.py" \
  --pool "$POOL" --fork-dir "$FORK" --llm-config "$CFG" --base-url "http://127.0.0.1:$PORT" \
  --workspace-base-dir "$WORK" --out-dir "$OUT" ${N_TASKS:+--limit "$N_TASKS"}
rc=$?
echo "exit $rc end $(date '+%F %T') timed=$(wc -l < "$OUT/timing.jsonl" 2>/dev/null) failed=$(cat "$OUT/failures.jsonl" 2>/dev/null | wc -l)"
exit $rc
