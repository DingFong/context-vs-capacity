#!/bin/bash
#SBATCH --job-name=cvc-stage1
#SBATCH --account=edu
#SBATCH --partition=burst
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=04:00:00
#SBATCH --output=runs/slurm/%x-%j.out
# Stage 1: run context methods on the pool, then pack and score every ranked file.
# Submit from the repo root after infra/insomnia/setup.sh:
#   sbatch --export=ALL,N_TASKS=5 infra/insomnia/stage1.sbatch   # 5-task check
#   sbatch infra/insomnia/stage1.sbatch                          # full pool
# Variables: METHODS (default "bm25 repomap"), N_TASKS (first N pool tasks), POOL_SRC,
# OUT, SUMMARY, CVC_BUCKET (sync runs/ to gs://$CVC_BUCKET/runs at the end).
# Every <name>.ranked.jsonl already in OUT is rescored, so methods may run as separate
# jobs into the same OUT, one after another (a concurrent job could score a half-written
# file), and the last job's summary covers all of them.
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$PWD}"
source infra/insomnia/env.sh
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1
if type module &>/dev/null; then module load cuda; fi

METHODS="${METHODS:-bm25 repomap}"
POOL_SRC="${POOL_SRC:-data/pool.jsonl}"
if [ -n "${N_TASKS:-}" ]; then
  OUT="${OUT:-runs/stage1/first$N_TASKS}"
  SUMMARY="${SUMMARY:-$OUT/stage1_summary.csv}"
else
  OUT="${OUT:-runs/stage1/full}"
  SUMMARY="${SUMMARY:-reports/stage1_summary.csv}"
fi
mkdir -p "$OUT"
POOL="$OUT/pool.jsonl"
if [ -n "${N_TASKS:-}" ]; then head -n "$N_TASKS" "$POOL_SRC" > "$POOL"; else cp "$POOL_SRC" "$POOL"; fi

echo "commit $(git rev-parse --short HEAD) host $(hostname) tasks $(wc -l < "$POOL") methods [$METHODS] out $OUT"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
# Decision 0017: record the node's CPU and the CPUs this job was given, for the re-timing runs.
echo "cpus-per-task ${SLURM_CPUS_PER_TASK:-unset}"
lscpu || true

for m in $METHODS; do
  args=(--pool "$POOL" --repos-dir "$REPOS_DIR" --out "$OUT/$m.ranked.jsonl")
  start=$SECONDS
  case "$m" in
    bm25) uv run --frozen --group bm25 python -m cvc.methods.bm25 "${args[@]}" ;;
    semantic) uv run --frozen --group semantic python -m cvc.methods.semantic "${args[@]}" ;;
    repomap) envs/repomap/bin/python -m cvc.methods.repomap "${args[@]}" ;;
    *) echo "method $m is not wired into this job" >&2; exit 2 ;;
  esac
  echo "$m: $((SECONDS - start))s"
done

uv run --frozen python scripts/pack_and_score.py --ranked "$OUT"/*.ranked.jsonl \
  --repos-dir "$REPOS_DIR" --out-dir "$OUT" --summary "$SUMMARY"

if [ -n "${CVC_BUCKET:-}" ]; then
  gsutil -m rsync -r runs "gs://$CVC_BUCKET/runs"
else
  echo "CVC_BUCKET unset: runs/ not synced to GCS; copy it off Insomnia (no backups)"
fi
