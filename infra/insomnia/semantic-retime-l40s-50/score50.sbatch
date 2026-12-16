#!/bin/bash
#SBATCH --job-name=sem50-score
#SBATCH --account=edu
#SBATCH --partition=burst
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=/insomnia001/depts/edu/users/%u/semantic-rerun/score50-%j.out
# CPU only. Scores the L40S re-run and the Stage 1 (A6000) output for the SAME 50 tasks, same code, same budget.
set -uo pipefail
export CVC_SCRATCH="/insomnia001/depts/edu/users/$USER"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface" TOKENIZERS_PARALLELISM=false
D="$CVC_SCRATCH/semantic-rerun"; PROJ="$CVC_SCRATCH/context-vs-capacity-h2"
cd "$PROJ"; echo "job $SLURM_JOB_ID node $(hostname) start $(date "+%F %T") git $(git rev-parse --short HEAD)"
"$PROJ/.venv/bin/python" - <<PY
import json
ids={json.loads(l)["instance_id"] for l in open("$PROJ/data/subset50.jsonl")}
n=0
with open("$D/semantic50_a6000stage1.ranked.jsonl","x") as out:
    for l in open("$CVC_SCRATCH/context-vs-capacity/runs/stage1/semantic.ranked.FINAL.jsonl"):
        if json.loads(l)["instance_id"] in ids: out.write(l); n+=1
print("extracted Stage 1 rows:", n)
PY
R="$D/repos"; rm -rf "$R"/wt-*
"$PROJ/.venv/bin/python" scripts/pack_and_score.py \
  --ranked "$D/semantic50.l40s.ranked.jsonl" "$D/semantic50_a6000stage1.ranked.jsonl" \
  --repos-dir "$R" --out-dir "$D/scores" --summary "$D/summary_semantic50.csv"
echo "exit $? end $(date "+%F %T")"
