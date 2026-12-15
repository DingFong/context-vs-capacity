# 0026: Stage 2 adds 4B `bm25` and 30B `codescout`, both run by Chun-Yi

- Status: accepted
- Date: 2026-12-14 · Decided by: Ting-Feng Huang. Chun-Yi (Victor) Tsai had been asked through Ting-Feng and had not yet answered when this was written.
- Affects: decision 0024 (its table and its "Not run in Stage 2" item), decision 0013 (when the 30B bundle condition is picked), decision 0012 (`bm25` "if time allows").

## Context
At about 21:15 EST on 2026-12-14 Chun-Yi reported that his 4B runs would finish early: `tool` was done and `oracle-loc` was at about task 21 of 49, while his L40S server job (`14385342`) runs until 03:19 on 2026-12-15. He asked what else he could run. A server job's model is fixed when the job is submitted, so his card can take another 4B condition but not a 30B one. The 30B `tool` run on `cvc-dev-cpu-2` had not started, because its server job (`14413511`) was still waiting for a card.

## Decision
Two conditions are added. The rest of decision 0024 stands: each condition is run once, on 50 tasks, one run at a time on each VM.

| Who | VM | Run | Solver server |
|---|---|---|---|
| Chun-Yi | `cvc-dev-cpu` | **added:** 4B `bm25`, right after `oracle-loc` | his running 4B job `14385342` |
| Chun-Yi | `cvc-dev-cpu` | **added:** 30B FP8 `codescout`, after his 4B runs | a new server job that he submits with `SOLVER=30b` and no earliest start time |
| Ting-Feng | `cvc-dev-cpu-2` | unchanged: 4B `codescout`, `semantic`, `oracle`, then 30B FP8 `tool` | jobs `14409838`, then `14413511` |

**4B `bm25`**
- The prompt set is built with `scripts/run_stage2.py prepare --condition bm25 --bundles <file>` from Chun-Yi's BM25 bundle file of 2026-12-08. The SHA-256 of `bm25.prompts.jsonl` must begin with `0563b702156c` (bundle file: `235562758488`). If it does not, the run does not start.
- Order: tasks 10 to 50 of `data/subset50.jsonl` first, then tasks 1 to 9. `cvc-dev-cpu-2` ran `bm25` on tasks 1 to 9 before the split (decision 0024). If his card ends before tasks 1 to 9 are done, those 9 records fill the row and the report says which VM each task came from. Where both VMs have a task, his record goes into the table and the other is a check between the two VMs.
- The retrieval cost of `bm25` comes from the L40S re-timing file in PR #41 (decision 0025).

**30B `codescout`**
- Same 50 tasks as 30B `tool`, so the two can be compared task by task (decision 0013).
- Same inputs as the 4B `codescout` runs: bundle file with SHA-256 beginning `78ad9ca8d4ae`, prompt set beginning `232cb6581784`. The solver config is the 30B one that `prepare` writes (`llm_30b_fp8_l40s.json`: `openai/Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8`, `max_output_tokens` 4096, seed 0).
- The server reads the 30B files from Ting-Feng's folder on Insomnia, which is the default path in `infra/insomnia/split-test/serve_l40s.sbatch` for `SOLVER=30b` and is readable by the class group. Nobody can download a second copy: the class storage is full.
- **Why `codescout`:** decision 0013 picks the bundle condition with the lowest 4B cost per resolved task (`oracle` excluded). The rule was applied at 21:05 EST to the first 28 finished tasks of each condition, because Chun-Yi's queue has to be set before the 4B grid ends at about 00:40.

  | 4B condition | Resolved, of 28 | Solver GPU s per task | Retrieval GPU s per task (L40S) | GPU s per resolved task |
  |---|---|---|---|---|
  | `codescout` | 4 | 57.4 | 8.06 | 458 |
  | `semantic` | 5 | 47.5 | 64.92 | 630 |

  `bm25` had no 4B results at that time and is not in this comparison. The report gives the rule's result on all 50 tasks, `bm25` included, next to this choice.
- **If only one 30B server gets a card, `tool` comes first.** If Chun-Yi's 30B server is up on the morning of 2026-12-15 and `cvc-dev-cpu-2` still has none, he runs 30B `tool` instead, and the 30B lines are taken out of the queue on `cvc-dev-cpu-2` so that no task runs twice. Nothing switches by itself; a person has to look.

## Options considered
- Run nothing more: about four hours of a held L40S card stay unused while `bm25`, which decision 0012 wanted "if time allows", has no Stage 2 row.
- Use Chun-Yi's waiting job `14411700` for the 30B: it has an earliest start of 09:00 on 2026-12-15 and its model cannot be changed, so 50 tasks would end in the afternoon.
- Run both 30B conditions on `cvc-dev-cpu-2`, one after the other: about 10 hours on one server job, which misses noon unless the card arrives by about 02:00.
- Repeat 4B `tool` to estimate the variation between runs: Chun-Yi already has 21 `tool` tasks run twice (his first run and his clean rerun). Both sets are kept and give that estimate without new runs.
- Pick the 30B bundle after all 50 4B tasks: this follows decision 0013 to the letter, but the choice would come after Chun-Yi has to set his queue.

## Accepted cost
- The choice of `codescout` rests on 28 of 50 tasks, and one resolved task more or fewer changes the order. If the 50-task numbers rank another bundle condition lower in cost, the report says so and calls the row "30B with CodeScout", not "30B with the best bundle".
- CodeScout's paper reports +0.8 points for the 30B with locations, so on 50 tasks the difference from 30B `tool` will most likely not be detectable (as in decision 0013).
- 30B `tool` and 30B `codescout` come from different VMs and server jobs, as the 4B baseline and the 4B bundle rows already do (decision 0024's accepted cost applies).
- The estimate of 4 to 7 hours for a 30B condition comes from one task (99.2 solver GPU seconds against 33.2 for the 4B on the same Django task). Neither 30B row is certain to be complete by noon, and whether a server job gets a card is not in the team's hands.
- Two more rows have to be checked and summarized on 2026-12-15.

## Revisit if
- Chun-Yi declines, or his 4B runs end too late for `bm25` to finish before 03:19 (then `bm25` is reported on the tasks that finished).
- No 30B server has a card by the morning of 2026-12-15 (then the 30B row is CodeScout's published 45.2% with a note, as planned before this decision).
