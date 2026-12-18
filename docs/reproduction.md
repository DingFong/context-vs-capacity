# Reproduction guide

## Two ways to check the project

**Recompute published results.** From the directory containing `pyproject.toml`, use Python 3.12. No install, network access, model or GPU is required. The command prints a Markdown table to standard output and leaves the archives untouched.

```bash
PYTHONPATH=src python3 -m cvc.reproduce
```

[The expected eight rows](../README.md#repair-results) include both tool baselines. The data flow is as follows.

1. Read the ContextBench and SWE-bench ID pairs in [the manifest](../data/subset50.jsonl). Reject duplicate IDs.
2. Read the three [compact archives](../reports/stage2/small/) in memory. Only the direct `runs/stage2/<condition>/<attempt>/` records enter the comparison. Check the exit code, condition, issue, solver, GPU and any per-issue scorer report. The earlier 48-task run contributes only to the repeat check.
3. Match the [CodeScout](../reports/stage1/retime-l40s-50/codescout50.l40s.scores.jsonl) and [semantic](../reports/stage1/retime-l40s-50/semantic50.l40s.scores.jsonl) measurements by ContextBench ID. Replace the retrieval GPU time carried in each bundle with the measured L40S cost. CPU search, tool baselines and gold controls have zero retrieval GPU charge.
4. Sum solver and retrieval seconds over all attempts. Divide by 3,600 for GPU-hours, by 50 for mean seconds per attempt within a row, or by the number of fixes for seconds per fix. See [cost.py](../src/cvc/cost.py) for the Wilson interval. A missing scorer report can only count as an unresolved 4B attempt.

**Generate new records.** The remaining steps require model and data access, Linux GPU resources, isolated Docker evaluation and time on a CPU host. They may incur costs. A new inference run can produce different patches, even with fixed seeds. The offline command above always reads the published archives.

## 1. Prepare the environments

For a fresh copy, clone the revision containing this guide and run the commands below from its root. For an existing checkout, skip the first two lines.

```bash
git clone https://github.com/DingFong/context-vs-capacity.git
cd context-vs-capacity
uv sync --frozen --group bm25 --group semantic
uv run --frozen --group bm25 --group semantic pytest -q tests
```

Use Python 3.12, Git and uv (tested with uv 0.13.1). The default test selection omits network and model markers. An unmarked semantic test can load Qwen3-Embedding-0.6B, so first use may require a download. Use `HF_HUB_OFFLINE=1` with a populated cache. RepoMap integration tests use a separate Aider environment. The offline result command above does not load any of these packages.

| Environment | Version source |
|---|---|
| Retrieval, packing and tests | [uv.lock](../uv.lock) with the BM25 and semantic groups. PyTorch 2.6.0+cu124 on Linux and Transformers 5.20.1. |
| RepoMap | [Separate Python 3.12 environment](../src/cvc/methods/repomap.py) with aider-chat 0.86.2. |
| CodeScout and solver serving | Use the separate serving environment below with vLLM 0.10.2, PyTorch 2.8.0+cu128 and Transformers 4.57.6 in an isolated environment. |
| Agent and scorer | [OpenHands fork](https://github.com/adityasoni9998/benchmarks/tree/7cf83b841010d1cc939745a155dc53d99ff8bf22) at `7cf83b841010d1cc939745a155dc53d99ff8bf22` with its submodules and Docker. Follow the fork checkout and sync instructions in [the CodeScout setup](../infra/codescout.md). |

[requirements.txt](../requirements.txt) exports the first environment with test dependencies. Use uv with the lockfile to preserve per-package index selection. A pip requirements file lists the CUDA wheel index globally. To check that the export is current, run the following from Bash.

```bash
uv export --locked --offline --all-groups --no-hashes --no-emit-project --emit-index-url --no-annotate --no-header | diff -u requirements.txt -
```

Use the committed [pool](../data/pool.jsonl) and [sample](../data/subset50.jsonl). The optional [pool builder](../scripts/build_pool.py) regenerates them with the pinned ContextBench revision and seed 0. Review [upstream terms](../THIRD_PARTY.md) before downloading external data.

### Prepare both solvers on Insomnia

Use your own writable scratch directory on an internet-connected login node. The following uses the same scratch layout as [the L40S launcher](../infra/insomnia/split-test/serve_l40s.sbatch). Start with a new serving environment. Download both pinned snapshots before using offline compute nodes. These are large downloads.

```bash
set -eu
export CVC_SCRATCH="/insomnia001/depts/edu/users/$USER"
export HF_HOME="$CVC_SCRATCH/.cache/huggingface"
export UV_CACHE_DIR="$CVC_SCRATCH/.cache/uv"
export VLLM_ENV="$CVC_SCRATCH/envs/vllm-t03"
mkdir -p "$CVC_SCRATCH/envs" "$CVC_SCRATCH/split-test"
uv venv "$VLLM_ENV" --python 3.12
uv pip install --python "$VLLM_ENV/bin/python" \
  "vllm==0.10.2" "torch==2.8.0" "transformers==4.57.6"
"$VLLM_ENV/bin/python" - <<'PY'
from pathlib import Path
from huggingface_hub import snapshot_download
import torch, transformers, vllm
assert (vllm.__version__, torch.__version__, transformers.__version__) == (
    "0.10.2", "2.8.0+cu128", "4.57.6"
)
for model, revision in [
    ("Qwen/Qwen3-4B-Instruct-2507", "cdbee75f17c01a7cc42f958dc650907174af0554"),
    ("Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8", "dcaee4d4dfc5ee71ad501f01f530e5652438fde0"),
]:
    folder = Path(snapshot_download(model, revision=revision))
    assert (folder / "config.json").is_file() and any(folder.glob("*.safetensors"))
    print(model, folder)
PY
```

In the same login shell, save the paths for the two separate launches in step 4. These values override the launcher’s historical account defaults.

```bash
snap4="$HF_HOME/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots/cdbee75f17c01a7cc42f958dc650907174af0554"
snap30="$HF_HOME/hub/models--Qwen--Qwen3-Coder-30B-A3B-Instruct-FP8/snapshots/dcaee4d4dfc5ee71ad501f01f530e5652438fde0"
test -s "$snap4/config.json" && test -s "$snap30/config.json"
```

## 2. Retrieve and score code

Use a fresh checkout for new runs. The code below uses Bash and runs from the repository root. These commands reuse the [recorded CodeScout rankings](../reports/stage1/codescout.ranked.jsonl). To regenerate them, follow the [CodeScout inference instructions](../infra/codescout.md) on an isolated, disposable host. Its local runtime executes model commands on that host. For RepoMap, create the isolated environment described in [the adapter](../src/cvc/methods/repomap.py).

```bash
mkdir -p runs/stage1 runs/repos
for method in bm25 semantic; do
  uv run --frozen --group "$method" python -m "cvc.methods.$method" \
    --pool data/pool.jsonl --repos-dir runs/repos --out "runs/stage1/$method.ranked.jsonl"
done
envs/repomap/bin/python -m cvc.methods.repomap \
  --pool data/pool.jsonl --repos-dir runs/repos --out runs/stage1/repomap.ranked.jsonl
uv run --frozen python scripts/pack_and_score.py --write-bundles \
  --ranked runs/stage1/bm25.ranked.jsonl runs/stage1/semantic.ranked.jsonl \
           runs/stage1/repomap.ranked.jsonl reports/stage1/codescout.ranked.jsonl \
  --repos-dir runs/repos --out-dir runs/stage1 --summary runs/stage1/summary.csv
```

The packer re-reads each range at the issue's base commit, removes duplicate lines and writes the snippets that fit the shared budget. Compare the `all` rows with [the recorded summary](../reports/stage1_summary.csv). The [Slurm job](../infra/insomnia/stage1.sbatch) is an alternative for cluster runs.

## 3. Prepare the matched repair tasks

The tool baseline can be prepared immediately from the manifest. The loop consumes the Stage 1 outputs. The final two reference conditions are below. The study used one config file per solver and the same task IDs throughout.

```bash
uv run --frozen python scripts/run_stage2.py prepare --condition tool --out-dir runs/stage2/tool
for method in bm25 semantic codescout; do
  uv run --frozen python scripts/run_stage2.py prepare --condition "$method" \
    --bundles "runs/stage1/$method.bundles.jsonl" --out-dir "runs/stage2/$method"
done
```

<details>
<summary>Prepare the two diagnostic references</summary>

Only these controls use answer annotations as solver inputs. For `astropy__astropy-13398`, LocAgent has no location record. The accepted 4B records include this issue. The run notes specify file names only for this issue. The following reconstruction uses the four paths from the reference patch. The other 49 prompts match the preserved prompt set. The archived run confirms that the 50th issue was evaluated but does not contain its original prompt for a byte comparison.

```bash
uv run --frozen python - <<'PY'
import json, re
from pathlib import Path
from datasets import load_dataset
from cvc.tasks import load_pool, load_issues

out = Path("runs/stage1")
out.mkdir(parents=True, exist_ok=True)
tasks = {t.issue.original_inst_id: t for t in load_pool()}
subset = load_issues(Path("data/subset50.jsonl"))
locations = {r["instance_id"]: r["file_changes"] for r in load_dataset(
    "OpenHands/SWE-bench_Verified-locagent", split="test",
    revision="ffa2f8bf98d03bc317695ad31594cd080d503a76")}
with (out/"oracle.ranked.jsonl").open("w") as ranks, (out/"gt_locations.jsonl").open("w") as loc:
    for issue in subset:
        key = issue.original_inst_id
        task = tasks[key]
        spans = [dict(file=s.file, start_line=s.start_line, end_line=s.end_line) for s in task.gold]
        print(json.dumps(dict(instance_id=issue.instance_id, spans=spans, latency_s=0, gpu_s=0)), file=ranks)
        row = dict(instance_id=key, file_changes=locations[key])
        if key == "astropy__astropy-13398" and not locations[key]:
            files = re.findall(r"^diff --git a/(.*?) b/", task.patch, re.M)
            assert files
            row = dict(instance_id=key, locations=[dict(file=f) for f in files])
        print(json.dumps(row), file=loc)
PY
uv run --frozen python scripts/pack_and_score.py --ranked runs/stage1/oracle.ranked.jsonl \
  --repos-dir runs/repos --out-dir runs/stage1 --summary runs/stage1/oracle-summary.csv --write-bundles
uv run --frozen python scripts/run_stage2.py prepare --condition oracle \
  --bundles runs/stage1/oracle.bundles.jsonl --out-dir runs/stage2/oracle
uv run --frozen python scripts/run_stage2.py prepare --condition oracle-loc \
  --gold-locations runs/stage1/gt_locations.jsonl --out-dir runs/stage2/oracle-loc
```

</details>

## 4. Run the eight repair conditions

Check that every prepared list has 50 unique IDs before starting the servers.

```bash
for method in tool bm25 semantic codescout oracle-loc oracle; do
  ids="runs/stage2/$method/instances.txt"
  test "$(sort -u "$ids" | wc -l)" -eq 50 || exit 1
  cmp runs/stage2/tool/instances.txt "$ids" || exit 1
done
```

Copy `runs/stage2/`, `runs/stage1/*.bundles.jsonl` **and** `runs/stage1/bm25.scores.jsonl` to the same relative paths on the CPU host. Use `~/codescout/benchmarks` for the fork on this host, as required by the pinned batch driver. Its own environment must have the `swebench-infer` and `swebench-eval` entry points. Verify `git -C ~/codescout/benchmarks rev-parse HEAD` against step 1.

On Insomnia, run `sbatch --export=ALL,SOLVER=4b,MODEL_PATH="$snap4" infra/insomnia/split-test/serve_l40s.sbatch` from the shell prepared in step 1. Follow [the tunnel and relay instructions in section 1](../infra/STAGE2_RUNBOOK.md#1-start-insomnia-l40s-server--reverse-ssh-tunnel) after the server starts. Substitute your own host and job ID. Confirm the 4B model name at the relay's `/v1/models` endpoint. Use the batch driver below for scoring. The older runbook's manual pilot uses a different fork directory and five tasks.

The original [batch driver](https://github.com/DingFong/context-vs-capacity/tree/1e4e47120123a3834d561584cd667863d2508dfe/infra/gcp/stage2-grid) lives on the experiment branch. Run the following in a fresh, full Git clone on the CPU host. Extract the pinned driver and its matching Python source into an unused directory. The driver reads the prepared files through the link to your own run directory. It expects the benchmark fork in `~/codescout/benchmarks` and the vLLM relay at `http://172.17.0.1:8000`.

```bash
set -eu
project=$PWD
rev=1e4e47120123a3834d561584cd667863d2508dfe
git cat-file -e "$rev^{commit}" || git fetch origin "$rev"
driver=$(mktemp -d)
git archive "$rev" infra/gcp/stage2-grid scripts src data | tar -x -C "$driver"
ln -s "$project/runs" "$driver/runs"
export CVC_ROOT="$driver"
cd "$driver"
python3 infra/gcp/stage2-grid/make_queue.py 4b tool oracle-loc bm25 semantic codescout oracle > queue-4b.txt
python3 infra/gcp/stage2-grid/make_queue.py 30b tool codescout > queue-30b.txt
wc -l queue-4b.txt queue-30b.txt
```

Expect 300 lines and 100 lines. Run `bash infra/gcp/stage2-grid/grid.sh queue-4b.txt` with the 4B server active. Once that finishes, release the 4B allocation. On the login node use `sbatch --export=ALL,SOLVER=30b,MODEL_PATH="$snap30" infra/insomnia/split-test/serve_l40s.sbatch`. Reconnect the tunnel, verify the FP8 model name, then run `bash infra/gcp/stage2-grid/grid.sh queue-30b.txt` in the same shell. This serial schedule reproduces the conditions on one host. In the reported run, two hosts split the work and each processed one issue at a time. Keep unsuccessful infrastructure attempts separate. Inspect missing reports and preserve raw outputs for a new study.

## 5. Measure retrieval costs and summarize new runs

Return to the project root with `cd "$project"` on the CPU host. For the GPU jobs, use the project checkout on Insomnia. Follow the [semantic timing job](../infra/insomnia/semantic-retime-l40s-50/sem50.sbatch) and [scoring job](../infra/insomnia/semantic-retime-l40s-50/score50.sbatch), and the [CodeScout timing procedure](../infra/codescout.md). Use the same L40S type for the 50 tasks and keep retrieval quality from the original prompts. Save new per-task score files under `runs/retime/` as `semantic.scores.jsonl` and `codescout.scores.jsonl`. For CPU-only BM25, use the matching Stage 1 rows with zero GPU cost.

Use the same shell as step 4. The pinned summary script takes a run directory as input and keeps new estimates separate from the published archives.

```bash
cd "$project"
mkdir -p runs/retime
python3 - <<'PY'
import json
from pathlib import Path
ids = {json.loads(s)["instance_id"] for s in Path("data/subset50.jsonl").read_text().splitlines()}
rows = [json.loads(s) for s in Path("runs/stage1/bm25.scores.jsonl").read_text().splitlines()]
subset = [r for r in rows if r["instance_id"] in ids]
assert len(subset) == len(ids) == 50 and all(r["gpu_s"] == 0 for r in subset)
Path("runs/retime/bm25.scores.jsonl").write_text("".join(json.dumps(r) + "\n" for r in subset))
PY
for solver in 4b 30b; do
  extras=()
  if [[ "$solver" == 4b ]]; then
    extras=(--retrieval-cost bm25=runs/retime/bm25.scores.jsonl --retrieval-cost semantic=runs/retime/semantic.scores.jsonl)
  fi
  PYTHONPATH="$driver/src" python3 "$driver/scripts/summarize_stage2.py" \
    --runs runs/stage2 --solver "$solver" --subset data/subset50.jsonl --require-complete \
    --retrieval-cost codescout=runs/retime/codescout.scores.jsonl "${extras[@]}" \
    --out "runs/summary-$solver.md"
done
```

Confirm the summaries show all six 4B and both 30B conditions, each with 50 tasks. Check sample IDs, model names, scorer reports and retrieval timing units before comparing with the [published table](../README.md#repair-results).
