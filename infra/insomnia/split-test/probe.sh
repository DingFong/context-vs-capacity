#!/bin/bash
# Step 1 of the Insomnia split test: which GPUs burst has, how long the queue is,
# and whether a compute node can reach the internet (HTTPS and outbound SSH).
# Run on an Insomnia login node: bash probe.sh
set -u
LOGIN=$(hostname)
echo "login node: $LOGIN  $(date '+%F %T')"
echo "== burst GPU nodes (name gres state features)"
sinfo -h -p burst -N -o "%N %G %t %f" | grep -i gpu | sort -u
echo "== login node: HTTPS to huggingface.co"
curl -sS -m 8 -o /dev/null -w "%{http_code}\n" https://huggingface.co || echo FAIL
T0=$(date +%s)
srun --partition=burst --account=edu --gres=gpu:1 --time=00:10:00 --cpus-per-task=2 --mem=4G \
  bash -c '
  echo "queue wait: $(( $(date +%s) - '"$T0"' ))s"
  echo "compute node: $(hostname)"
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
  echo -n "HTTPS huggingface.co: "; curl -sS -m 8 -o /dev/null -w "%{http_code}\n" https://huggingface.co 2>&1 || echo FAIL
  echo -n "outbound SSH (github.com:22): "
  timeout 12 ssh -T -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -o ConnectTimeout=8 git@github.com 2>&1 | grep -vi warning | head -1
  echo -n "compute -> login node '"$LOGIN"':22: "
  timeout 5 bash -c "</dev/tcp/'"$LOGIN"'/22" 2>/dev/null && echo open || echo closed
  '
echo "probe done $(date '+%F %T')"
