"""Score the `tool` condition from OpenHands trajectories (T12, decision 0007).

The spans the model saw (`cvc.trajectories.viewed_spans`) are filled from the
checkout at base_commit and scored like a Stage 1 bundle, but without the
8,192-token budget: the rows are labeled `tool (unbudgeted)`. The CLI is
`scripts/score_tool.py`.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

from cvc.bundle import fill_content, render_span
from cvc.stage1 import file_scores, line_scores, useful_per_token
from cvc.tasks import Task, make_read_lines
from cvc.trajectories import viewed_spans

LABEL = 'tool (unbudgeted)'


def score_tool_row(task: Task, solver: str, trajectory: Path, repo: Path, count_tokens) -> dict:
    document = json.loads(Path(trajectory).read_text())
    recorded_id = document.get('instance_id') if isinstance(document, dict) else None
    if recorded_id is not None and recorded_id not in {task.issue.instance_id, task.issue.original_inst_id}:
        raise ValueError(f'trajectory instance_id {recorded_id!r} does not match task')
    read_lines = make_read_lines(repo)

    def line_count(path: str) -> int | None:
        try:
            return len(read_lines(path))
        except (OSError, ValueError):
            return None

    ranked = viewed_spans(trajectory, line_count=line_count)
    spans = fill_content(ranked, read_lines)
    return {
        'instance_id': task.issue.instance_id,
        'original_inst_id': task.issue.original_inst_id,
        'method': 'tool', 'solver': solver, 'label': LABEL,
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
    """Per-solver means with 95% percentile bootstrap CIs (1000 resamples, seed 0)."""
    groups = defaultdict(list)
    for row in rows:
        groups[row['solver']].append(row)
    summaries = []
    for solver, group in sorted(groups.items()):
        summary = {'method': 'tool', 'solver': solver, 'label': LABEL,
                   'budget_tokens': None, 'budget_matched': False, 'n_tasks': len(group)}
        metrics = {'file_recall': [r['file']['recall'] for r in group],
                   'file_f1': [r['file']['f1'] for r in group],
                   'line_recall': [r['line']['recall'] for r in group],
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
