# 0013: The 30B also runs with the best 4B bundle, if the budget allows

- Status: accepted
- Date: 2026-11-18 · Decided by: Ting-Feng
- Affects: decision 0012 (30B reference: `tool` only); spec §4.3 run counts; plan "After the midpoint"; midpoint report §IV-C and Table IV

## Context
Decision 0012 gives the 30B a single condition, `tool`, as a capacity reference. With only that point, the 4B with a bundle is compared against a 30B without one. That comparison mixes model size with context, and it says nothing about whether the same context helps the larger model.

## Decision
- After the 30B `tool` runs, and only if the 5-task budget pilot shows that the credit covers it, the 30B (same checkpoint as 0012) runs one more condition: the best bundle from the 4B grid.
- **"Best" is fixed before the 4B grid runs:** the bundle condition with the lowest cost per resolved task on the 4B (oracle excluded). On a tie, the one with the higher Stage 1 line recall.
- The 30B best-bundle condition uses exactly the same tasks as the 30B `tool` condition (all 50, or the same 10–15 if 0012's fallback applies), so the two can be compared task by task (paired test).
- Bundles are reused from Stage 1; no retrieval is re-run.
- If the budget does not allow it, the condition is skipped and 0012 stands unchanged.

## Options considered
- A. 30B `tool` only (0012 as is): cheapest, but the 30B has no bundle condition to compare against.
- C. 30B best bundle plus `oracle`: measures how much of the gap context can close (RQ2), but triples the 30B runs; unlikely to fit about $400 of credit.

## Accepted cost
- Doubles the 30B runs when it runs.
- CodeScout's paper reports only +0.8 points for the 30B with locations, so on 50 tasks (about 22 resolved) the difference will most likely not be detectable; the result may read "no measurable gain for the 30B".
- RQ2 (`gap_closed`) is still not measured as designed, because the 30B gets no `oracle` condition.

## Revisit if
The budget pilot shows more room (then consider option C), or the 4B grid shows no bundle beats `tool` on cost per resolved task (then the 30B best-bundle run adds little).
