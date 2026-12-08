# 0018. Run H6 and the five-task G3 pilot with up to US$2 in GCP credit

- Status: accepted
- Date: 2026-12-08 · Decided by: Ting-Feng Huang
- Affects: the tunnel-drop check (H6) and the 4B budget pilot (G3) in the [Stage 2 plan](../plans/2026-11-19-stage2-plan.md).

## Context

The local pilot inputs and scoring checks are ready. Insomnia provides the L40S. The course GCP project bills for the CPU VM that hosts OpenHands and the scorer. Ting-Feng confirmed credit is available and replied “ok” to the US$2 pilot cap after signing in.

## Decision

Use up to US$2 of GCP credit for H6 and five tasks under each of the two 4B conditions, `tool` and `oracle`. Wait for a usable L40S before starting the existing CPU VM. Stop early enough to stay within the cap, including setup, errors and teardown. Stop the VM when finished.

## Options considered

- Check the exact balance before the pilot. The confirmed credit and the small absolute cap allow this limited measurement to proceed.
- Authorize the full grid now. The team needs observed time and cost from the pilot to choose the sample size.

## Accepted cost

The pilot may end with fewer than ten scored runs. Report completed runs and actual VM uptime.

## Revisit if

Additional spending or a different compute setup is needed. The full grid still requires a budget projection against the actual remaining credit.
