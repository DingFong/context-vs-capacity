# 0011: The midpoint covers Stage 1 and the taxonomy; A100 work moves after it

- Status: accepted
- Date: 2026-11-13 · Decided by: Ting-Feng
- Affects: decision 0004 (midpoint scope only), spec §5 timeline, plan Goal and T12–T16, T18 contents
- Supersedes: the "Midpoint (Nov 9) delivers ..." sentence of decision 0004. The rest of 0004 (one A100 80GB for all timed runs, Insomnia for development and Stage 1) still holds.

## Context
On 2026-11-13 the midpoint report is not yet submitted and the A100 80GB is still unavailable. G2 (T14), G3 (T15) and the E1 4B pilot (T16) all need it, so plan B from decision 0004 cannot be met. Stage 1 for the four bundle methods ran on all 313 pool tasks (PR #30), and the taxonomy and literature table are on `main`.

## Decision
The midpoint report covers:
- the taxonomy and literature table (T17)
- Stage 1 results with CIs for `bm25`, `semantic`, `repomap` and `codescout` (T7–T11)
- G1 PASS on the L4 at 65,536 tokens (T6, decision 0006)
- the plan to Dec 14, including the A100 risk

The A100 is not pursued before the midpoint. G2, G3, E1, the Stage 1 `tool` row (T12, which needs agent trajectories) and cost accounting (T13) move after the midpoint.

## Options considered
- Keep plan B (decision 0004): blocked on the A100, with the report already late.
- Run E1 on the L4 at 65,536 tokens: decision 0006 allows that context cap for G1 only, and the timings would not be comparable with the A100 runs.
- Fall back now to an A100 40GB with an FP8 30B: deferred, not rejected; it is a choice for after the midpoint.

## Accepted cost
The midpoint has no resolve-rate result, so it shows nothing yet on the research question (context vs. solver size). G2, G3, E1 and E2 all have to fit into the weeks before Dec 14, and Insomnia's maintenance falls in the second week of December.

## Revisit if
The course staff expect end-to-end results at the midpoint.
