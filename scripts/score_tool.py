"""Score the `tool` condition from OpenHands trajectories (T12, decision 0007).

Manifest JSONL: {instance_id, solver, trajectory}, one run per task/solver.
instance_id may be the ContextBench ID or original SWE-bench ID. Trajectory paths
are relative to the manifest. solver is the Hugging Face tokenizer/model ID.
Gold comes from the pinned evaluation pool; source text is read at base_commit.
No trajectory commands are executed and no model inference is performed.

Example: uv run python scripts/score_tool.py --tool-manifest runs/tool.jsonl
  --repos-dir runs/repos --out runs/stage1/tool.scores.jsonl
  --summary reports/tool_summary.csv

The tool path never calls pack_bundle. CSV groups are per solver, explicitly
unbudgeted, with 95% percentile bootstrap CIs (1000 resamples, seed=0). The
scoring itself is in cvc.tool_scoring; the budgeted Stage 1 runner is
scripts/pack_and_score.py (T11).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from cvc.tasks import load_pool, repo_at
from cvc.tool_scoring import score_tool_row, summarize_tool_rows


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tool-manifest', type=Path, required=True)
    parser.add_argument('--repos-dir', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--summary', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out == args.summary or args.out.exists() or args.summary.exists():
        parser.error('output and summary must be distinct new paths')
    entries = [json.loads(line) for line in args.tool_manifest.read_text().splitlines() if line.strip()]
    if not entries:
        parser.error('tool manifest is empty')
    # Validate the entire manifest before any downloads or checkouts.
    seen = set()
    for entry in entries:
        for field in ('instance_id', 'solver', 'trajectory'):
            if not isinstance(entry.get(field), str) or not entry[field]:
                parser.error(f'manifest requires nonempty {field}')
        key = (entry['instance_id'], entry['solver'])
        if key in seen:
            parser.error(f'duplicate task/solver: {key}')
        seen.add(key)
    tasks = {key: t for t in load_pool() for key in (t.issue.instance_id, t.issue.original_inst_id)}
    canonical_seen = set()
    for entry in entries:
        if entry['instance_id'] not in tasks:
            parser.error(f"instance_id not in the pool: {entry['instance_id']}")
        if not (args.tool_manifest.parent / entry['trajectory']).is_file():
            parser.error(f"trajectory not found: {entry['trajectory']}")
        key = (tasks[entry['instance_id']].issue.instance_id, entry['solver'])
        if key in canonical_seen:
            parser.error(f'duplicate canonical task/solver: {key}')
        canonical_seen.add(key)
    from transformers import AutoTokenizer

    tokenizers = {}
    rows = []
    for entry in entries:
        task = tasks[entry['instance_id']]
        solver = entry['solver']
        if solver not in tokenizers:
            tokenizers[solver] = AutoTokenizer.from_pretrained(solver)
        trajectory = args.tool_manifest.parent / entry['trajectory']
        with repo_at(task.issue.repo_url, task.issue.base_commit, args.repos_dir) as repo:
            rows.append(score_tool_row(task, solver, trajectory, repo,
                        lambda text: len(tokenizers[solver].encode(text, add_special_tokens=False))))
    summaries = summarize_tool_rows(rows)
    for path in (args.out, args.summary):
        path.parent.mkdir(parents=True, exist_ok=True)
    # Refuse to overwrite previous experimental results.
    if args.out.exists() or args.summary.exists():
        parser.error('output or summary already exists; choose new paths')
    with args.out.open('x') as stream:
        for row in rows:
            stream.write(json.dumps(row) + '\n')
    with args.summary.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)


if __name__ == '__main__':
    main()
