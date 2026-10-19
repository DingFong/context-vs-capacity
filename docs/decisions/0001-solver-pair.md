# 0001: Solver pair is Qwen3-4B-Instruct-2507 + Qwen3-Coder-30B-A3B-Instruct (BF16)

- Status: accepted
- Team review: open until Wed 2026-10-21 on [#19](https://github.com/DingFong/context-vs-capacity/issues/19)
- Date: 2026-10-17 · Decided by: Ting-Feng (team review pending)
- Affects: spec §4.1; plan T6, T14–T16

## Context
The proposal's Qwen2.5-Coder-3B/7B resolve almost nothing on SWE-bench Verified (7B: 1.8% zero-shot, SWE-Gym), so 50-task comparisons would show no signal.

## Decision
Small: Qwen3-4B-Instruct-2507 (13.4% under OpenHands). Large: Qwen3-Coder-30B-A3B-Instruct (45.2%). Reproduce CodeScout Table 6 with this exact pair first.

## Options considered
- Qwen2.5-Coder 3B/7B (proposal) — near-zero resolve rate.
- Qwen3-14B dense as the large solver — cleaner size comparison, but no published numbers to check against.
- Qwen3-30B-A3B-Instruct-2507 (same release as the 4B) — no published end-to-end numbers.

## Accepted cost
The pair differs in specialization (general vs. coder) and architecture (dense vs. MoE, 3.3B active), so it compares two deployment options, not pure model size.

## Revisit if
Gate G2 fails on the 30B, or the 4B reproduction lands far from 13.4% / 19.6%.
