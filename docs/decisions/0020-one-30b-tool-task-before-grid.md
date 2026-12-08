# 0020. Run one 30B tool task before the full grid

- Status: accepted
- Date: 2026-12-08 · Decided by: Ting-Feng Huang
- Affects: Stage 2 execution order.

## Context
H4 measured 30B generation speed and tool-call parsing. The five-task pilot used 4B throughout. The larger model still needs an official end-to-end evaluation.

## Decision
Run Qwen3-Coder-30B-A3B-Instruct-FP8 once on Django task 12419 under the tool condition. Use the same issue, OpenHands settings and official scorer as the 4B run. Count the result toward the formal 30B baseline only if settings match and scoring and measurements are complete. A valid unresolved outcome also satisfies the infrastructure check.

## Options considered
- Start the 50-task 30B group immediately. A full task has yet to validate the serving, agent and scoring path.
- Start with Django. Its 4B tool run produced an official resolution and a timing reference.

## Accepted cost
The approval is for one task. Start the CPU VM only after the GPU is ready and stop it when finished. The proposed US$12 full-grid cap is a separate decision.

## Revisit if
The endpoint, measurements or official result are incomplete, or the observed runtime materially changes the budget projection.
