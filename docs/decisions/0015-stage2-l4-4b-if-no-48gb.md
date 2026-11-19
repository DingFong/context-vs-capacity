# 0015: If neither Insomnia nor GCP G4 works by Nov 22, Stage 2 runs the 4B only on GCP L4

- Status: proposed
- Date: 2026-11-18 · Decided by: Ting-Feng (proposed; accepted only if the trigger below happens)
- Affects: decisions 0012 (30B FP8 reference), 0013 (30B with the best 4B bundle) and 0014 (one 48 GB GPU); `docs/plans/2026-11-18-stage2-hardware.md` fallbacks B and C, tests H4, H6, H7; spec §4.3 run counts, §4.6 cost

## Context
The 30B in FP8 needs a 48 GB card (decision 0014), and the SWE-bench harness needs Docker. Only two places can give us both: Insomnia's GPUs joined to a GCP VM by an SSH tunnel (hardware tests H1 and H3), or a GCP G4 machine, which has been out of stock (test H8). If both fail, there is nowhere to run the 30B, and waiting longer would eat into the Stage 2 schedule (runs end Dec 6).

## Decision
**Trigger, checked on Sun 2026-11-22:** H1 fails both ways or H3 fails, **and** H8 has not created a G4 machine (`g4-standard-24` or `-48`) by then.

If the trigger happens:
- **Stage 2 runs Qwen3-4B-Instruct-2507 only**, on one GCP L4 24 GB (the `cvc-dev-l4` setup that passed gate G1), with G1's settings (65,536 tokens, BF16).
- **No 30B runs.** The capacity reference is the published Qwen3-Coder-30B-A3B result on SWE-bench Verified under OpenHands (45.2%, reported by CodeScout), stated as a reference from a different setup, not as a matched run.
- **One card for every timing:** the 4B solver and the GPU retrieval re-timing (semantic, CodeScout; test H7) all run on the L4. CodeScout's Stage 1 timing was already taken on an L4.
- **Tests stopped:** H4 (30B on Insomnia cards), H6 (queue wait, tunnel drop), and H7 on Insomnia. H5 (per-task metric capture) is still needed, on the L4.

If the trigger does not happen, this record is superseded by the hardware decision written after the tests (0016).

## Options considered
- Keep waiting for G4 stock past Nov 22: no date is known, and each day of delay shortens Stage 2.
- Fallback C of the hardware plan (a different card for each model, cost compared in dollars): it keeps a 30B run, but the cost axis would no longer be GPU-seconds on one card type, which is the project's main measure.
- A 4B and 30B pair on separate providers outside GCP credit: spends money we have not budgeted, and Docker support is unchecked.

## Accepted cost
- The main question ("can good context let the small model catch up with the large one") loses its matched comparison: the 30B number comes from another harness and setup, so the gap can only be read roughly. The paper states this as a limitation.
- Decision 0013's 30B-with-bundle run is dropped.

## Revisit if
A G4 machine or another 48 GB card with Docker becomes available after Nov 22 while there is still budget and time for the 30B `tool` run (about 50 tasks).
