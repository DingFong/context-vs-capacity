# G1 trajectory scoring integration review

Validated the saved sympy__sympy-15875 recovery inference through the real
tool-scoring CLI (then `scripts/pack_and_score.py`, now `scripts/score_tool.py`), pinned ContextBench pool, Qwen 4B tokenizer,
and source checkout at b506169ad727ee39cb3d60c8b3ff5e315d443d8e.
No new inference or cloud jobs were launched. AI assistance: Codex review.

Revised 2026-11-19 after the T12 review on PR #24 (Ting-Feng with Claude Code):
the extractor now maps the tail of a clipped file view to its real lines, so the
numbers below were re-run with `scripts/score_tool.py`. The 2026-11-05 run had
reported complexes.py 1–480 and 3471 tokens.

Command (completed with exit code 0):

```bash
uv run python scripts/score_tool.py --tool-manifest runs/g1-scoring-review/manifest.jsonl --repos-dir runs/repos --out runs/g1-scoring-review/scores.jsonl --summary runs/g1-scoring-review/summary.csv
```

Independent inspection found two successful file-editor views of
sympy/functions/elementary/complexes.py (1,181 lines at the base commit), each
clipped by the SDK at label 243. Labels 1–243 match the file's lines 1–243;
labels 244–479 hold the file's last 236 lines (946–1181), and label 480 is the
empty string after the final newline. The saved history exactly matches
tests/fixtures/openhands_traj.json. Production extraction returns 1–243 and
946–1181 once. The score row reports two viewed/scored spans, zero dropped
spans, and 3910 base-source tokens including the two rendered headers (the raw
source lines alone are 3871 tokens with the same tokenizer).

File/line precision, recall, F1 and useful-per-token are all zero. Independently
checked pinned gold ranges are sympy/core/add.py:532–566 and 554–560,
sympy/core/tests/test_arit.py:1863–1933, and
sympy/core/tests/test_assumptions.py:1012–1025. None overlaps the extracted file.
The summary has one task, the correct solver, and the explicit unbudgeted label.
Single-task bootstrap intervals are degenerate and do not establish performance.

The two successful terminal grep reads are search output, which decision 0007
treats as metadata, and are omitted. This confirms policy-conforming extraction, not
complete coverage of everything the agent saw. Edit previews are also excluded.
Manifest prevalidation (pool IDs and trajectory files) was added in the same
revision.

Raw manifest, JSONL and CSV are retained under runs/g1-scoring-review/ (ignored).
