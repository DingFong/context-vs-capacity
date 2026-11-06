# G1 trajectory scoring integration review

Validated the saved sympy__sympy-15875 recovery inference through the real
scripts/pack_and_score.py CLI, pinned ContextBench pool, Qwen 4B tokenizer,
and source checkout at b506169ad727ee39cb3d60c8b3ff5e315d443d8e.
No new inference or cloud jobs were launched. AI assistance: Codex review.

Command (completed with exit code 0):

```bash
uv run python scripts/pack_and_score.py --tool-manifest runs/g1-scoring-review/manifest.jsonl --repos-dir runs/repos --out runs/g1-scoring-review/scores.jsonl --summary runs/g1-scoring-review/summary.csv
```

Independent inspection found two successful numbered views, each containing
exactly lines 1–480 of sympy/functions/elementary/complexes.py. The saved
history exactly matches tests/fixtures/openhands_traj.json. Production extraction
returns that range once. The score row reports one viewed/scored span, zero
dropped spans, and 3471 base-source tokens including the rendered header.

File/line precision, recall, F1 and useful-per-token are all zero. Independently
checked pinned gold ranges are sympy/core/add.py:532–566 and 554–560,
sympy/core/tests/test_arit.py:1863–1933, and
sympy/core/tests/test_assumptions.py:1012–1025. None overlaps the extracted file.
The summary has one task, the correct solver, and the explicit unbudgeted label.
Single-task bootstrap intervals are degenerate and do not establish performance.

The two successful terminal grep reads are outside the documented supported
command set and are omitted. This confirms policy-conforming extraction, not
complete coverage of everything the agent saw. Edit previews are also excluded.
The previously identified parser newline and manifest prevalidation edge cases
remain outside this integration check and have not been changed.

Raw manifest, JSONL and CSV are retained under runs/g1-scoring-review/ (ignored).
