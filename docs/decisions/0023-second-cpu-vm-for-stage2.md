# 0023: A second CPU VM for Ting-Feng's Stage 2 runs

- Status: accepted
- Date: 2026-12-14 · Decided by: Ting-Feng Huang
- Affects: Stage 2 plan Phases 4–5, `infra/STAGE2_RUNBOOK.md` sections 1 and 3, GCP project `cvc-siri-2026`.

## Context
The team has one CPU VM for OpenHands (`cvc-dev-cpu`), with one checkout and one tunnel port. On 2026-12-13 and 2026-12-14 Chun-Yi Tsai was using it for Stage 2 runs, and his solver-server job was still queued on Insomnia. A second person running on the same VM could disturb his runs or be cut off when he stops the VM.

## Decision
Ting-Feng runs Stage 2 conditions on a second VM, `cvc-dev-cpu-2`, made from a copy of the first VM's disk (same machine type, zone and installed software). The shared VM is left alone. The spending is covered by decision 0022 (shared course credit, no per-grid cap).

The solver reaches the VM as in decision 0019: a temporary key made on Insomnia, restricted to one reverse listener on the VM's loopback port 8001, with no shell, expiring on 2026-12-21 and removed at teardown. It is authorized on the operator's own account on the new VM, which needs no administrator rights there.

## Options considered
- Share `cvc-dev-cpu` and agree time slots with Chun-Yi: no extra cost, but every run waits on two people's schedules and a mistake stops the other person's run.
- Wait until his runs are finished: loses days with no benefit.

## Accepted cost
About US$0.43 per hour while the second VM runs, plus about US$0.50 per day for its 300 GB disk and its fixed address until they are deleted. Two people may run the same condition; if so, the second run is kept as a repeat.

## Revisit if
The team agrees on one owner for all Stage 2 runs, or the shared credit runs low.
