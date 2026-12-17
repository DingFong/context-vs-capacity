# 0022: No US$12 full-grid cap; Stage 2 spending is bounded by the team's shared course credit

- Status: accepted
- Date: 2026-12-13 · Decided by: Ting-Feng Huang
- Affects: Stage 2 plan phases 4–5 and the H7 re-timing; the budget lines in `reports/PROGRESS.md` and the December 8 meeting reports; gate G3's 80% rule (spec §4.8).

## Context
The December 8 handoff proposed a US$12 cap for the full Stage 2 grid. That number was derived from an earlier "at least US$15" remark, which was a floor and not the balance. Ting-Feng said on 2026-12-08 that the cap is void, but the note stayed in an uncommitted worktree, so the December 13 status check repeated the cap as an open item.

## Decision
There is no US$12 cap. The ceiling for Stage 2 and the re-timing runs is the team's shared course credit on the one GCP project. Ting-Feng gave the total as 300 on 2026-12-13 (the December 8 note recorded about US$400, as 4 × US$100; the balance has not been read from the billing console for this record).

The pilot's projection for 250 × 4B plus 50 × 30B is about US$10 of VM compute ([4B pilot](../../reports/2026-12-08-g3-pilot.json)), far below either figure, so G3's 80% rule is met.

## Options considered
- Keep a US$12 cap. Not chosen: it came from a misread floor and sits close to the US$9.56–10.07 projection, so one rerun batch could breach it.
- Set a new fixed cap per batch. Not chosen: the projection is a few percent of the credit; a per-batch cap adds an approval step without protecting anything.

## Accepted cost
No small number stops a runaway VM. The runbook's teardown step (stop the VM after each session) is the guard. An AI assistant still asks Ting-Feng before it starts anything that spends credit.

## Revisit if
The billing console shows much less credit than 300, or a batch's VM time exceeds several times the pilot's projection.
