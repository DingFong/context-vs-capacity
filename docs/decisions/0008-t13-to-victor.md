# 0008: T13 (cost accounting) moves from Byeolah to Victor

- Status: accepted
- Date: 2026-10-26 · Decided by: Ting-Feng
- Affects: plan T13 and the weekly table, README team table; issue #13

## Context
Byeolah had the heaviest midpoint load (T6 G1 drive, T7, T12, T13, T16 `tool`). Of these, T12 and T16 extend her proposal role, the tool-driven baseline (`tool` condition), and T12 reads the trajectory that G1, which she drives, produces. T13 is independent of that role and records the same cost fields (`gpu_s`, latency) that Victor's T11 runner writes.

## Decision
Victor owns T13. Byeolah keeps the `tool` baseline end to end: T6 (drives), T7, T12, T16 `tool`. Victor has T9, T11, T13.

## Options considered
- Keep everything with Byeolah (plan default): five tasks, the heaviest load on the team.
- Move T12 to Victor instead: splits the `tool` baseline across two people, and Byeolah knows the G1 trajectory format best.
- Ting-Feng drives T6 instead of Byeolah: rejected; decision 0005 stands.

## Accepted cost
T13 can start now on CPU, but Victor is busy with T9 and T11 this week, so it may start a few days later. It is first needed at G3 (Nov 2–8).

## Revisit if
T13 is not done by Nov 2, when G3 needs `scripts/estimate_budget.py`.
