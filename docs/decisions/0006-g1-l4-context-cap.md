# 0006: G1 L4 connectivity pilot uses a 65,536-token context cap

- Status: accepted
- Date: 2026-11-05 · Decided by: coding assistant within the authorized G1 repair
- Affects: G1 dev pilot only; infra/RUNBOOK.md; spec §7 deviation log

## Context
The user authorized repairing GPU access and completing Step 2. After repair,
vLLM 0.10.2 loaded Qwen3-4B in BF16 but rejected the specified 131,072-token
context: 18.00 GiB of KV cache was required, with 10.85 GiB available on the L4.
The startup log estimated a maximum length of 79,008 tokens.

## Decision
Use max_model_len=65536 and max_num_seqs=1 for G1 connectivity and harness
feasibility on this L4, preserving BF16 weights, automatic KV dtype, and seed 0.
Record the actual context in every artifact. This is a development deviation,
not evidence that the 128K setup passes. Retain the 128K failure log.

The 128K target, A100 measurement requirement, three-working-day fallback, and
G2 fairness requirements are unchanged. Any cap adopted for comparative runs
requires G2 validation for both solvers; do not use this pilot as a timed result.

## Options considered
- Retry 128K with the same memory settings — the measured KV deficit prevents startup.
- Switch to FP8 KV cache — changes numerical behavior unnecessarily for connectivity.
- Provision an A100 — extra infrastructure and spending beyond this dev repair.

## Accepted cost
This pilot does not validate the full requested context window. An agent run
that exceeds the cap must be reported as failed, not silently truncated.

## Revisit if
65,536 fails to start, G1 reaches its fallback deadline, or the A100 is available
for the full 128K setup.
