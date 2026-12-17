#!/bin/bash
# One-time setup for the CodeScout re-timing (decision 0017). Run on an Insomnia LOGIN node:
# it needs internet, and the job itself runs offline. Everything goes to departmental scratch.
#   bash infra/insomnia/codescout-retime-l40s-50/setup.sh
set -euo pipefail
export CVC_SCRATCH="${CVC_SCRATCH:-/insomnia001/depts/edu/users/$USER}"
export UV_CACHE_DIR="$CVC_SCRATCH/.cache/uv"
export UV_PYTHON_INSTALL_DIR="$CVC_SCRATCH/.local/python"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface"
export PATH="$CVC_SCRATCH/.local/bin:$PATH"
D="$CVC_SCRATCH/codescout-rerun"
FORK="$D/benchmarks"
FORK_COMMIT=7cf83b841010d1cc939745a155dc53d99ff8bf22
RG_VERSION=14.1.1
UV_VERSION=0.9.5
VLLM_ENV="${VLLM_ENV:-/insomnia001/depts/edu/users/xd2179/envs/vllm}"
[ -x "$VLLM_ENV/bin/vllm" ] || VLLM_ENV="$CVC_SCRATCH/envs/vllm"
[ -x "$VLLM_ENV/bin/vllm" ] || { echo "no vLLM env: run infra/insomnia/split-test/vllm_setup.sh first" >&2; exit 1; }
mkdir -p "$D" "$CVC_SCRATCH/.local/bin"

if ! command -v uv >/dev/null; then   # a fixed release binary, not the install script
  T=uv-x86_64-unknown-linux-musl
  curl -LsSf "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$T.tar.gz" | tar -xz -C "$D"
  install -m 755 "$D/$T/uv" "$CVC_SCRATCH/.local/bin/uv" && rm -rf "${D:?}/$T"
fi
uv --version

# The model searches with ripgrep (infra/codescout.md installs it with apt on the GCP VM).
if ! command -v rg >/dev/null; then
  T="ripgrep-$RG_VERSION-x86_64-unknown-linux-musl"
  curl -LsSf "https://github.com/BurntSushi/ripgrep/releases/download/$RG_VERSION/$T.tar.gz" | tar -xz -C "$D"
  install -m 755 "$D/$T/rg" "$CVC_SCRATCH/.local/bin/rg" && rm -rf "${D:?}/$T"
fi
rg --version | head -1

if [ ! -d "$FORK/.git" ]; then
  git clone -b agentic_code_search https://github.com/adityasoni9998/benchmarks.git "$FORK"
fi
git -C "$FORK" checkout -q "$FORK_COMMIT"
git -C "$FORK" submodule update --init --recursive
(cd "$FORK" && uv sync --dev --managed-python)

# Display-only patch from infra/codescout.md: rich printing of multi-MB observations hangs for hours.
"$FORK/.venv/bin/python" - "$FORK/benchmarks/agentic_code_search/run_infer.py" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1]); src = path.read_text()
anchor = "            callbacks=[_log_event],\n"
if "visualizer=None" not in src:
    assert src.count(anchor) == 1, "run_infer.py changed: the Conversation(...) call was not found"
    path.write_text(src.replace(anchor, anchor + "            visualizer=None,  # cvc: see infra/codescout.md\n"))
print("visualizer patch:", "visualizer=None" in path.read_text())
PY

"$VLLM_ENV/bin/hf" download OpenHands/CodeScout-4B >/dev/null \
  || "$VLLM_ENV/bin/huggingface-cli" download OpenHands/CodeScout-4B >/dev/null
du -sh "$HF_HOME/hub/models--OpenHands--CodeScout-4B"
"$FORK/.venv/bin/python" -c "
from datasets import load_dataset
d = load_dataset('adityasoni17/SWE-bench_Verified-code-search', split='test')
print('dataset rows', len(d))"
echo "fork $(git -C "$FORK" rev-parse --short HEAD) python $("$FORK/.venv/bin/python" -V) vllm env $VLLM_ENV"
echo "setup done"
