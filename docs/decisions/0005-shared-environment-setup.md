# 0005: Environment setup is shared: everyone does T0, G1 is a joint session

- Status: accepted
- Team review: open until Wed 2026-10-21 on [#19](https://github.com/DingFong/context-vs-capacity/issues/19)
- Date: 2026-10-19 · Decided by: Ting-Feng
- Affects: plan T0 and T5 (week of Oct 19), README team table; issues #1, #6

## Context
The plan gave T0 (access) and gate G1 (one SWE-bench task end to end) to Ting-Feng, who is busy the week of Oct 19. The environment is the project's top risk, and G1's 3-day timebox should start as soon as a GPU is available.

## Decision
- **T0:** each member checks their own Insomnia access and whether they received GCP course credit. Whoever has credit requests the quota (A100 80GB in two regions, plus an L4), creates the shared dev VM, and adds the others.
- **T5 (G1):** one joint 2–3 hour online session this week. Byeolah drives, following `infra/RUNBOOK.md`; Ting-Feng joins if possible.
- **G2 and G3** (week of Oct 26) stay with Ting-Feng for now; revisit after G1.

## Options considered
- Keep T0 and G1 on Ting-Feng: delays G1 by a week and squeezes the Nov 9 midpoint.
- Hand G1 to Byeolah alone: one point of failure, and everyone needs to know the environment for Stage 2 anyway.

## Accepted cost
A live session needs a common time slot. Knowledge of the GCP setup is spread across the team instead of sitting with one owner.

## Revisit if
There is no common slot this week, or G1 misses its timebox. If several members have GCP credit, the budget grows: revisit G3 and N.
