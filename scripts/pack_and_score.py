"""T12 tool-only Stage 1 scoring entrypoint; T11 bundle runner is not present yet.

Manifest JSONL: {instance_id, solver, trajectory}, one run per task/solver.
instance_id may be the ContextBench ID or original SWE-bench ID. Trajectory paths
are relative to the manifest. solver is the Hugging Face tokenizer/model ID.
Gold comes from the pinned evaluation pool; source text is read at base_commit.
No trajectory commands are executed and no model inference is performed.

Example: uv run python scripts/pack_and_score.py --tool-manifest runs/tool.jsonl
  --repos-dir runs/repos --out runs/stage1/tool.scores.jsonl
  --summary reports/tool_summary.csv

The tool path never calls pack_bundle. CSV groups are per solver, explicitly
unbudgeted, with 95% percentile bootstrap CIs (1000 resamples, seed=0). T11 can
reuse score_tool_row/summarize_tool_rows when its budgeted runner is available.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

from cvc.bundle import fill_content, render_span
from cvc.stage1 import file_scores, line_scores, useful_per_token
from cvc.tasks import Task, load_pool, make_read_lines, repo_at
from cvc.trajectories import viewed_spans


def score_tool_row(task: Task, solver: str, trajectory: Path, repo: Path, count_tokens) -> dict:
    document = json.loads(trajectory.read_text())
    recorded_id = document.get('instance_id') if isinstance(document, dict) else None
    if recorded_id is not None and recorded_id not in {task.issue.instance_id, task.issue.original_inst_id}:
        raise ValueError(f'trajectory instance_id {recorded_id!r} does not match task')
    ranked = viewed_spans(trajectory)
    spans = fill_content(ranked, make_read_lines(repo))
    return {
        'instance_id': task.issue.instance_id,
        'original_inst_id': task.issue.original_inst_id,
        'method': 'tool', 'solver': solver, 'label': 'tool (unbudgeted)',
        'budget_tokens': None, 'budget_matched': False,
        'trajectory': str(trajectory), 'base_commit': task.issue.base_commit,
        'file': file_scores(spans, task.gold)._asdict(),
        'line': line_scores(spans, task.gold)._asdict(),
        'useful_per_token': useful_per_token(spans, task.gold, count_tokens),
        'n_tokens': count_tokens(''.join(render_span(s) for s in spans)),
        'viewed_spans': len(ranked), 'scored_spans': len(spans),
        # Edited/new files can differ from the base checkout; disclose dropped ranges.
        'dropped_spans': len(ranked) - len(spans),
    }


def summarize_tool_rows(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[row['solver']].append(row)
    summaries = []
    for solver, group in sorted(groups.items()):
        summary = {'method': 'tool', 'solver': solver, 'label': 'tool (unbudgeted)',
                   'budget_tokens': None, 'budget_matched': False, 'n_tasks': len(group)}
        metrics = {'file_f1': [r['file']['f1'] for r in group],
                   'line_f1': [r['line']['f1'] for r in group],
                   'useful_per_token': [r['useful_per_token'] for r in group],
                   'n_tokens': [r['n_tokens'] for r in group]}
        for metric, values in metrics.items():
            rng = random.Random(0)
            samples = sorted(mean(rng.choices(values, k=len(values))) for _ in range(1000))
            summary.update({metric + '_mean': mean(values), metric + '_ci_low': samples[24],
                            metric + '_ci_high': samples[974]})
        summaries.append(summary)
    return summaries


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
    from transformers import AutoTokenizer

    tokenizers = {}
    rows = []
    canonical_seen = set()
    for entry in entries:
        task = tasks[entry['instance_id']]
        solver = entry['solver']
        key = (task.issue.instance_id, solver)
        if key in canonical_seen:
            parser.error(f'duplicate canonical task/solver: {key}')
        canonical_seen.add(key)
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
