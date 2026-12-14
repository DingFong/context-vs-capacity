"""Stage 2 summary table and paired comparisons against the baseline (decision 0012).

    PYTHONPATH=src python scripts/summarize_stage2.py --runs runs/stage2 --solver 4b \
        --retrieval-cost codescout=reports/stage1/retime-l40s-50/codescout50.l40s.scores.jsonl \
        --out reports/stage2/summary-4b.md

`--retrieval-cost CONDITION=FILE` replaces the retrieval GPU-seconds a bundle carried from Stage 1
with the re-timed value (decision 0017). FILE has one JSON row per task with `instance_id` (the
ContextBench or the SWE-bench ID) and `gpu_s`.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Sequence
from pathlib import Path

from cvc.stage2_summary import (
    apply_retrieval_cost,
    bootstrap_cost_per_resolved_diff,
    holm,
    load_accepted,
    mcnemar,
    summarize,
)


def _read_cost(path: Path, subset: Path) -> dict[str, float]:
    to_swe = {}
    for line in subset.read_text().splitlines():
        row = json.loads(line)
        to_swe[row["instance_id"]] = row["original_inst_id"]
    cost = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        cost[to_swe.get(row["instance_id"], row["instance_id"])] = float(row["gpu_s"])
    return cost


def _f(x: float, digits: int = 1) -> str:
    if isinstance(x, float) and math.isnan(x):
        return "n/a"
    if x in (math.inf, -math.inf):
        return "∞" if x > 0 else "−∞"
    return f"{x:,.{digits}f}"


def render(records, baseline: str, n_boot: int, seed: int) -> str:
    table = summarize(records)
    by = {c: [r for r in records if r.condition == c] for c in table}
    lines = [
        ("| Condition | Tasks | Resolved | Rate (95% CI) | Retrieval GPU-s/task | Solver GPU-s/task | "
        "GPU-s per resolved | GB·s per resolved | Input tokens | Output tokens | Steps | Wall s | Status |"),
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for c in sorted(table, key=lambda c: (c != baseline, c)):
        r = table[c]
        lo, hi = r["resolve_rate_ci"]
        status = ", ".join(f"{k} {v}" for k, v in r["status_counts"].items())
        lines.append(
            f"| `{c}` | {r['n_tasks']} | {r['n_resolved']} | {100 * r['resolve_rate']:.1f}% "
            f"({100 * lo:.1f}–{100 * hi:.1f}) | {_f(r['mean_retrieval_gpu_s'], 2)} | "
            f"{_f(r['mean_solver_gpu_s_per_task'])} | {_f(r['gpu_s_per_resolved_task'])} | "
            f"{_f(r['mem_time_gpu_gb_s_per_resolved_task'], 0)} | {_f(r['mean_in_tokens'], 0)} | "
            f"{_f(r['mean_out_tokens'], 0)} | {_f(r['mean_steps'])} | {_f(r['mean_wall_s'])} | {status} |"
        )
    others = [c for c in sorted(table) if c != baseline]
    if baseline in table and others:
        tests = [mcnemar(by[c], by[baseline]) for c in others]
        adjusted = holm([t["p"] for t in tests])
        lines += [
            "",
            (f"Paired comparisons against `{baseline}` on the tasks both conditions have. "
            f"Difference = condition minus `{baseline}`; interval from {n_boot:,} paired bootstrap "
            f"resamples of tasks (seed {seed})."),
            "",
            ("| Condition | Paired tasks | Resolved only by condition | Resolved only by baseline | "
            "McNemar p | Holm p | GPU-s per resolved, difference (95% interval) | "
            "GB·s per resolved, difference (95% interval) |"),
            "|---|---|---|---|---|---|---|---|",
        ]
        for c, t, p_adj in zip(others, tests, adjusted, strict=True):
            g = bootstrap_cost_per_resolved_diff(by[c], by[baseline], n_boot=n_boot, seed=seed)
            m = bootstrap_cost_per_resolved_diff(
                by[c], by[baseline], value=lambda r: r.peak_mem_gb * r.total_gpu_s, n_boot=n_boot, seed=seed
            )
            lines.append(
                f"| `{c}` | {t['n_paired']} | {t['only_a']} | {t['only_b']} | {t['p']:.3f} | {p_adj:.3f} | "
                f"{_f(g['diff'])} ({_f(g['ci_low'])} to {_f(g['ci_high'])}) | "
                f"{_f(m['diff'], 0)} ({_f(m['ci_low'], 0)} to {_f(m['ci_high'], 0)}) |"
            )
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--solver", required=True, choices=["4b", "30b"])
    ap.add_argument("--baseline", default="tool")
    ap.add_argument("--subset", type=Path, default=Path("data/subset50.jsonl"))
    ap.add_argument("--retrieval-cost", action="append", default=[], metavar="CONDITION=FILE")
    ap.add_argument("--n-boot", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    cost = {}
    for item in args.retrieval_cost:
        condition, _, path = item.partition("=")
        cost[condition] = _read_cost(Path(path), args.subset)
    records = apply_retrieval_cost(load_accepted(args.runs, args.solver), cost)
    text = render(records, args.baseline, args.n_boot, args.seed)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
