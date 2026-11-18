#!/bin/bash
#SBATCH --job-name=cvc-vllm-split
#SBATCH --account=edu
#SBATCH --partition=burst
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=03:00:00
#SBATCH --output=/insomnia001/depts/edu/users/%u/split-test/vllm-%j.out
# Step 2b: serve the 4B exactly as in G1 (BF16, 65,536 tokens, one sequence, seed 0,
# hermes tool calls) on this node's port 8000, offline from the scratch cache.
# Writes the node name to split-test/node.txt so a tunnel can reach it.
set -euo pipefail
export CVC_SCRATCH="/insomnia001/depts/edu/users/$USER"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface" HF_HUB_OFFLINE=1
if type module &>/dev/null; then module load cuda 2>/dev/null || true; fi
hostname > "$CVC_SCRATCH/split-test/node.txt"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
exec "$CVC_SCRATCH/envs/vllm/bin/vllm" serve Qwen/Qwen3-4B-Instruct-2507 \
  --host 0.0.0.0 --port 8000 --dtype bfloat16 \
  --max-model-len 65536 --max-num-seqs 1 --seed 0 \
  --enable-auto-tool-choice --tool-call-parser hermes
