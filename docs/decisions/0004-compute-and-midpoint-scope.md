# 0004: Timed runs on one GCP A100 80GB; Insomnia for dev and Stage 1; midpoint = plan B

- Status: accepted
- Team review: open until Wed 2026-10-21 on [#19](https://github.com/DingFong/context-vs-capacity/issues/19)
- Date: 2026-10-18 · Decided by: Ting-Feng
- Affects: spec §4.6–§4.8, §5; plan T1, T14–T16, T18

## Context
About $400 of course GCP credit; Insomnia is free but has no Docker and a 150k-file quota. The guidelines invalidate comparisons across hardware.

## Decision
All timed measurements on `a2-ultragpu-1g` (1× A100 80GB, BF16). Insomnia for development, Stage 1, and pilots. Budget is checked by gate G3 using billed VM time. Midpoint (Nov 9) delivers taxonomy, Stage 1 results, and the 4B reproduction pilot.

## Options considered
- A100 40GB with FP8 30B — kept only as a G2 fallback.
- Midpoint plan A (no reproduction) / C (full matrix) — too little signal / too risky in three weeks.

## Accepted cost
Stage 2 is capped by the credit; N may stay at 50.

## Revisit if
The A100 80GB quota is denied, or G3 projects over 80% of the remaining credit.

## Notes
- Note (2026-10-22): the ~$400 is 4 members × $100 on separate education billing accounts; the shared project switches billing accounts as each runs out. The decision itself is unchanged.
