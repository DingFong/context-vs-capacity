# T16 tool Step 1: prepared, not launched

Date: November 5, 2026. Branch: `t16-tool-pilot`.

The user confirmed that only G1 is complete, the current VM is an L4, and an
A100 is not available yet. No 50-task inference batch has been started.
Spec §4.8 requires G2/G3 before scaling; decision 0004 requires the A100 for
comparative timings. Decision 0006's L4/65,536-token exception is G1-only.
T16 Step 1 is therefore **incomplete**, with selection preparation finished.

## Prepared artifacts

- `runs/e1_4b/tool/instances.txt`: 50 unique original SWE-bench IDs, in the
  committed subset's existing order, all members of the 313-task pool.
- `runs/e1_4b/tool/preflight.json`: selection, per-repository counts, hashes,
  solver/condition, and explicit prepared-not-launched status. Gate evidence and
  final run configuration are null, not assumed.
- Subset SHA-256:
  `23895c9f3278ec1e63e90fe16039576a7ac544f7a292d39e89c1df34d82c7925`.
- Selection SHA-256:
  `6f299c3b5a4777e63fd37250f58797744afa5454e7004751a72ef94dd7666107`.
- Verified GPU: NVIDIA L4, driver 620.70.06, 23,034 MiB memory.
- Disk: approximately 157 GiB available. Only the G1 OpenHands task image is
  cached; the other task images still require preparation/availability checks.

Artifacts were created exclusively, preserving existing runs. No dependencies,
VMs, images, model servers, or containers were created or changed in preflight.
Gold locations and oracle prompts are not needed for this tool condition.

## Before launching

1. Obtain A100 80GB access and run G2. Record the shared serving configuration
   and concurrency; any adopted context/KV fallback must apply to both solvers.
2. Complete the cost-recording prerequisite (T13), then G3's five-task budget
   pilot. Confirm the planned 100 E1 runs fit the approved remaining budget.
3. Coordinate with the oracle-loc owner: same subset hashes, hardware, fork/SDK,
   serving/decoding settings, seed 0, concurrency, and 100-step maximum. Each
   task/condition runs once. The 4B tool batch is the user's responsibility.
4. Prepare task images, retained logs, billed-time tracking, and source/config
   manifests. Run the tool-only command in the runbook after those checks.

The independent T13 implementation, reporting preparation, and image planning
can proceed while A100 access is pending. No resolve rates or step averages
are reported before the 50 real runs and official evaluation exist. G1's single
L4 run must not be mixed into the A100 T16 comparison.
