"""Shared command line for context methods: a method only writes `retrieve()`.

    uv run python -m cvc.methods.<name> --pool data/pool.jsonl --repos-dir <dir> \\
        --out runs/stage1/<name>.ranked.jsonl

`retrieve(issue, repo)` returns ranked spans, best first, as
`[{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...]` (repo-relative paths,
1-based inclusive lines), or `(spans, gpu_seconds)` when it used a GPU. A method whose work ran
before the call (CodeScout's agent) returns `(spans, gpu_seconds, earlier_seconds)`; latency_s is
the time of the call plus `earlier_seconds`.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Callable, Union

from cvc.contract import validate_ranked_line
from cvc.tasks import IssueInput, load_issues, repo_at

Spans = list[dict]
Retrieve = Callable[[IssueInput, Path], Union[Spans, tuple[Spans, float], tuple[Spans, float, float]]]


def run_method(retrieve: Retrieve, argv: list[str] | None = None) -> None:
    """Run `retrieve` on every issue in --pool and write one contract-checked JSON line each."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--repos-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--resume",
        action="store_true",
        help="Append to existing --out, skipping instance_ids already written (for 3h Slurm jobs).",
    )
    args = ap.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    done: set[str] = set()
    if args.resume and args.out.exists():
        for raw in args.out.read_text().splitlines():
            if not raw.strip():
                continue
            prev = json.loads(raw)
            validate_ranked_line(prev)
            done.add(prev["instance_id"])
    mode = "a" if (args.resume and args.out.exists()) else "w"
    with args.out.open(mode) as f:
        for issue in load_issues(args.pool):
            if issue.instance_id in done:
                continue
            with repo_at(issue.repo_url, issue.base_commit, args.repos_dir) as repo:
                start = time.perf_counter()
                result = retrieve(issue, repo)
                latency = time.perf_counter() - start
            spans, gpu_s, earlier_s = (*result, 0.0)[:3] if isinstance(result, tuple) else (result, 0.0, 0.0)
            latency += earlier_s
            line = {"instance_id": issue.instance_id, "spans": spans,
                    "latency_s": latency, "gpu_s": gpu_s}
            validate_ranked_line(line)
            f.write(json.dumps(line) + "\n")
            # GPFS reports a 16 MB block size, so Python would buffer ~16 MB (several tasks)
            # in memory; flush so a preempted or killed job keeps every finished line.
            f.flush()
