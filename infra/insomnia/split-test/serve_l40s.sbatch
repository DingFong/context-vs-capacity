#!/bin/bash
#SBATCH --job-name=cvc-stage2-l40s
#SBATCH --account=edu
#SBATCH --partition=burst
#SBATCH --gres=gpu:l40s:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --time=03:00:00
#SBATCH --output=/insomnia001/depts/edu/users/%u/split-test/vllm-%j.out
# Production Stage 2 serving script pinned to Insomnia L40S 46 GB (Decision 0016).
# Usage:
#   sbatch infra/insomnia/split-test/serve_l40s.sbatch                           # 4B BF16
#   sbatch --export=ALL,SOLVER=30b infra/insomnia/split-test/serve_l40s.sbatch   # 30B FP8
set -euo pipefail

export CVC_SCRATCH="/insomnia001/depts/edu/users/$USER"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface" HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
VLLM_ENV="${VLLM_ENV:-/insomnia001/depts/edu/users/xd2179/envs/vllm}"
if [ ! -x "$VLLM_ENV/bin/vllm" ]; then
  VLLM_ENV="$CVC_SCRATCH/envs/vllm"
fi

SOLVER="${SOLVER:-4b}"
PORT="${PORT:-8000}"
case "$SOLVER" in
  4b)
    SERVED_NAME="Qwen/Qwen3-4B-Instruct-2507"
    TOOL_PARSER="hermes"
    DEFAULT_SNAP="/insomnia001/depts/edu/users/xd2179/.cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots/cdbee75f17c01a7cc42f958dc650907174af0554"
    ;;
  30b)
    SERVED_NAME="Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8"
    TOOL_PARSER="qwen3_coder"
    DEFAULT_SNAP="/insomnia001/depts/edu/users/th3192/.cache/huggingface/hub/models--Qwen--Qwen3-Coder-30B-A3B-Instruct-FP8/snapshots/dcaee4d4dfc5ee71ad501f01f530e5652438fde0"
    ;;
  *)
    echo "Unknown SOLVER=$SOLVER (expected 4b or 30b)" >&2
    exit 1
    ;;
esac

MODEL_PATH="${MODEL_PATH:-$DEFAULT_SNAP}"
if [ ! -d "$MODEL_PATH" ]; then
  MODEL_PATH="$SERVED_NAME"
fi

mkdir -p "$CVC_SCRATCH/split-test"
if type module &>/dev/null; then module load cuda 2>/dev/null || true; fi
hostname > "$CVC_SCRATCH/split-test/node-${SLURM_JOB_ID:-manual}.txt"
echo "job ${SLURM_JOB_ID:-manual} solver $SOLVER model $SERVED_NAME parser $TOOL_PARSER node $(hostname) port $PORT start $(date '+%F %T')"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader

HOST="${HOST:-127.0.0.1}"
exec "$VLLM_ENV/bin/vllm" serve "$MODEL_PATH" --served-model-name "$SERVED_NAME" \
  --host "$HOST" --port "$PORT" --dtype bfloat16 \
  --max-model-len 65536 --max-num-seqs 1 --seed 0 \
  --enable-auto-tool-choice --tool-call-parser "$TOOL_PARSER" ${EXTRA_ARGS:-}
