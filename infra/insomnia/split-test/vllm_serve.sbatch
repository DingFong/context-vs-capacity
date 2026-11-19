#!/bin/bash
#SBATCH --job-name=cvc-vllm-split
#SBATCH --account=edu
#SBATCH --partition=burst
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --time=03:00:00
#SBATCH --output=/insomnia001/depts/edu/users/%u/split-test/vllm-%j.out
# Serve one solver on this node with G1's settings (decision 0006: 65,536 tokens,
# one sequence, seed 0), offline from the scratch cache. Run vllm_setup.sh first.
#   sbatch vllm_serve.sbatch                                  # 4B, any burst GPU
#   sbatch --gres=gpu:l40s:1 vllm_serve.sbatch                # pick a card type
#   sbatch --export=ALL,MODEL=Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8,TOOL_PARSER=qwen3_coder vllm_serve.sbatch
#   (30B in BF16: add --mem=96G)
# The server is up when the log shows "Application startup complete".
# Writes the node name to split-test/node-<job id>.txt; PORT defaults to 8000.
set -euo pipefail
export CVC_SCRATCH="/insomnia001/depts/edu/users/$USER"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface" HF_HUB_OFFLINE=1
MODEL="${MODEL:-Qwen/Qwen3-4B-Instruct-2507}"
TOOL_PARSER="${TOOL_PARSER:-hermes}"
PORT="${PORT:-8000}"
if type module &>/dev/null; then module load cuda 2>/dev/null || true; fi
hostname > "$CVC_SCRATCH/split-test/node-${SLURM_JOB_ID:-manual}.txt"
echo "job ${SLURM_JOB_ID:-manual} model $MODEL parser $TOOL_PARSER node $(hostname) port $PORT start $(date '+%F %T')"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
exec "$CVC_SCRATCH/envs/vllm/bin/vllm" serve "$MODEL" \
  --host 0.0.0.0 --port "$PORT" --dtype bfloat16 \
  --max-model-len 65536 --max-num-seqs 1 --seed 0 \
  --enable-auto-tool-choice --tool-call-parser "$TOOL_PARSER" ${EXTRA_ARGS:-}
