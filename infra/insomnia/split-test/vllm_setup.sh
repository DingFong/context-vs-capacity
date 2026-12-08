#!/bin/bash
# Step 2a: install vLLM and download the 4B into departmental scratch (home has a
# 150k-file quota). Run on a login node (compute nodes may have no internet).
set -euo pipefail
export CVC_SCRATCH="${CVC_SCRATCH:-/insomnia001/depts/edu/users/$USER}"
export UV_CACHE_DIR="$CVC_SCRATCH/.cache/uv"
export UV_PYTHON_INSTALL_DIR="$CVC_SCRATCH/.local/python"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface"
export PATH="$CVC_SCRATCH/.local/bin:$PATH"
VLLM_VERSION="${VLLM_VERSION:-0.10.2}"
mkdir -p "$CVC_SCRATCH/envs" "$CVC_SCRATCH/split-test"
if ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh \
    | env UV_INSTALL_DIR="$CVC_SCRATCH/.local/bin" INSTALLER_NO_MODIFY_PATH=1 sh
fi
if [ ! -x "$CVC_SCRATCH/envs/vllm/bin/vllm" ]; then
  uv venv "$CVC_SCRATCH/envs/vllm" --python 3.12 --managed-python
  uv pip install --python "$CVC_SCRATCH/envs/vllm/bin/python" "vllm==$VLLM_VERSION" "transformers<5"
fi
"$CVC_SCRATCH/envs/vllm/bin/python" -c "import vllm, torch, transformers; print('vllm', vllm.__version__, 'torch', torch.__version__, 'transformers', transformers.__version__)"
# MODELS="Qwen/Qwen3-4B-Instruct-2507 Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8" for test H4.
for M in ${MODELS:-Qwen/Qwen3-4B-Instruct-2507}; do
  "$CVC_SCRATCH/envs/vllm/bin/hf" download "$M" >/dev/null \
    || "$CVC_SCRATCH/envs/vllm/bin/huggingface-cli" download "$M" >/dev/null
  du -sh "$HF_HOME/hub/models--${M//\//--}"
done
echo "files in scratch env: $(find "$CVC_SCRATCH/envs/vllm" | wc -l)"
echo "setup done"
