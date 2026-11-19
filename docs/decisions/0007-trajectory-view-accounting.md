# 0007: Stage 1 tool rows count the code lines the model saw, without a token cap

- Status: accepted
- Date: 2026-11-05, revised 2026-11-19 · Decided by: Byeolah (T12)
- Team review: Ting-Feng on PR #24 (2026-11-08); the revision applies that review
- Affects: T12 trajectory extraction (`cvc.trajectories`); Stage 1 `tool` rows (`cvc.tool_scoring`, `scripts/score_tool.py`); spec §7

## Context
The G1 fixture uses native OpenHands SDK ActionEvent/ObservationEvent history,
with repeated views, a recovered invalid tool call, edits and terminal output.
The `tool` condition has no bundle, so its Stage 1 context is whatever code the
model read during its run. The SDK (commit 85ecfd9) stores full outputs in the
history but shows the model a shortened copy of long ones, so the stored text
alone overstates what the model read.

## Decision
- Pair observations with their actions by `action_id`. Count only successful
  observations: no `is_error`, no timeout, and terminal exit code 0.
- **Reads:** numbered file-editor `view` lines, and the output lines of a single
  `cat`, `cat -n`, `sed -n 'N,Mp'` or `head`, optionally after `cd DIR &&`.
  Search output (`grep`, `rg`) is metadata, not a read, as in ContextBench, and
  never counts. Pipelines, redirection and unknown flags are skipped.
- **Paths:** `/testbed/` and `/workspace/<repo>/` become repo-relative. Relative
  paths use the observation's `working_dir`, which the SDK records after the
  command, so a leading `cd` is not applied again; only when `working_dir` is
  missing is the `cd` applied from the repo root.
- **Long terminal output:** the SDK cuts the middle of the 30,000-character
  string it sends (output plus working-dir and exit-code lines). Count only the
  lines that lie fully inside its first and last 14,000 characters, a margin
  below the SDK's ~14,900. Output that overflowed tmux's scrollback
  (`[Previous command outputs are truncated.` in the prefix) is skipped.
- **Clipped file-editor views:** the SDK cuts the middle and then numbers the
  lines, so lines after the clip notice carry wrong labels. Count the head
  through the line holding the notice. Map the tail's last k lines to the last
  k lines of the viewed range (its end, or the file's length at base_commit if
  the view had no range or ran past the end). Drop the tail if the file's
  length is unknown or the model edited that file earlier in the run.
- Deduplicate ranges in viewing order, with no 8,192-token cap, and re-read the
  scored text at base_commit.
- **Scoring:** `cvc.tool_scoring` (`score_tool_row`, `summarize_tool_rows`) and
  the CLI `scripts/score_tool.py`, separate from T11's budgeted runner
  `scripts/pack_and_score.py`. Rows set `method=tool`, `solver`,
  `label='tool (unbudgeted)'`, `budget_tokens=null`, `budget_matched=false`.
  Summaries group by solver and report file and line recall and F1,
  useful-per-token and tokens, each with a 95% bootstrap interval (1000
  resamples, seed 0). They are never mixed with budget-matched rows.

## Options considered
- Count every requested whole file, or the full stored output, even if the model
  saw a shortened copy: overstates the code read.
- Count search hits (`rg -n`/`grep -n` lines): ContextBench treats search output
  as metadata; counting it would make `tool` rows incomparable.
- Use the labels after a file-editor clip as they are: in the G1 fixture they
  point at lines 244–480, but the text shown is lines 946–1181.
- Apply the bundle packer: violates spec §4.3's unbudgeted tool baseline.

## Accepted cost
Unsupported commands are omitted, plain output with a clip marker is omitted,
and tails of clipped views of edited files are dropped, so viewed context can be
underestimated. Edited files' line positions may differ from the base; no
diff-based remapping is done. Missing or new files are dropped and past-EOF
ranges clamped during scoring; scored and dropped span counts are reported.

## Revisit if
The OpenHands SDK's truncation rules or trajectory schema change, or
unsupported or clipped commands materially affect the Stage 1 baseline.
