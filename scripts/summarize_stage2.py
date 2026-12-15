"""Stage 2 summary table and paired comparisons against the baseline (decision 0012).

    PYTHONPATH=src python scripts/summarize_stage2.py --runs runs/stage2 --solver 4b \
        --retrieval-cost codescout=reports/stage1/retime-l40s-50/codescout50.l40s.scores.jsonl \
        --retrieval-cost semantic=reports/stage1/retime-l40s-50/semantic50.l40s.scores.jsonl \
        --retrieval-cost bm25=reports/stage1/retime-l40s-50/bm25.scores.jsonl \
        --require-complete --out reports/stage2/summary-4b.md

`--retrieval-cost CONDITION=FILE` replaces the retrieval GPU-seconds a bundle carried from Stage 1
with the re-timed value (decision 0017). FILE has one JSON row per task with `instance_id` (the
ContextBench or the SWE-bench ID) and `gpu_s`. Every condition in `RETIMED` needs one.

Under the table the script names every condition that lacks a scored run for a task of `--subset`,
every run excluded as an infrastructure error and every run saved without token usage. It stops
when a record's `resolved` differs from the scorer's report.json in the same attempt folder. With
`--require-complete` it exits with 1 when a condition is not complete.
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
    check_scores,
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


# Decision 0012: the primary comparisons are each bundle condition against `tool`, Holm-corrected
# across them. Other conditions (`oracle-loc`, the E1 check) are compared without a correction.
PRIMARY_FAMILY = ("bm25", "codescout", "oracle", "semantic")
# Decision 0017: these conditions' retrieval GPU-seconds come from the L40S re-timing files.
RETIMED = ("bm25", "codescout", "semantic")


def coverage(records, expected: Sequence[str]) -> dict[str, dict[str, list[str]]]:
    """Per condition: expected tasks with no scored run, infrastructure-error runs, runs without token usage."""
    out = {}
    for c in sorted({r.condition for r in records}):
        recs = [r for r in records if r.condition == c]
        scored = [r for r in recs if not r.is_infra_failure]
        out[c] = {
            "missing": sorted(set(expected) - {r.instance_id for r in scored}),
            "infra": sorted(r.instance_id for r in recs if r.is_infra_failure),
            "no_usage": sorted(r.instance_id for r in scored if r.in_tokens == 0 and r.out_tokens == 0),
        }
    return out


def _f(x: float, digits: int = 1) -> str:
    if isinstance(x, float) and math.isnan(x):
        return "n/a"
    if x in (math.inf, -math.inf):
        return "∞" if x > 0 else "−∞"
    return f"{x:,.{digits}f}"


def render(records, baseline: str, n_boot: int, seed: int, expected: Sequence[str] | None = None,
           unreported: Sequence[tuple[str, str]] = ()) -> str:
    table = summarize(records)
    by = {c: [r for r in records if r.condition == c] for c in table}
    of = f" of {len(expected)}" if expected is not None else ""
    lines = [
        ("| Condition | Tasks | Resolved | Rate (95% CI) | Retrieval GPU-s/task | Solver GPU-s/task | "
         "GPU-s per resolved | GB·s per resolved | GB·s (wall) per resolved | Input tokens | Output tokens | "
         "Steps | Wall s | Tool s | Other s | Status |"),
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for c in sorted(table, key=lambda c: (c != baseline, c)):
        r = table[c]
        lo, hi = r["resolve_rate_ci"]
        status = ", ".join(f"{k} {v}" for k, v in r["status_counts"].items())
        lines.append(
            f"| `{c}` | {r['n_tasks']}{of} | {r['n_resolved']} | {100 * r['resolve_rate']:.1f}% "
            f"({100 * lo:.1f}–{100 * hi:.1f}) | {_f(r['mean_retrieval_gpu_s'], 2)} | "
            f"{_f(r['mean_solver_gpu_s_per_task'])} | {_f(r['gpu_s_per_resolved_task'])} | "
            f"{_f(r['mem_time_gpu_gb_s_per_resolved_task'], 0)} | "
            f"{_f(r['mem_time_wall_gb_s_per_resolved_task'], 0)} | {_f(r['mean_in_tokens'], 0)} | "
            f"{_f(r['mean_out_tokens'], 0)} | {_f(r['mean_steps'])} | {_f(r['mean_wall_s'])} | "
            f"{_f(r['mean_tool_time_s'])} | {_f(r['mean_other_time_s'])} | {status} |"
        )
    lines += [
        "",
        ("GB·s = memory footprint x solver GPU-seconds (decision 0012, item 4); the wall column uses wall time. "
         "Retrieval GPU-seconds count in the GPU-s columns only. Wall s = solver GPU-s + Tool s + Other s."),
    ]
    notes = []
    for c, cov in coverage(records, expected or ()).items():
        if cov["missing"]:
            notes.append(f"- `{c}` has no scored run for {len(cov['missing'])} of {len(expected)} tasks: "
                         f"{', '.join(cov['missing'])}")
        if cov["infra"]:
            notes.append(f"- `{c}` excludes {len(cov['infra'])} run{'s' * (len(cov['infra']) > 1)} as "
                         f"{'infrastructure errors' if len(cov['infra']) > 1 else 'an infrastructure error'}: "
                         f"{', '.join(cov['infra'])}")
        if cov["no_usage"]:
            notes.append(f"- `{c}` has {len(cov['no_usage'])} run{'s' * (len(cov['no_usage']) > 1)} with no token "
                         f"usage saved (its tokens, steps and footprint are too low): {', '.join(cov['no_usage'])}")
    for c in sorted({c for c, _ in unreported}):
        ids = sorted(i for cond, i in unreported if cond == c)
        notes.append(f"- `{c}` counts {len(ids)} run{'s' * (len(ids) > 1)} as resolved with no evaluation report "
                     f"in its folder: {', '.join(ids)}")
    if notes:
        lines += ["", *notes]
    others = [c for c in sorted(table) if c != baseline]
    if baseline in table and others:
        tests = [mcnemar(by[c], by[baseline]) for c in others]
        family = [c for c in others if c in PRIMARY_FAMILY]
        holm_p = dict(zip(family, holm([t["p"] for c, t in zip(others, tests, strict=True) if c in family]), strict=True))
        adjusted = [f"{holm_p[c]:.3f}" if c in holm_p else "—" for c in others]
        lines += [
            "",
            (f"Paired comparisons against `{baseline}` on the tasks both conditions have. "
            f"Difference = condition minus `{baseline}`; interval from {n_boot:,} paired bootstrap "
            f"resamples of tasks (seed {seed}). Holm p covers {', '.join(f'`{c}`' for c in family) or 'no condition'}; "
            "the other rows are descriptive."),
            "",
            ("| Condition | Paired tasks | Resolved only by condition | Resolved only by baseline | "
            "McNemar p | Holm p | GPU-s per resolved, difference (95% interval) | "
            "GB·s per resolved, difference (95% interval) |"),
            "|---|---|---|---|---|---|---|---|",
        ]
        for c, t, p_adj in zip(others, tests, adjusted, strict=True):
            g = bootstrap_cost_per_resolved_diff(by[c], by[baseline], n_boot=n_boot, seed=seed)
            m = bootstrap_cost_per_resolved_diff(
                by[c], by[baseline], value=lambda r: r.memory_time_gpu_gb_s, n_boot=n_boot, seed=seed
            )
            lines.append(
                f"| `{c}` | {t['n_paired']} | {t['only_a']} | {t['only_b']} | {t['p']:.3f} | {p_adj} | "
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
    ap.add_argument("--require-complete", action="store_true",
                    help="exit with 1 when a condition lacks a scored run for a task of --subset")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    expected = [json.loads(line)["original_inst_id"] for line in args.subset.read_text().splitlines()]
    cost = {}
    for item in args.retrieval_cost:
        condition, _, path = item.partition("=")
        cost[condition] = _read_cost(Path(path), args.subset)
    records = load_accepted(args.runs, args.solver)
    present = {r.condition for r in records}
    if unknown := sorted(set(cost) - present):
        raise ValueError(f"--retrieval-cost names conditions with no accepted {args.solver} run in {args.runs}: {unknown}")
    if no_cost := sorted(present & set(RETIMED) - set(cost)):
        raise ValueError(f"no --retrieval-cost file for {no_cost}; decision 0017 takes their cost from the re-timing")
    if extra := sorted({r.instance_id for r in records} - set(expected)):
        raise ValueError(f"runs for tasks outside {args.subset}: {extra}")
    unreported = check_scores(args.runs, args.solver)
    records = apply_retrieval_cost(records, cost)
    text = render(records, args.baseline, args.n_boot, args.seed, expected, unreported)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text, end="")
    incomplete = any(cov["missing"] for cov in coverage(records, expected).values())
    return 1 if args.require_complete and incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
