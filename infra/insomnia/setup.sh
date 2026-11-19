#!/usr/bin/env bash
# One-time setup, run from the repo root on an Insomnia login node:
#   bash infra/insomnia/setup.sh
# Compute nodes may have no internet, so this installs uv and both environments and
# caches the pool, the solver tokenizer and every pool repository for stage1.sbatch.
set -euo pipefail
source infra/insomnia/env.sh

if ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh \
    | env UV_INSTALL_DIR="$CVC_SCRATCH/.local/bin" INSTALLER_NO_MODIFY_PATH=1 sh
fi

uv sync --frozen --group bm25
if [ ! -x envs/repomap/bin/python ]; then
  uv venv envs/repomap --python 3.12 --managed-python
  uv pip install --python envs/repomap/bin/python "aider-chat==0.86.2" pytest
  uv pip install --python envs/repomap/bin/python --no-deps -e .
fi

uv run --frozen python - <<'EOF'
import os
from pathlib import Path

from transformers import AutoTokenizer

from cvc.tasks import load_pool, repo_at

AutoTokenizer.from_pretrained("Qwen/Qwen3-4B-Instruct-2507")
pool = load_pool()
first_commit = {}
for t in pool:
    first_commit.setdefault(t.issue.repo_url, t.issue.base_commit)
for url, commit in sorted(first_commit.items()):
    with repo_at(url, commit, Path(os.environ["REPOS_DIR"])):
        print("cached", url, flush=True)
print(f"pool: {len(pool)} tasks in {len(first_commit)} repositories")
EOF

mkdir -p runs/slurm
uv run --frozen pytest -q
envs/repomap/bin/python -m pytest -q -p no:cacheprovider tests/methods/test_repomap.py
echo "setup done; submit with: sbatch infra/insomnia/stage1.sbatch"
