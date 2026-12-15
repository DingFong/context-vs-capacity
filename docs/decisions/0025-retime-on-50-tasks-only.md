# 0025: Retrieval re-timing stays at the 50 Stage 2 tasks; no 313-task re-timing before the deadline

- Status: accepted
- Date: 2026-12-14 · Decided by: Ting-Feng Huang
- Affects: decision 0017, item 1 only (its items 2 and 3 stand); the timing columns of `reports/stage1_summary.csv`; the Stage 1 table in the report and slides; hardware plan test H7.

## Context
Decision 0017 asked for all four retrieval methods to be re-timed on all 313 tasks on the Stage 2 card. It also named its own fallback: if Insomnia's queue makes 313 tasks impossible before Stage 2 needs the GPU, re-time on the 50 Stage 2 tasks and label the Stage 1 table as quality on 313 and timing on 50.

By 2026-12-14 every re-timing that was done covers the 50 Stage 2 tasks only: BM25 (PR #41), semantic (PR #43) and CodeScout (PR #44). RepoMap is not part of Stage 2 (decision 0012) and was not re-timed. The one 313-task attempt, CodeScout job `14409646`, stopped at 182 of 313 tasks at 19:54 EST on 2026-12-14, when the class's shared storage on Insomnia was full. Everything, slides included, is due on 2026-12-15, and the 30B server job is waiting for an L40S card.

## Decision
1. Re-timing stays at the 50 Stage 2 tasks for every method. No 313-task re-timing job is submitted again before the deadline.
2. The Stage 1 table shows quality on 313 tasks and L40S timing on the 50 Stage 2 tasks, and its caption says so (report and slides). RepoMap's timing stays the Stage 1 value from its original machine and is marked as not re-timed.
3. Stage 2's per-task retrieval cost uses the 50-task files, as decision 0017 already said.
4. The 182 CodeScout tasks that did finish are kept as a side check, not as a table column. On the 50 Stage 2 tasks the mean GPU time per task is 8.06 s and the mean wall time 15.40 s; on the other 132 tasks they are 8.07 s and 15.79 s. Source: `codescout-rerun/l40s313/timing.jsonl` in Ting-Feng's Insomnia scratch folder, computed on 2026-12-14; the file is not in the repository yet.

## Options considered
- Submit the CodeScout job again on the night of 12/14 to finish the other 131 tasks (about 4.5 hours on one L40S card). Not chosen: it would compete with the 30B server job for a card, the shared storage was still full, and no other method has a 313-task timing to put next to it.
- Re-time every method on 313 tasks after the deadline. Not chosen now: nothing due on 12/15 needs it. See "Revisit if".

## Accepted cost
- The Stage 1 table mixes two task sets: quality on 313 tasks, timing on 50.
- Only CodeScout has evidence that the 50 tasks are representative for timing (item 4). Semantic's cost depends on the size of the repository, because the index build is counted per task, and its 50-task mean (64.9 GPU-seconds) has not been compared with a larger set on the L40S.
- RepoMap has no L40S timing.

## Revisit if
- The report is extended after 12/15 and the shared storage has room. Then submit the CodeScout command again (131 tasks left; the run folder keeps the 182 finished tasks) and re-time the other methods on all 313.
- A reader of the report asks for semantic's cost on all 313 tasks.
