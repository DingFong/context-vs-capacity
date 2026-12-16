# Stage 2 results

Final tables for the 50 Stage 2 tasks (`data/subset50.jsonl`), built on 2026-12-15 from the per-run records of both CPU VMs. A run is one solver working on one task; it is "resolved" when its patch passes the task's tests.

| File | What it is |
|---|---|
| `questions.md` | Three tables: cost against success for the eight configurations (the spec's question 1), gap closed (question 2), and Stage 1 context quality against Stage 2 success |
| `frontier.svg` | The figure for the first table |
| `summary-4b.md`, `summary-30b.md` | One row per condition with every cost column, and paired comparisons against `tool` |
| `small/stage2-small.cvc-dev-cpu-2.tgz` | Per-run records of the runs on `cvc-dev-cpu-2` (Ting-Feng): 4B `codescout`, `semantic`, `oracle` and 30B `tool`, `codescout` |
| `small/stage2-small.cvc-dev-cpu.tgz` | Per-run records of the runs on `cvc-dev-cpu` (Victor, pull request #46): 4B `tool`, `oracle-loc`, `bm25` |
| `inputs/` | The other files the tables read. `semantic50.l40s.scores.jsonl` and `bm25.retime.scores.jsonl` hold the retrieval GPU-seconds from the re-timing on the 50 tasks; they are byte copies of the files in pull requests #43 and #41. Each `<condition>.stage1.scores.jsonl` holds the file and line recall of the Stage 1 bundle that the condition's prompts were built from |

## The eight configurations

A configuration is a solver plus a condition. The solvers are Qwen3-4B ("4B") and Qwen3-Coder-30B in FP8 ("30B"). The condition says what the solver gets besides the issue text:

| Condition | What the solver gets | Solvers |
|---|---|---|
| `tool` | Nothing; it searches the repository itself with its tools. This is the baseline. | 4B, 30B |
| `bm25` | Code ranked by keyword match. Retrieval uses no GPU, so its retrieval GPU-seconds are 0. | 4B |
| `semantic` | Code ranked by an embedding model. Its 64.9 retrieval GPU-seconds per task include building the index for each task (decision 0017). | 4B |
| `codescout` | Code located by the CodeScout agent (8.1 retrieval GPU-seconds per task). | 4B, 30B |
| `oracle` | The gold context: the code the reference fix needs. A reference, not a method. | 4B |
| `oracle-loc` | The names of the gold files, modules and functions, without code, in CodeScout's format. A reference, not a method. | 4B |

Units: **GPU-s per task** is the solver's GPU-seconds plus the condition's retrieval GPU-seconds. **GB·s** is the solver's GPU memory footprint in GB (model weights, the task's peak cache and fixed overhead; decision 0012, item 4) times its GPU-seconds, so that a larger model also counts for the memory it holds. **Gap closed** is how much of the distance from 4B `tool` to 30B `tool` a 4B condition covers: 1 is all of it, 0 is none, below 0 is worse than 4B `tool`.

## Read this before quoting a number

- **30B `codescout` has 48 of the 50 tasks.** The GCP project lost its billing at 16:38 EST on 2026-12-15, during task 49 (`django__django-13449`); task 50 (`sphinx-doc__sphinx-7748`) never started, and the GPU job ended at 17:32 EST. Decision 0027 fixed in advance that the two 30B rows are then compared on the tasks both have: `codescout` resolved 19 of 48 and `tool` 20 of the same 48 (4 only by `codescout`, 5 only by `tool`, exact McNemar p = 1.0). 30B `tool` resolved neither of the two missing tasks, so on all 50 tasks `codescout` would have 19 to 21 resolved against 20 for `tool`. The headline for this pair is "19 against 20 of the same 48 tasks, no difference".
- **The frontier columns compare rows that are not all on the same tasks.** With every row cut down to those 48 tasks, each "yes" and "no" in the two frontier columns stays the same (30B `tool` is then 20 of 48, 216.2 GPU-s per task).
- **Differences of one to three tasks between 4B conditions are inside the run-to-run noise.** The same condition on the same 9 tasks gave 1 resolved on one VM and 3 on the other (4B `tool`; the 9 runs on `cvc-dev-cpu-2` were made before the work was split in decision 0024 and are not in the tables or the archive). No 4B condition differs from 4B `tool` in the paired test (`summary-4b.md`).
- **Quote the gap-closed intervals, not the point values.** Every interval includes 0, so the data do not show that any condition helps or hurts; they do rule out a 4B condition closing half of the gap (the highest upper end is 0.42). "Not defined in 3 resamples" means that in 3 of the 10,000 resamples the two `tool` rates were equal and the ratio could not be computed.
- **`oracle` and `oracle-loc` are built from the gold answer.** They are left out of the frontier comparison (the figure draws them as grey diamonds). The gap-closed table lists them as references for what perfect context would give.
- **109 of the 300 4B runs have no scorer report and count as unresolved.** A run gets no report when it has nothing to score. For the 53 such runs on `cvc-dev-cpu-2` this was checked in the raw output: 48 produced an empty patch, and 5 (sphinx tasks) produced a patch that held only the image's own `setup.py` and `tox.ini`, which the scoring step removes. The 56 such runs on `cvc-dev-cpu` could not be checked, because their raw output is not in the archive. Every 30B run has a report.
- **Seventeen records were rebuilt** from the conversation archive with `infra/gcp/stage2-grid/rerecord.py`; resolved and GPU-seconds did not change in any of them. Fifteen had no token usage saved by OpenHands: `django__django-12143`, `django__django-13513` and `django__django-15569` in 30B `tool`, 30B `codescout`, 4B `codescout`, 4B `semantic` and 4B `oracle`. Their token, step, memory and tool-time fields were rebuilt. Two 4B `semantic` runs (`django__django-13925`, `django__django-15930`) stopped at the 100-step limit and were first labelled `crash`; their status is now `max_steps`. The record as first written is in the archive as `record.jsonl.before-rerecord`.
- Retrieval GPU-seconds per task come from the re-timing on the 50 tasks (decision 0025).

## Rebuild the tables

Everything the commands read is in the repository. They unpack into `runs/stage2-final/`, which git ignores.

```bash
mkdir -p runs/stage2-final
tar -xzf reports/stage2/small/stage2-small.cvc-dev-cpu-2.tgz -C runs/stage2-final
tar -xzf reports/stage2/small/stage2-small.cvc-dev-cpu.tgz -C runs/stage2-final runs/stage2/tool runs/stage2/oracle-loc runs/stage2/bm25

RC=(--retrieval-cost codescout=reports/stage1/retime-l40s-50/codescout50.l40s.scores.jsonl
    --retrieval-cost semantic=reports/stage2/inputs/semantic50.l40s.scores.jsonl
    --retrieval-cost bm25=reports/stage2/inputs/bm25.retime.scores.jsonl)

uv run python scripts/stage2_questions.py --runs runs/stage2-final/runs/stage2 "${RC[@]}" \
  --stage1-scores codescout=reports/stage2/inputs/codescout.stage1.scores.jsonl \
  --stage1-scores semantic=reports/stage2/inputs/semantic.stage1.scores.jsonl \
  --stage1-scores bm25=reports/stage2/inputs/bm25.stage1.scores.jsonl \
  --stage1-scores oracle=reports/stage2/inputs/oracle.stage1.scores.jsonl \
  --figure reports/stage2/frontier.svg --out reports/stage2/questions.md
uv run python scripts/summarize_stage2.py --runs runs/stage2-final/runs/stage2 --solver 4b "${RC[@]}" --require-complete > reports/stage2/summary-4b.md
uv run python scripts/summarize_stage2.py --runs runs/stage2-final/runs/stage2 --solver 30b \
  --retrieval-cost codescout=reports/stage1/retime-l40s-50/codescout50.l40s.scores.jsonl > reports/stage2/summary-30b.md
```

`git status` shows no change after these commands when the tables are up to date. Only the three named folders are taken from Victor's archive: it also holds earlier and repeated attempts in other folders, which are not part of the tables.
