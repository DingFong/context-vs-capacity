#!/bin/bash
#SBATCH --job-name=sem50-l40s
#SBATCH --account=edu
#SBATCH --partition=burst
#SBATCH --gres=gpu:l40s:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=/insomnia001/depts/edu/users/%u/semantic-rerun/sem50-%j.out
# Stage 1 semantic re-timing on the 50 Stage 2 tasks: L40S, 4 CPUs, Qwen3-Embedding-0.6B (max_seq_length 512).
set -uo pipefail
export CVC_SCRATCH="/insomnia001/depts/edu/users/$USER"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface" HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
D="$CVC_SCRATCH/semantic-rerun"; PROJ="$CVC_SCRATCH/context-vs-capacity-h2"
OUT="$D/semantic50.l40s.ranked.jsonl"
[ -e "$OUT" ] && { echo "REFUSING to overwrite $OUT"; exit 2; }
cd "$PROJ"
echo "job $SLURM_JOB_ID node $(hostname) start $(date "+%F %T") git $(git rev-parse --short HEAD)"
nvidia-smi
lscpu | grep -E "Model name|^CPU\(s\)|Thread|Socket"
"$PROJ/.venv/bin/python" -c "import torch,sentence_transformers,transformers;print(\"torch\",torch.__version__,\"st\",sentence_transformers.__version__,\"transformers\",transformers.__version__)"
# own repo dir with symlinks to the shared bare clones, so worktrees are created under semantic-rerun/
R="$D/repos"; mkdir -p "$R"
for bare in "$CVC_SCRATCH"/context-vs-capacity/runs/repo-cache/*.git; do ln -sfn "$bare" "$R/$(basename "$bare")"; git -C "$bare" worktree prune; done
rm -rf "$R"/wt-*
"$PROJ/.venv/bin/python" "$D/run_semantic_timed.py" --pool "$PROJ/data/subset50.jsonl" --repos-dir "$R" --out "$OUT"
rc=$?
echo "exit $rc end $(date "+%F %T") lines=$(wc -l < "$OUT" 2>/dev/null)"
exit $rc
