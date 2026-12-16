# Stage 2 results

Final tables for the 50 Stage 2 tasks (`data/subset50.jsonl`), built on 2026-12-15 from the per-run records of both CPU VMs.

| File | What it is |
|---|---|
| `questions.md` | Cost against success for the eight configurations (Q1), gap closed (Q2), and Stage 1 context quality against Stage 2 success |
| `frontier.svg` | The figure for Q1 |
| `summary-4b.md`, `summary-30b.md` | One row per condition with every cost column, and paired comparisons against `tool` |
| `small/stage2-small.cvc-dev-cpu-2.tgz` | Per-run records of the runs on `cvc-dev-cpu-2` (Ting-Feng): 4B `codescout`, `semantic`, `oracle` and 30B `tool`, `codescout` |

The 4B `tool`, `oracle-loc` and `bm25` runs are Victor's. Their records are in `small/stage2-small.cvc-dev-cpu.tgz`, which is in pull request #46 and not on this branch.

## Read this before quoting a number

- **30B `codescout` has 48 of the 50 tasks.** The GCP project lost its billing at 16:38 EST on 2026-12-15, during task 49 (`django__django-13449`); task 50 (`sphinx-doc__sphinx-7748`) never started, and the GPU job ended at 17:32 EST. Decision 0027 fixed in advance that the two 30B rows are then compared on the tasks both have: `codescout` resolved 19 of 48 and `tool` 20 of the same 48 (4 only by `codescout`, 5 only by `tool`, exact McNemar p = 1.0). 30B `tool` resolved neither of the two missing tasks, so on all 50 tasks `codescout` would have 19 to 21 resolved against 20 for `tool`.
- **Differences of one to three tasks between 4B conditions are inside the run-to-run noise.** The same condition on the same 9 tasks gave 1 resolved on one VM and 3 on the other (4B `tool`). No 4B condition differs from 4B `tool` in the paired test (`summary-4b.md`).
- **`oracle` and `oracle-loc` are built from the gold answer.** They are reference rows and are left out of the frontier.
- **Six 30B records were rebuilt.** OpenHands saved no token usage for `django__django-12143`, `django__django-13513` and `django__django-15569` in both 30B conditions. Their token, step, memory and tool-time fields were rebuilt from the conversation archive with `infra/gcp/stage2-grid/rerecord.py`; resolved, status and GPU-seconds did not change. The record as first written is in the archive as `record.jsonl.before-rerecord`.
- Retrieval GPU-seconds per task come from the re-timing on the 50 tasks (decision 0025).

## Rebuild the tables

The commands need three files that are not in the repository because `runs/` is ignored: the Stage 1 score files under `runs/stage1/` and the re-timing files of `semantic` and `bm25` under `runs/stage2-inputs/retime/`.

```bash
mkdir runs/stage2-final
tar -xzf reports/stage2/small/stage2-small.cvc-dev-cpu-2.tgz -C runs/stage2-final
tar -xzf reports/stage2/small/stage2-small.cvc-dev-cpu.tgz -C runs/stage2-final runs/stage2/tool runs/stage2/oracle-loc runs/stage2/bm25

RC=(--retrieval-cost codescout=reports/stage1/retime-l40s-50/codescout50.l40s.scores.jsonl
    --retrieval-cost semantic=runs/stage2-inputs/retime/semantic50.l40s.scores.jsonl
    --retrieval-cost bm25=runs/stage2-inputs/retime/bm25.scores.jsonl)

uv run python scripts/stage2_questions.py --runs runs/stage2-final/runs/stage2 "${RC[@]}" \
  --stage1-scores codescout=runs/stage1/codescout.scores.jsonl \
  --stage1-scores semantic=runs/stage1/semantic.stage1bundle.scores.jsonl \
  --stage1-scores bm25=runs/stage1/bm25.stage1bundle.scores.jsonl \
  --stage1-scores oracle=runs/stage1/oracle.scores.jsonl \
  --figure reports/stage2/frontier.svg --out reports/stage2/questions.md
uv run python scripts/summarize_stage2.py --runs runs/stage2-final/runs/stage2 --solver 4b "${RC[@]}" --require-complete > reports/stage2/summary-4b.md
uv run python scripts/summarize_stage2.py --runs runs/stage2-final/runs/stage2 --solver 30b \
  --retrieval-cost codescout=reports/stage1/retime-l40s-50/codescout50.l40s.scores.jsonl > reports/stage2/summary-30b.md
```

Only the three named folders are taken from Victor's archive: it also holds earlier and repeated attempts in other folders, which are not part of the tables.
