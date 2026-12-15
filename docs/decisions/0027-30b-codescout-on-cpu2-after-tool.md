# 0027: 30B `codescout` runs on `cvc-dev-cpu-2` right after 30B `tool`

- Status: accepted
- Date: 2026-12-15 · Decided by: Ting-Feng Huang (09:32 EST). Chun-Yi (Victor) Tsai is told through Ting-Feng and had not yet answered when this was written.
- Affects: decision 0026 (the row that gives 30B `codescout` to Chun-Yi, and its "if only one 30B server gets a card" item), decision 0024 (who runs what), `runs/stage2/queue-4b-six.txt` on `cvc-dev-cpu-2`.

## Context
Everything is due today. At 09:30 EST Chun-Yi's 30B server job (`14423030`) was still waiting, with an estimated start of 17:31:59, and his VM `cvc-dev-cpu` was stopped. Fifty 30B tasks from 17:32 would end near midnight. Ting-Feng's 30B server job (`14413511`) has a card until 17:31:59, and 30B `tool` on `cvc-dev-cpu-2` had 33 of 50 tasks done, at 7.2 minutes per task, with an expected end between 11:20 and 11:35 EST.

## Decision
30B FP8 `codescout` runs on `cvc-dev-cpu-2` against job `14413511`, directly after 30B `tool`. Chun-Yi does not run 30B `codescout`.

- Same 50 tasks, in the same order as 30B `tool`. Same inputs as decision 0026 names: prompt set with SHA-256 beginning `232cb6581784` (checked on the VM), and a solver config that is byte-identical to the one 30B `tool` uses.
- The 50 lines `30b codescout <task>` were appended to the running queue file at 14:33:33Z (the file before the change is `queue-4b-six.txt.before-20261215T143333Z` on the VM). `grid.sh` reads the queue again after each pass, so the runs start by themselves when `tool` ends. Nothing was stopped or restarted.
- The server job cannot be extended. If it ends before all 50 tasks have a record, the missing tasks are the last ones in the queue order, and the report compares the two 30B conditions on the tasks that both have, with the count stated. Running the missing tasks on another server job (Chun-Yi's waiting job or a new one) is a separate choice for Ting-Feng at that point, and only for the missing task IDs.
- The rest of decision 0026 stands (4B `bm25` by Chun-Yi).

## Options considered
- Wait for Chun-Yi's job, as decision 0026 planned: 50 tasks from 17:32 end near midnight, after the slides are due.
- Submit another 30B job for Ting-Feng: it would wait for a card like Chun-Yi's does.
- Run a fixed subset (for example 40 tasks) to be sure of finishing: a run cut off at 17:32 gives the same tasks, because the order is the same as `tool`, and it may give all 50.

## Accepted cost
- All 50 tasks may not fit. At the `tool` pace 50 tasks need 360 minutes and the window is 356 to 372 minutes. On the 9 tasks where the 4B ran both conditions, a `codescout` run took 0.75 of the time of a `tool` run; whether the 30B behaves the same is not measured.
- The tasks at risk are the end of the queue (`django__django-13513`, `django__django-16502`, `django__django-13449`, `sphinx-doc__sphinx-7748`), not a random sample.
- There is no pause between the two conditions. The full copy, `rerecord.py` and the raw-file audit of 30B `tool` wait until the VM is idle; until then only small record files are read from it.
- One run may take up to 3 hours before `grid.sh` stops it (the longest 30B `tool` run so far took 17 minutes). A stuck run would use a large part of the window, so someone has to look at `grid.log` during the afternoon.

## What this removes
Both 30B rows now come from the same VM and the same server job, so the cost that decision 0026 accepted for them ("different VMs and server jobs") no longer applies.

## Revisit if
- 30B `tool` ends with failed tasks that have to be run again before `codescout` (then fewer `codescout` tasks fit).
- Chun-Yi's server gets a card well before 17:32 (then the last tasks could run on `cvc-dev-cpu`, missing IDs only).
