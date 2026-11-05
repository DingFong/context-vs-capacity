# 0007: Stage 1 tool rows count visible successful reads without a token cap

- Status: accepted
- Date: 2026-11-05 · Decided by: coding assistant implementing authorized T12
- Affects: T12 trajectory extraction; Stage 1 tool measurements; T11 integration

## Context
The G1 fixture uses native SDK ActionEvent/ObservationEvent history, with repeated
views, a recovered invalid tool call, edits, and terminal output. T11's runner is
absent from this checkout, but T12 needs an executable tool reporting path.

## Decision
Pair observations to preceding actions by action_id. Count visible numbered
file-view lines, cat/sed/head output lines, and rg -n matching lines only when
the observation succeeds. Skip unmatched/failed commands, edit observations,
unsupported shell syntax, and plain outputs with known clipping markers.
Deduplicate ranges in viewing order, without the 8192-token cap. Resolve known
container roots to repo-relative paths and re-read score text at base_commit.

Add a tool-only entrypoint to scripts/pack_and_score.py with reusable scoring
and per-solver summary functions. T11's budgeted runner remains separate future
work. Rows explicitly set method=tool, solver, label='tool (unbudgeted)',
budget_tokens=null and budget_matched=false. Summaries group by solver and use
1000 bootstrap resamples with seed 0. Do not mix these with budget-matched rows.

## Options considered
- Count every requested whole file even if clipped — overstates code actually viewed.
- Count every filename in a search — overstates context beyond returned matching lines.
- Apply the bundle packer — violates spec §4.3's unbudgeted tool baseline.
- Wait for T11 — leaves T12's reporting requirement untestable in this checkout.

## Accepted cost
Unsupported commands are conservatively omitted. Plain output lacks reliable
line offsets when truncated, so known clipped plain output is omitted. Edited
file line positions may differ from the base; no diff-based remapping is done.
Missing/new files are dropped and past-EOF ranges clamped during base scoring;
scored/dropped span counts are reported. This can underestimate viewed context.

## Revisit if
New trajectory/tool schemas appear, T11 lands, or unsupported/truncated commands
materially affect the Stage 1 baseline.
