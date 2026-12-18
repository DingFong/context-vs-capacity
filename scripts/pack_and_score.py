"""Stage 1 runner: pack each method's ranked spans into the token budget and score them.

    uv run python scripts/pack_and_score.py \\
        --ranked runs/stage1/bm25.ranked.jsonl runs/stage1/repomap.ranked.jsonl \\
        --repos-dir runs/repos --out-dir runs/stage1 --summary reports/stage1_summary.csv

`--scores runs/stage1/*.scores.jsonl` (alone or with `--ranked`) adds already-scored methods to the
summary without packing them again, e.g. a method run later or ranked on another machine.

For each `<name>.ranked.jsonl` it writes `<out-dir>/<name>.scores.jsonl`, one line per task,
scored on the packed bundle rather than the raw ranking, so every method is compared at the
same budget. Gold comes from the pinned pool (`load_pool`); methods never see it.

The summary CSV has one row per method over all tasks (`tasks=all`), plus a `tasks=answered`
supplement for methods that left some bundles empty (decision 0010): `n_tasks`, then
`<metric>_mean`, `_ci_low` and `_ci_high` for each metric, with 95% percentile bootstrap CIs
(1,000 resamples, seed=0).
The solvers' tokenizers are identical (tests/test_tokenizer.py), so one bundle serves both.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

from cvc.bundle import Span, bundle_to_json, pack_bundle
from cvc.contract import validate_ranked_line
from cvc.stage1 import file_scores, line_scores, useful_per_token
from cvc.tasks import Task, load_pool, make_read_lines, repo_at

BUDGET = 8192
TOKENIZER = "Qwen/Qwen3-4B-Instruct-2507"
METRICS = (
    "file_precision", "file_recall", "file_f1",
    "line_precision", "line_recall", "line_f1",
    "useful_per_token", "n_tokens", "latency_s", "gpu_s",
)


def _read_ranked(ranked: Path, by_id: dict[str, Task]) -> list[dict]:
    """Parse and check every line before any checkout, so a bad file fails fast."""
    lines = [json.loads(line) for line in ranked.read_text().splitlines() if line.strip()]
    seen: set[str] = set()
    for d in lines:
        validate_ranked_line(d)
        iid = d["instance_id"]
        if iid in seen:
            raise ValueError(f"{ranked.name}: duplicate instance_id {iid}")
        if iid not in by_id:
            raise ValueError(f"{ranked.name}: instance_id {iid} is not in the pool")
        seen.add(iid)
    return lines


def score_ranked_file(
    ranked: Path, tasks: list[Task], repos_dir: Path, out_dir: Path, count_tokens,
    budget: int = BUDGET, write_bundles: bool = False,
) -> Path:
    """Pack and score every task in `<name>.ranked.jsonl`; return the scores path."""
    method = ranked.name.removesuffix(".ranked.jsonl")
    by_id = {t.issue.instance_id: t for t in tasks}
    lines = _read_ranked(ranked, by_id)
    rows = []
    bundles = []
    for d in lines:
        task = by_id[d["instance_id"]]
        spans = [Span(s["file"], s["start_line"], s["end_line"]) for s in d["spans"]]
        with repo_at(task.issue.repo_url, task.issue.base_commit, repos_dir) as repo:
            b = pack_bundle(
                task.issue.instance_id, method, spans, make_read_lines(repo), count_tokens,
                budget=budget, latency_s=d["latency_s"], gpu_s=d["gpu_s"],
            )
        if write_bundles:
            bundles.append(bundle_to_json(b))
        rows.append({
            "instance_id": b.instance_id,
            "method": method,
            "file": file_scores(b.spans, task.gold)._asdict(),
            "line": line_scores(b.spans, task.gold)._asdict(),
            "useful_per_token": useful_per_token(b.spans, task.gold, count_tokens),
            "n_tokens": b.n_tokens,
            "latency_s": b.latency_s,
            "gpu_s": b.gpu_s,
            "n_spans": len(b.spans),
            "dropped": b.dropped,
        })
    out_dir.mkdir(parents=True, exist_ok=True)
    if write_bundles:
        b_out = out_dir / f"{method}.bundles.jsonl"
        b_out.write_text("".join(json.dumps(b) + "\n" for b in bundles))
    out = out_dir / f"{method}.scores.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return out


def _metric(row: dict, metric: str) -> float:
    level, _, part = metric.partition("_")
    if level in ("file", "line") and part in ("precision", "recall", "f1"):
        return row[level][part]
    return row[metric]


def bootstrap_ci(values: list[float], n: int = 1000, seed: int = 0) -> tuple[float, float]:
    """95% percentile bootstrap CI of the mean."""
    rng = random.Random(seed)
    means = sorted(mean(rng.choices(values, k=len(values))) for _ in range(n))
    return means[round(0.025 * n) - 1], means[round(0.975 * n) - 1]


def _summary_row(method: str, tasks: str, group: list[dict]) -> dict:
    row: dict = {"method": method, "tasks": tasks, "budget_tokens": BUDGET, "n_tasks": len(group)}
    for metric in METRICS:
        values = [_metric(r, metric) for r in group]
        low, high = bootstrap_ci(values)
        row |= {f"{metric}_mean": mean(values), f"{metric}_ci_low": low, f"{metric}_ci_high": high}
    return row


def summarize(rows: list[dict]) -> list[dict]:
    """Per method, sorted by name: a `tasks=all` row over every task (empty bundles score 0),
    plus a `tasks=answered` supplement over non-empty bundles when any are empty (decision 0010)."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["method"]].append(r)
    summary = []
    for method, group in sorted(groups.items()):
        summary.append(_summary_row(method, "all", group))
        answered = [r for r in group if r["n_spans"] > 0]
        if len(answered) < len(group):
            summary.append(_summary_row(method, "answered", answered))
    return summary


def write_summary(path: Path, summary: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ranked", type=Path, nargs="+", default=[])
    ap.add_argument("--scores", type=Path, nargs="+", default=[],
                    help="already-scored <name>.scores.jsonl files to include in the summary as is")
    ap.add_argument("--repos-dir", type=Path)
    ap.add_argument("--out-dir", type=Path, default=Path("runs/stage1"))
    ap.add_argument("--summary", type=Path, default=Path("reports/stage1_summary.csv"))
    ap.add_argument("--tokenizer", default=TOKENIZER)
    ap.add_argument(
        "--write-bundles",
        action="store_true",
        help="Also write <out-dir>/<method>.bundles.jsonl for Stage 2 prompt preparation.",
    )
    args = ap.parse_args(argv)
    if not args.ranked and not args.scores:
        ap.error("give --ranked and/or --scores")
    if args.ranked and args.repos_dir is None:
        ap.error("--ranked needs --repos-dir")

    rows = []
    for scores in args.scores:
        rows += [json.loads(line) for line in scores.read_text().splitlines() if line.strip()]
    if args.ranked:
        from transformers import AutoTokenizer

        tok = AutoTokenizer.from_pretrained(args.tokenizer)

        def count_tokens(text: str) -> int:
            return len(tok.encode(text, add_special_tokens=False))

        tasks = load_pool()
    for ranked in args.ranked:
        out = score_ranked_file(
            ranked, tasks, args.repos_dir, args.out_dir, count_tokens,
            write_bundles=args.write_bundles,
        )
        rows += [json.loads(line) for line in out.read_text().splitlines()]
        print(f"{ranked.name}: scored -> {out}")
    write_summary(args.summary, summarize(rows))
    print(f"summary -> {args.summary}")


if __name__ == "__main__":
    main()
