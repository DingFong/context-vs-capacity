# Stage 2 Runbook (Decision 0016: Insomnia L40S + GCP CPU VM)

Reproducible launch procedure for **Gate G3 (budget pilot)**, **H6 (tunnel-drop check)**, **Phases 4–5 (4B and 30B FP8 runs)**, and **W6/H7 (Stage 1 L40S re-timing)**.

- **Fixed GPU card:** Insomnia `burst` NVIDIA L40S 46 GB (`--gres=gpu:l40s:1`). Do not mix card types.
- **Agent VM:** GCP CPU-only VM `cvc-dev-cpu` (`n2-standard-8`, no GPU), running OpenHands from `~/benchmarks` and the official SWE-bench scorer.
- **Serving pin:** vLLM `0.10.2`, PyTorch `2.8.0+cu128`, `transformers<5` (`4.57.6`), `--max-model-len 65536 --max-num-seqs 1 --dtype bfloat16 --seed 0`, and OpenHands `max_output_tokens: 4096`.

---

## 1. Start Insomnia L40S server + reverse SSH tunnel

On an Insomnia login node:
```bash
# 4B BF16 (or add --export=ALL,SOLVER=30b for 30B FP8)
sbatch infra/insomnia/split-test/serve_l40s.sbatch
# Wait until "Application startup complete" in /insomnia001/depts/edu/users/$USER/split-test/vllm-<J>.out

# Open the reverse tunnel from the compute node (inside tmux):
tmux new -s tunnel
srun --jobid=<J> --overlap --pty ssh -i ~/.ssh/cvc_gcp -N -o ServerAliveInterval=30 \
  -R 127.0.0.1:8001:localhost:8000 cvctunnel@<GCP_VM_EXTERNAL_IP>
```

On the GCP VM (`cvc-dev-cpu`):
```bash
tmux new -d -s relay 'socat TCP-LISTEN:8000,bind=172.17.0.1,fork,reuseaddr TCP:127.0.0.1:8001'
curl -sS --max-time 10 http://172.17.0.1:8000/v1/models
```

---

## 2. Prepare prompts and LLM configs (`scripts/run_stage2.py prepare`)

For the five-task G3 pilot, copy the prepared `runs/stage1/oracle.bundles.jsonl` from the preparation machine into the same relative path in the VM checkout. Raw experiment inputs are ignored by Git. Its SHA-256 is `38b3b8209d5b9298e65008ae8a92ef74d2bb4f7db9f09c93ecc6e6fbeb643479`. It contains the first five manifest tasks, packed from ContextBench gold line ranges and the issue's base commit with the 4B tokenizer. The full grid requires the corresponding 50-task input.

On the GCP VM inside `context-vs-capacity`:
```bash
# Gate G3 (first 5 tasks of subset50.jsonl)
uv run python scripts/run_stage2.py prepare \
  --subset data/subset50.jsonl --condition tool --limit 5 --out-dir runs/g3/tool

# For bundle conditions (semantic, codescout, oracle, bm25), pass --bundles <*.bundles.jsonl>:
uv run python scripts/run_stage2.py prepare \
  --subset data/subset50.jsonl --condition oracle --bundles runs/stage1/oracle.bundles.jsonl \
  --limit 5 --out-dir runs/g3/oracle

# For E1 oracle-loc (Phase 4):
uv run python scripts/run_stage2.py prepare \
  --subset data/subset50.jsonl --condition oracle-loc --gold-locations runs/stage1/gt_locations.jsonl \
  --out-dir runs/stage2/oracle-loc
```
This writes `instances.txt`, `<condition>.prompts.jsonl`, `llm_4b_l40s.json`, and `llm_30b_fp8_l40s.json` (both with `max_output_tokens: 4096`).

`runs/stage1/gt_locations.jsonl` keeps only `instance_id` and `file_changes` from the 500 rows of `OpenHands/SWE-bench_Verified-locagent`. Build it from the Hugging Face cache, then add `--limit 5` to the `oracle-loc` command above for Checkpoint 1:
```bash
uv run python -c 'import json; from datasets import load_dataset
with open("runs/stage1/gt_locations.jsonl", "w") as f:
    for r in load_dataset("OpenHands/SWE-bench_Verified-locagent", split="test", revision="ffa2f8bf98d03bc317695ad31594cd080d503a76"):
        f.write(json.dumps({"instance_id": r["instance_id"], "file_changes": r["file_changes"]}) + "\n")'
```
Expected SHA-256 values are `ae21d6f5d03a947e116bafbbb4c1b3f00d043822b114ec107fb7db454a28096f` for `gt_locations.jsonl` and `b20299daa6040816f68774f5ffc4a27b5a92ee7eb8f5827887b3a1e084282d08` for the five-task `oracle-loc.prompts.jsonl`. `astropy__astropy-13398` has `file_changes: null` in that dataset, the only one of the 500. The command therefore stops at that task until the team decides how to handle it. The first 43 tasks are unaffected.

---

## 3. Run one task with W1 `/metrics` capture + W4 infra check

The pinned OpenHands fork (`7cf83b8`) reads a local JSONL file through `--dataset`. For inference, pass the file produced by `prepare` for that condition. The official scorer still uses SWE-bench Verified. Start in the project root on the VM in Bash. Set `SOLVER` to `4b` or `30b`, `CONDITION` to `tool`, `oracle-loc`, `semantic`, `codescout`, `oracle`, or `bm25`, and `INST` to one ID from that condition's `instances.txt`. Run one task at a time and retain each attempt directory.

```bash
set -euo pipefail
CVC_REPO=$PWD
SOLVER="${SOLVER:-4b}"
RUN_ROOT="${RUN_ROOT:-$CVC_REPO/runs/stage2}"
: "${CONDITION:?set to tool, oracle-loc, semantic, codescout, oracle, or bm25}" "${INST:?set to a prepared SWE-bench instance ID}"
RUN_DIR="$RUN_ROOT/$CONDITION"
PROMPTS="$RUN_DIR/$CONDITION.prompts.jsonl"
LLM_CFG="$RUN_DIR/llm_4b_l40s.json"
if [[ "$SOLVER" == 30b ]]; then
  LLM_CFG="$RUN_DIR/llm_30b_fp8_l40s.json"
fi
test -s "$PROMPTS"
test -s "$LLM_CFG"
grep -Fxq -- "$INST" "$RUN_DIR/instances.txt"
ATTEMPT=$(mktemp -d "$RUN_DIR/$INST.XXXXXX")
printf '%s\n' "$INST" > "$ATTEMPT/one_instance.txt"

curl -fsS http://172.17.0.1:8000/metrics > "$ATTEMPT/before.prom"
T0=$(date +%s)
(cd ~/benchmarks && uv run swebench-infer "$LLM_CFG" \
  --dataset "$PROMPTS" --split test --select "$ATTEMPT/one_instance.txt" \
  --num-workers 1 --max-attempts 1 --max-retries 0 --output-dir "$ATTEMPT/infer" \
  --max-iterations 100 --workspace docker)
WALL_S=$(( $(date +%s) - T0 ))
curl -fsS http://172.17.0.1:8000/metrics > "$ATTEMPT/after.prom"

shopt -s globstar nullglob
outputs=("$ATTEMPT"/infer/**/output.jsonl)
test "${#outputs[@]}" -eq 1
OUT_JSONL=${outputs[0]}
uv run python -m cvc.infra_check "$OUT_JSONL" --instances "$ATTEMPT/one_instance.txt"

(cd ~/benchmarks && uv run swebench-eval "$OUT_JSONL" --skip-evaluation \
  --model-name "$SOLVER" --output-file "$ATTEMPT/predictions.jsonl")
(cd "$ATTEMPT" && "$HOME/benchmarks/.venv/bin/python" -m swebench.harness.run_evaluation \
  --dataset_name princeton-nlp/SWE-bench_Verified --instance_ids "$INST" \
  --predictions_path predictions.jsonl --max_workers 1 --run_id stage2)

# SETUP_S is the measured share of billed VM time outside inference for this task.
: "${SETUP_S:?set the measured non-inference billed seconds for this task}"
bundle_args=()
case "$CONDITION" in
  oracle|semantic|codescout|bm25)
    bundle_args=(--bundles "$CVC_REPO/runs/stage1/${CONDITION}.bundles.jsonl")
    ;;
esac
uv run python scripts/run_stage2.py record \
  --output "$OUT_JSONL" --solver "$SOLVER" --condition "$CONDITION" \
  --wall-s "$WALL_S" --setup-s "$SETUP_S" --prompts "$PROMPTS" \
  --metrics-before "$ATTEMPT/before.prom" --metrics-after "$ATTEMPT/after.prom" \
  --report "$ATTEMPT/${SOLVER}.stage2.json" --subset data/subset50.jsonl "${bundle_args[@]}" \
  --out "$ATTEMPT/record.jsonl"
```

The recorder checks the issue block in OpenHands' saved first instruction against the prepared row. An evaluation error or a missing score requires another scoring pass. Inspect the official report in the same attempt directory. Keep failed attempts and their billed time separately for the budget calculation.

For example, a 120-second inference followed by 30 seconds of scoring contributes 120 seconds to `WALL_S` and 30 seconds to `SETUP_S`. If VM startup took 60 seconds for ten completed runs, allocate another six seconds of setup to each. Keep a separate tally of paid idle and failed-attempt time to reconcile with the bill.

---

## 4. H6 tunnel-drop check & Gate G3 budget check (`scripts/estimate_budget.py`)

- **H6 check:** during one run, stop the SSH tunnel (`Ctrl-C` in `tmux`), then run `PYTHONPATH=src uv run python -m cvc.infra_check <output.jsonl> --instances <instances.txt>`. Pass means it exits `1` and labels the task `RERUN`.
- **Gate G3 budget check.** Select one clean `record.jsonl` per prepared ID and condition. Verify that the five IDs match across conditions, that each row has a boolean `resolved` and complete P0 measurements, and that GPU and wall times are consistent. List the ten selected absolute record paths in `runs/g3/accepted.txt`, one per line. Account for billed time from infrastructure reruns and setup once when reconciling with VM uptime. Derive the 30B time ratio from the H4 measurements and pilot token counts.
  ```bash
  : "${REMAINING_CREDIT_USD:?set the available credit}" "${RATIO_30B:?set the projected 30B/4B time ratio}"
  while IFS= read -r record; do cat "$record"; done < runs/g3/accepted.txt > runs/g3/pilot_records.jsonl
  uv run python scripts/estimate_budget.py \
    --records runs/g3/pilot_records.jsonl \
    --price-per-h 0.427664 --credit-usd "$REMAINING_CREDIT_USD" --ratio-30b "$RATIO_30B" \
    --n-tasks 50 --conditions-4b 5 --conditions-30b 1
  ```
  The ten clean records give the projection. For the actual pilot bill, also include measured VM time for failed attempts and idle intervals that the ten records do not cover. Pass means exit code `0` (projected billed GCP VM USD ≤ 80% of remaining credit). Always stop `cvc-dev-cpu` and `scancel` Insomnia jobs when finished.
