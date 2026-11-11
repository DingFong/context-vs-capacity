# Sourced by setup.sh and stage1.sbatch. Home has a 150k-file quota and no backups, so
# code, environments, caches and outputs all live in departmental scratch.
export CVC_SCRATCH="${CVC_SCRATCH:-/insomnia001/depts/edu/users/$USER}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$CVC_SCRATCH/.cache/uv}"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$CVC_SCRATCH/.local/python}"
export HF_HOME="${HF_HOME:-$CVC_SCRATCH/.cache/huggingface}"
export PATH="$CVC_SCRATCH/.local/bin:$PATH"
export REPOS_DIR="${REPOS_DIR:-runs/repos}"
