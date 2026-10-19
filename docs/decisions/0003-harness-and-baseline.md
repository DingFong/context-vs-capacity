# 0003: OpenHands harness (3-day timebox); baseline = tool-driven exploration; BM25 as Stage-1 reference

- Status: accepted
- Team review: open until Wed 2026-10-21 on [#19](https://github.com/DingFong/context-vs-capacity/issues/19)
- Date: 2026-10-18 · Decided by: Ting-Feng
- Affects: spec §4.3, §4.7, §4.8; plan T6, T7, T12, T16

## Context
Reproducing CodeScout needs its harness; the environment is the top project risk. Stage 1 also needs an independent budget-matched reference.

## Decision
OpenHands via the CodeScout benchmarks fork (128K context, 100 steps). If one SWE-bench task is not end to end within 3 working days of GPU access, switch to mini-swe-agent. The baseline condition `tool` is the solver exploring with its own tools. BM25 runs in Stage 1 only.

## Options considered
- mini-swe-agent first — simpler and Apptainer-friendly, but a less faithful reproduction.
- A separate keyword retriever as the baseline — not what coding agents do by default.

## Accepted cost
OpenHands needs Docker, so Stage 2 runs on GCP rather than Insomnia.

## Revisit if
G1 misses its timebox, or G3 shows the GCP budget cannot cover Stage 2.
