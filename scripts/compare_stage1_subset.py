"""Compare frozen Stage 1 scores on the full pool vs. the Stage 2 subset (Experiment 3).

    uv run python scripts/compare_stage1_subset.py \\
        --scores-dir runs/stage1 \\
        --report reports/stage1_subset50_comparison.md

Reads frozen per-task `<method>.scores.jsonl` files together with the tracked pool and
subset manifests (`data/pool.jsonl`, `data/subset50.jsonl`), verifies unique IDs, full
and subset coverage, and method identity, and computes task-mean file F1, line recall,
95% percentile bootstrap CIs (1,000 resamples, seed 0 — matching `scripts/pack_and_score.py`),
and empty-bundle counts (`n_spans == 0`, included in means). Rows are selected by
`instance_id` in the tracked manifest order (`data/pool.jsonl` for the full pool,
`data/subset50.jsonl` for the subset), so estimates and bootstrap intervals are invariant
to score-file row order.
"""

import argparse
import json
import random
import shlex
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Sequence

DEFAULT_METHODS = ("semantic", "bm25")
DEFAULT_POOL = Path("data/pool.jsonl")
DEFAULT_SUBSET = Path("data/subset50.jsonl")
DEFAULT_SCORES_DIR = Path("runs/stage1")
DEFAULT_REPORT = Path("reports/stage1_subset50_comparison.md")
N_RESAMPLES = 1000
SEED = 0

DISPLAY_NAMES = {
    "semantic": "Semantic",
    "bm25": "BM25",
    "codescout": "CodeScout",
    "repomap": "RepoMap",
}

@dataclass(frozen=True)
class GroupSummary:
    n_tasks: int
    file_f1_mean: float
    file_f1_ci_low: float
    file_f1_ci_high: float
    line_recall_mean: float
    line_recall_ci_low: float
    line_recall_ci_high: float
    n_empty: int
    empty_pct: float


def bootstrap_ci(values: list[float], n: int = N_RESAMPLES, seed: int = SEED) -> tuple[float, float]:
    """95% percentile bootstrap CI of the mean (same convention as scripts/pack_and_score.py)."""
    if not values:
        raise ValueError("bootstrap_ci requires at least one value")
    if n <= 0:
        raise ValueError("n must be positive")
    rng = random.Random(seed)
    means = sorted(mean(rng.choices(values, k=len(values))) for _ in range(n))
    return means[round(0.025 * n) - 1], means[round(0.975 * n) - 1]


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_manifest_ids(path: Path, label: str) -> list[str]:
    """Load unique instance_ids from a manifest JSONL in reproducible manifest order."""
    rows = _read_jsonl(path)
    if not rows:
        raise ValueError(f"{label} manifest {path} is empty")
    seen: set[str] = set()
    ordered: list[str] = []
    for row in rows:
        iid = row.get("instance_id")
        if not isinstance(iid, str) or not iid:
            raise ValueError(f"{label} manifest {path}: missing or invalid instance_id")
        if iid in seen:
            raise ValueError(f"{label} manifest {path}: duplicate instance_id {iid}")
        seen.add(iid)
        ordered.append(iid)
    return ordered


def load_method_scores(path: Path, expected_method: str, pool_ids: Sequence[str]) -> dict[str, dict]:
    """Load and validate a `<method>.scores.jsonl` file against the full pool IDs."""
    rows = _read_jsonl(path)
    by_id: dict[str, dict] = {}
    for row in rows:
        method = row.get("method")
        if method != expected_method:
            raise ValueError(
                f"{path.name}: expected method {expected_method!r}, got {method!r}"
            )
        iid = row.get("instance_id")
        if not isinstance(iid, str) or not iid:
            raise ValueError(f"{path.name}: missing or invalid instance_id")
        if iid in by_id:
            raise ValueError(f"{path.name}: duplicate instance_id {iid}")
        by_id[iid] = row

    pool_set = set(pool_ids)
    score_set = set(by_id)
    missing = sorted(pool_set - score_set)
    if missing:
        raise ValueError(
            f"{path.name}: missing {len(missing)} pool instance_id(s), e.g. {missing[:3]}"
        )
    extra = sorted(score_set - pool_set)
    if extra:
        raise ValueError(
            f"{path.name}: unexpected {len(extra)} non-pool instance_id(s), e.g. {extra[:3]}"
        )
    return by_id


def summarize_group(
    rows_by_id: dict[str, dict],
    ordered_ids: Sequence[str],
    n_resamples: int = N_RESAMPLES,
    seed: int = SEED,
) -> GroupSummary:
    """Compute means, 95% bootstrap CIs, and empty counts over `ordered_ids` (empties included)."""
    if not ordered_ids:
        raise ValueError("ordered_ids must not be empty")
    selected = [rows_by_id[iid] for iid in ordered_ids]
    file_f1s = [float(r["file"]["f1"]) for r in selected]
    line_recalls = [float(r["line"]["recall"]) for r in selected]
    f1_low, f1_high = bootstrap_ci(file_f1s, n=n_resamples, seed=seed)
    lr_low, lr_high = bootstrap_ci(line_recalls, n=n_resamples, seed=seed)
    n_empty = sum(1 for r in selected if int(r["n_spans"]) == 0)
    n_tasks = len(selected)
    return GroupSummary(
        n_tasks=n_tasks,
        file_f1_mean=mean(file_f1s),
        file_f1_ci_low=f1_low,
        file_f1_ci_high=f1_high,
        line_recall_mean=mean(line_recalls),
        line_recall_ci_low=lr_low,
        line_recall_ci_high=lr_high,
        n_empty=n_empty,
        empty_pct=100.0 * n_empty / n_tasks,
    )


def compare_methods(
    scores_dir: Path,
    pool_path: Path,
    subset_path: Path,
    methods: Sequence[str] = DEFAULT_METHODS,
    n_resamples: int = N_RESAMPLES,
    seed: int = SEED,
) -> dict[str, dict[str, GroupSummary]]:
    """Validate manifests and scores, then summarize full pool and subset for each method."""
    pool_ids = load_manifest_ids(pool_path, "pool")
    subset_ids = load_manifest_ids(subset_path, "subset")
    outside_pool = sorted(set(subset_ids) - set(pool_ids))
    if outside_pool:
        raise ValueError(
            f"subset manifest {subset_path} has {len(outside_pool)} ID(s) not in pool, "
            f"e.g. {outside_pool[:3]}"
        )

    results: dict[str, dict[str, GroupSummary]] = {}
    for method in methods:
        score_path = scores_dir / f"{method}.scores.jsonl"
        by_id = load_method_scores(score_path, method, pool_ids)
        results[method] = {
            "pool": summarize_group(by_id, pool_ids, n_resamples=n_resamples, seed=seed),
            "subset": summarize_group(by_id, subset_ids, n_resamples=n_resamples, seed=seed),
        }
    return results


def compare_rankings(results: dict[str, dict[str, GroupSummary]]) -> dict[str, dict[str, object]]:
    """Compare descending method rankings between the full pool and subset for each metric."""
    out: dict[str, dict[str, object]] = {}
    for metric, attr in (("file_f1", "file_f1_mean"), ("line_recall", "line_recall_mean")):
        pool_order = sorted(
            results,
            key=lambda m: (-getattr(results[m]["pool"], attr), m),
        )
        subset_order = sorted(
            results,
            key=lambda m: (-getattr(results[m]["subset"], attr), m),
        )
        out[metric] = {
            "pool": pool_order,
            "subset": subset_order,
            "changed": pool_order != subset_order,
        }
    return out


def _display_name(method: str) -> str:
    return DISPLAY_NAMES.get(method, method)


def _fmt_ci(val: float, low: float, high: float) -> str:
    return f"{val:.3f} ({low:.3f}\u2013{high:.3f})"


def _fmt_empty(summary: GroupSummary) -> str:
    return f"{summary.n_empty} of {summary.n_tasks} ({summary.empty_pct:.1f}%)"


def _fmt_order(methods: Sequence[str]) -> str:
    return " > ".join(_display_name(m) for m in methods)


def render_report(
    results: dict[str, dict[str, GroupSummary]],
    *,
    scores_dir: Path,
    pool_path: Path,
    subset_path: Path,
    report_path: Path,
    n_resamples: int = N_RESAMPLES,
    seed: int = SEED,
) -> str:
    """Render the English Markdown comparison report matching Team Status Part 4."""
    methods = list(results)
    first = results[methods[0]]
    n_pool = first["pool"].n_tasks
    n_sub = first["subset"].n_tasks
    rankings = compare_rankings(results)

    lines: list[str] = [
        f"# Stage 1 Subset Comparison: All {n_pool} vs. {n_sub} Stage 2 Tasks",
        "",
        (
            "Experiment 3 compares retrieval scores for the selected subset "
            f"(`{subset_path}`, n = {n_sub}) with the full input pool "
            f"(`{pool_path}`, n = {n_pool}) for the frozen Stage 1 retrieval scores, "
            "reproducing the CodeScout comparison format in "
            "`reports/2026-11-21-team-status.html` (Part 4)."
        ),
        "",
        "## 1. Per-method comparison (Part 4 format)",
        "",
        (
            "Task-mean file F1 and line recall are reported with 95% percentile bootstrap "
            f"confidence intervals (`n = {n_resamples:,}`, `seed = {seed}`, matching "
            "`scripts/pack_and_score.py:bootstrap_ci`). Empty bundles (`n_spans == 0`) are "
            "counted explicitly and included as 0 in the means (decision 0010 convention). "
            "Rows are selected by `instance_id` in the tracked manifest order "
            f"(`{pool_path}` for the full pool, `{subset_path}` for the subset), so point "
            "estimates and bootstrap intervals are invariant to score-file row order."
        ),
        "",
    ]

    for method in methods:
        name = _display_name(method)
        p = results[method]["pool"]
        s = results[method]["subset"]
        lines.extend(
            [
                f"### {name}",
                "",
                f"| {name} | All {n_pool} (95% interval) | The {n_sub} subset tasks (95% interval) |",
                "|---|---|---|",
                f"| File F1 | {_fmt_ci(p.file_f1_mean, p.file_f1_ci_low, p.file_f1_ci_high)} | {_fmt_ci(s.file_f1_mean, s.file_f1_ci_low, s.file_f1_ci_high)} |",
                f"| Line recall | {_fmt_ci(p.line_recall_mean, p.line_recall_ci_low, p.line_recall_ci_high)} | {_fmt_ci(s.line_recall_mean, s.line_recall_ci_low, s.line_recall_ci_high)} |",
                f"| Empty bundles (`n_spans == 0`) | {_fmt_empty(p)} | {_fmt_empty(s)} |",
                "",
            ]
        )

    f1_rank = rankings["file_f1"]
    lr_rank = rankings["line_recall"]
    f1_status = "changed" if f1_rank["changed"] else "unchanged"
    lr_status = "changed" if lr_rank["changed"] else "unchanged"

    lines.extend(
        [
            "## 2. Method ranking on the full pool vs. the subset",
            "",
            "| Metric | All "
            f"{n_pool} ranking | Subset {n_sub} ranking | Ranking changed? |",
            "|---|---|---|---|",
            f"| File F1 | {_fmt_order(f1_rank['pool'])} | {_fmt_order(f1_rank['subset'])} | {'Yes' if f1_rank['changed'] else 'No'} |",
            f"| Line recall | {_fmt_order(lr_rank['pool'])} | {_fmt_order(lr_rank['subset'])} | {'Yes' if lr_rank['changed'] else 'No'} |",
            "",
            (
                f"Between the evaluated methods ({', '.join(_display_name(m) for m in methods)}), "
                f"the file F1 ordering is **{f1_status}** (`{_fmt_order(f1_rank['pool'])}` on all "
                f"{n_pool} vs. `{_fmt_order(f1_rank['subset'])}` on the {n_sub}), and the line "
                f"recall ordering is **{lr_status}** (`{_fmt_order(lr_rank['pool'])}` on all "
                f"{n_pool} vs. `{_fmt_order(lr_rank['subset'])}` on the {n_sub})."
            ),
            "",
        ]
    )

    lines.extend([
        "| Method | File F1 change (subset − pool) | Line recall change (subset − pool) |",
        "|---|---:|---:|",
    ])
    for method, groups in results.items():
        pool, subset = groups["pool"], groups["subset"]
        lines.append(
            f"| {_display_name(method)} | {subset.file_f1_mean - pool.file_f1_mean:+.3f} "
            f"| {subset.line_recall_mean - pool.line_recall_mean:+.3f} |"
        )
    lines.append("")

    lines.extend(
        [
            "## 3. Interpretation limits",
            "",
            (
                "- **No significance or equivalence claims from overlapping CIs.** Overlapping "
                "95% bootstrap intervals neither establish statistical equivalence between the "
                f"{n_sub}-task subset and the {n_pool}-task pool nor act as a formal test of "
                f"no difference. In addition, the {n_sub} tasks are nested inside the {n_pool}-task "
                "pool, so the two groups are not independent samples."
            ),
            (
                f"- **Descriptive check only.** The full {n_pool}-task Stage 1 summary "
                "(`reports/stage1_summary.csv`) remains the authoritative basis for comparing "
                "Stage 1 retrieval quality."
            ),
            "",
            "## 4. Full-precision values and ordering note",
            "",
            "| Method | Group | n | File F1 mean | Line recall mean | Empty (`n_spans == 0`) |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )

    for method in methods:
        name = _display_name(method)
        for label, key in ((f"All {n_pool}", "pool"), (f"Subset {n_sub}", "subset")):
            g = results[method][key]
            lines.append(
                f"| {name} | {label} | {g.n_tasks} | {g.file_f1_mean:.10f} | "
                f"{g.line_recall_mean:.10f} | {g.n_empty} ({g.empty_pct:.1f}%) |"
            )

    ordering_note = (
        "Bootstrap CIs are computed over rows selected in tracked manifest order "
        f"(`{pool_path}`, `{subset_path}`; `n = {n_resamples:,}`, `seed = {seed}`), "
        "so estimates and intervals do not depend on input score-file row order."
    )
    command = shlex.join([
        "uv", "run", "python", "scripts/compare_stage1_subset.py",
        "--scores-dir", str(scores_dir), "--pool", str(pool_path),
        "--subset", str(subset_path), "--report", str(report_path),
        "--methods", *methods, "--n-resamples", str(n_resamples), "--seed", str(seed),
    ])

    lines.extend(
        [
            "",
            ordering_note,
            "",
            "## 5. Data sources, sample sizes, and reproducibility",
            "",
            (
                "- **Score inputs** (for the original experiment, "
                "copy from Insomnia `ct3316/context-vs-capacity/runs/stage1/full` under "
                "departmental users scratch into `runs/stage1/` before re-running):"
            ),
        ]
    )

    for method in methods:
        score_file = scores_dir / f"{method}.scores.jsonl"
        lines.append(
            f"  - `{score_file}` (`n = {results[method]['pool'].n_tasks}` tasks)."
        )

    lines.extend(
        [
            "- **Input manifests:**",
            f"  - Full pool: `{pool_path}` (`n = {n_pool}` unique `instance_id` values).",
            f"  - Stage 2 subset: `{subset_path}` (`n = {n_sub}` unique `instance_id` values, verified subset of pool).",
            "- **Reference files (read-only):** `scripts/pack_and_score.py`, `reports/stage1_summary.csv`, `reports/2026-11-21-team-status.html` (Part 4).",
            "- **Reproducible command:**",
            "",
            "```bash",
            command,
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--scores-dir", type=Path, default=DEFAULT_SCORES_DIR)
    ap.add_argument("--pool", type=Path, default=DEFAULT_POOL)
    ap.add_argument("--subset", type=Path, default=DEFAULT_SUBSET)
    ap.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    ap.add_argument("--methods", nargs="+", default=list(DEFAULT_METHODS))
    ap.add_argument("--n-resamples", type=int, default=N_RESAMPLES)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)

    results = compare_methods(
        scores_dir=args.scores_dir,
        pool_path=args.pool,
        subset_path=args.subset,
        methods=tuple(args.methods),
        n_resamples=args.n_resamples,
        seed=args.seed,
    )
    report_text = render_report(
        results,
        scores_dir=args.scores_dir,
        pool_path=args.pool,
        subset_path=args.subset,
        report_path=args.report,
        n_resamples=args.n_resamples,
        seed=args.seed,
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(report_text)
    print(f"report -> {args.report}")


if __name__ == "__main__":
    main()
