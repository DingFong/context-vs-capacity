"""The spec's questions from a Stage 2 run tree: frontier (Q1), gap closed (Q2), Stage 1 link.

Reads the accepted 4B and 30B attempts under --runs. A bundle method needs two per-task files, and
they are not the same file (decision 0017: cost from the re-timing, quality and bundles from Stage 1):

- `--retrieval-cost CONDITION=FILE`: the re-timing on the Stage 2 card (JSONL with `instance_id` and
  `gpu_s`), the same files `scripts/summarize_stage2.py` takes under that name.
- `--stage1-scores CONDITION=FILE`: the Stage 1 scores of the bundle the solver received (JSONL with
  `instance_id`, `n_tokens`, `file.recall` and `line.recall`), for the Stage 1 link. The re-timing
  retrieved again and its output differs on some tasks, so its scores do not describe that bundle;
  the script stops when `n_tokens` is not the run's `bundle_tokens`.

    .venv/bin/python scripts/stage2_questions.py --runs runs/stage2 \\
        --retrieval-cost codescout=reports/stage1/retime-l40s-50/codescout50.l40s.scores.jsonl \\
        --retrieval-cost semantic=<semantic re-timing> --retrieval-cost bm25=<bm25 re-timing> \\
        --stage1-scores codescout=runs/stage1/codescout.scores.jsonl \\
        --stage1-scores semantic=<semantic Stage 1 scores> --stage1-scores bm25=<bm25 Stage 1 scores> \\
        --figure reports/stage2/frontier.svg --out reports/stage2/questions.md

Without a 30B `tool` run, pass `--published-30b-tool 0.452` (CodeScout Table 6); the output says so.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path

from cvc.cost import RunRecord, aggregate
from cvc.stage2_questions import gap_closed, pareto_frontier, quality_vs_success
from cvc.stage2_summary import (
    RETIMED,
    apply_retrieval_cost,
    load_accepted,
    read_retrieval_cost,
)

# Conditions whose prompt is built from the gold answer: shown for reference, never on the frontier.
USES_GOLD = ("oracle", "oracle-loc")
SOLVERS = (("4b", "4B"), ("30b", "30B"))


def read_stage1_scores(path: Path, subset: Path) -> dict[str, dict[str, float]]:
    to_swe = {}
    for line in subset.read_text().splitlines():
        row = json.loads(line)
        to_swe[row["instance_id"]] = row["original_inst_id"]
    scores = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        scores[to_swe.get(row["instance_id"], row["instance_id"])] = {
            "n_tokens": int(row["n_tokens"]),
            "line_recall": float(row["line"]["recall"]),
            "file_recall": float(row["file"]["recall"]),
        }
    return scores


def _num(x: float | None, digits: int = 3) -> str:
    return "—" if x is None else f"{x:,.{digits}f}"


def frontier_rows(groups: Mapping[str, Sequence[RunRecord]], n_tasks: int) -> tuple[list[str], dict[str, dict]]:
    stats = {name: aggregate(recs) for name, recs in groups.items()}
    usable = {name for name in stats if name.split(" ", 1)[1] not in USES_GOLD}
    on = {
        key: pareto_frontier({name: (stats[name][key], stats[name]["resolve_rate"]) for name in usable})
        for key in ("mean_gpu_s_per_task", "mean_mem_time_gpu_gb_s")
    }

    def flag(name: str, key: str) -> str:
        return "reference (uses gold context)" if name not in usable else "yes" if name in on[key] else "no"

    lines = [
        "| Configuration | Runs | Rate (95% CI) | GPU-s per task | GB·s per task | GPU-s per resolved | "
        "On the frontier (GPU-s) | On the frontier (GB·s) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, s in stats.items():
        lo, hi = s["resolve_rate_ci"]
        per_resolved = "∞" if s["gpu_s_per_resolved_task"] == math.inf else f"{s['gpu_s_per_resolved_task']:,.1f}"
        lines.append(
            f"| `{name}` | {s['n_tasks']} of {n_tasks} | {100 * s['resolve_rate']:.1f}% ({100 * lo:.1f}–{100 * hi:.1f}) | "
            f"{s['mean_gpu_s_per_task']:,.1f} | {s['mean_mem_time_gpu_gb_s']:,.0f} | {per_resolved} | "
            f"{flag(name, 'mean_gpu_s_per_task')} | {flag(name, 'mean_mem_time_gpu_gb_s')} |"
        )
    lines += [
        "",
        "GPU-s per task = solver GPU-seconds plus the condition's retrieval GPU-seconds, mean over its runs. "
        "GB·s = memory footprint x solver GPU-seconds. A configuration is on the frontier when no other one is "
        "at least as cheap and at least as successful, and better on one of the two; the rows built from the "
        "gold answer are left out of that comparison.",
    ]
    if len({frozenset(r.instance_id for r in recs) for recs in groups.values()}) > 1:
        lines += ["", "The rows are not all on the same tasks, so their comparison is not paired."]
    return lines, {name: {**s, "frontier": name in on["mean_gpu_s_per_task"], "usable": name in usable} for name, s in stats.items()}


# Figure colours (validated as a colour-blind-safe pair): the solver picks the hue, the fill shows the frontier.
SOLVER_COLOUR = {"4B": "#257de0", "30B": "#f47230"}
REFERENCE_COLOUR = "#8a8a8a"
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def _mark(x: float, y: float, colour: str, kind: str, tip: str = "") -> str:
    """One point: a filled dot (on the frontier), a ring (beaten) or a grey diamond (gold-answer reference)."""
    title = f"<title>{escape(tip)}</title>" if tip else ""
    if kind == "reference":
        d = f"M{x:.1f},{y - 6.5:.1f} L{x + 6.5:.1f},{y:.1f} L{x:.1f},{y + 6.5:.1f} L{x - 6.5:.1f},{y:.1f} Z"
        return f'<path d="{d}" fill="{colour}" stroke="#ffffff" stroke-width="2">{title}</path>'
    if kind == "frontier":
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{colour}" stroke="#ffffff" stroke-width="2">{title}</circle>'
    return (
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="#ffffff"/>'
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#ffffff" stroke="{colour}" stroke-width="2.5">{title}</circle>'
    )


def frontier_svg(stats: Mapping[str, Mapping], n_tasks: int) -> str:
    """Resolve rate against GPU-seconds per task (log scale), with 95% intervals and the frontier joined."""
    width, height, left, right, top, bottom = 860, 520, 64, 250, 84, 58
    plot_right, plot_bottom = width - right, height - bottom
    costs = [s["mean_gpu_s_per_task"] for s in stats.values()]
    x_lo, x_hi = math.log10(min(costs) / 1.4), math.log10(max(costs) * 1.4)
    y_hi = max(0.1, math.ceil(max(s["resolve_rate_ci"][1] for s in stats.values()) * 10) / 10)

    def px(cost: float) -> float:
        return left + (math.log10(cost) - x_lo) / (x_hi - x_lo) * (plot_right - left)

    def py(rate: float) -> float:
        return plot_bottom - rate / y_hi * (plot_bottom - top)

    same_n = len({s["n_tasks"] for s in stats.values()}) == 1
    runs = f"{next(iter(stats.values()))['n_tasks']} of {n_tasks} tasks per point" if same_n else "run counts differ between points"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        'font-family="Helvetica, Arial, sans-serif" font-size="13" role="img">',
        "<title>Resolve rate against GPU-seconds per task</title>",
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{left}" y="24" font-size="16" font-weight="bold" fill="{INK}">Resolve rate against GPU cost per task</text>',
        f'<text x="{left}" y="42" fill="{INK_2}">Stage 2, {runs}; bars are 95% Wilson intervals</text>',
    ]
    for i in range(int(round(y_hi * 10)) + 1):
        y = py(i / 10)
        out.append(f'<line x1="{left}" y1="{y:.1f}" x2="{plot_right}" y2="{y:.1f}" stroke="{AXIS if i == 0 else GRID}"/>')
        out.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" fill="{INK_2}">{i * 10}%</text>')
    ticks = [m * 10**e for e in range(0, 6) for m in (1, 2, 3, 5, 7)]
    for tick in ticks:
        if x_lo <= math.log10(tick) <= x_hi:
            out.append(f'<line x1="{px(tick):.1f}" y1="{plot_bottom}" x2="{px(tick):.1f}" y2="{plot_bottom + 5}" stroke="{AXIS}"/>')
            out.append(f'<text x="{px(tick):.1f}" y="{plot_bottom + 20}" text-anchor="middle" fill="{INK_2}">{tick:,}</text>')
    out.append(
        f'<text x="{(left + plot_right) / 2:.0f}" y="{height - 12}" text-anchor="middle" fill="{INK_2}">'
        "GPU-seconds per task: solver plus retrieval (log scale)</text>"
    )
    out.append(f'<text x="{left - 46}" y="{top - 16}" fill="{INK_2}">Resolve rate</text>')

    points = []
    for name, s in stats.items():
        kind = "reference" if not s["usable"] else "frontier" if s["frontier"] else "beaten"
        colour = REFERENCE_COLOUR if kind == "reference" else SOLVER_COLOUR[name.split(" ", 1)[0]]
        label = name if same_n else f"{name} (n={s['n_tasks']})"
        points.append((px(s["mean_gpu_s_per_task"]), py(s["resolve_rate"]), kind, colour, label, s))
    line = sorted((x, y) for x, y, kind, *_ in points if kind == "frontier")
    if len(line) > 1:
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in line)
        out.append(f'<polyline points="{path}" fill="none" stroke="{INK_2}" stroke-width="1.5" opacity="0.55"/>')
    for x, y, _kind, colour, _label, s in points:
        lo, hi = s["resolve_rate_ci"]
        out.append(f'<line x1="{x:.1f}" y1="{py(lo):.1f}" x2="{x:.1f}" y2="{py(hi):.1f}" stroke="{colour}" stroke-width="1.5" opacity="0.45"/>')
    for x, y, kind, colour, label, s in points:
        tip = f"{label}: {100 * s['resolve_rate']:.1f}% resolved, {s['mean_gpu_s_per_task']:,.1f} GPU-s per task"
        out.append(_mark(x, y, colour, kind, tip))

    # Name each point beside it; a label that would cover a point or another label moves up or down.
    taken = [(x - 8, y - 8, x + 8, y + 8) for x, y, *_ in points]
    for x, y, _kind, _colour, label, _s in sorted(points, key=lambda p: (p[1], p[0])):
        w = 7.2 * len(label)
        for dy in (0, -17, 17, -34, 34, -51, 51, -68, 68):
            box = (x + 10, y + dy - 10, x + 14 + w, y + dy + 5)
            if not any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in taken):
                break
        taken.append(box)
        if dy:
            out.append(f'<line x1="{x + 5:.1f}" y1="{y + (5 if dy > 0 else -5):.1f}" x2="{x + 11:.1f}" y2="{y + dy - 2:.1f}" stroke="{AXIS}"/>')
        out.append(
            f'<text x="{x + 13:.1f}" y="{y + dy + 4:.1f}" fill="{INK}" stroke="#ffffff" stroke-width="3" '
            f'paint-order="stroke" stroke-linejoin="round">{escape(label)}</text>'
        )

    lx, ly = plot_right + 44, top + 6
    solvers = [label for label in SOLVER_COLOUR if any(name.startswith(label + " ") for name in stats)]
    legend = [("frontier", SOLVER_COLOUR[label], f"{label} solver") for label in solvers]
    legend += [
        ("frontier", INK_2, "filled: on the frontier"),
        ("beaten", INK_2, "ring: another point is cheaper"),
        (None, None, "and at least as successful"),
        ("reference", REFERENCE_COLOUR, "prompt built from the gold"),
        (None, None, "answer (reference only)"),
    ]
    for i, (kind, colour, text) in enumerate(legend):
        if kind:
            out.append(_mark(lx, ly + 19 * i, colour, kind))
        out.append(f'<text x="{lx + 14}" y="{ly + 4 + 19 * i}" font-size="12" fill="{INK_2}">{text}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--subset", type=Path, default=Path("data/subset50.jsonl"))
    ap.add_argument("--retrieval-cost", action="append", default=[], metavar="CONDITION=FILE",
                    help="re-timed retrieval GPU-seconds per task (decision 0017)")
    ap.add_argument("--stage1-scores", action="append", default=[], metavar="CONDITION=FILE",
                    help="Stage 1 scores of the bundle the solver received, for the Stage 1 link")
    ap.add_argument("--published-30b-tool", type=float, metavar="RATE",
                    help="30B `tool` resolve rate to use when the run tree has no 30B `tool` run, e.g. 0.452")
    ap.add_argument("--n-boot", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--figure", type=Path, help="write the frontier as an SVG file here")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    expected = [json.loads(line)["original_inst_id"] for line in args.subset.read_text().splitlines()]
    cost, stage1 = {}, {}
    for item in args.retrieval_cost:
        condition, _, path = item.partition("=")
        cost[condition] = read_retrieval_cost(Path(path), args.subset)
    for item in args.stage1_scores:
        condition, _, path = item.partition("=")
        stage1[condition] = read_stage1_scores(Path(path), args.subset)
    records = {solver: load_accepted(args.runs, solver) for solver, _ in SOLVERS}
    everything = [r for recs in records.values() for r in recs]
    present = {r.condition for r in everything}
    if unknown := sorted((set(cost) | set(stage1)) - present):
        raise ValueError(
            f"--retrieval-cost or --stage1-scores names conditions with no accepted run in {args.runs}: {unknown}"
        )
    if no_cost := sorted(present & set(RETIMED) - set(cost)):
        raise ValueError(f"no --retrieval-cost file for {no_cost}; decision 0017 takes their cost from the re-timing")
    for r in everything:
        if r.condition in stage1 and stage1[r.condition][r.instance_id]["n_tokens"] != r.bundle_tokens:
            raise ValueError(
                f"--stage1-scores for {r.condition} does not describe the bundle the solver received: "
                f"{r.instance_id} has {stage1[r.condition][r.instance_id]['n_tokens']} tokens there, "
                f"and the {r.solver} run's bundle has {r.bundle_tokens}"
            )
    if extra := sorted({r.instance_id for r in everything} - set(expected)):
        raise ValueError(f"runs for tasks outside {args.subset}: {extra}")
    groups: dict[str, list[RunRecord]] = {}
    for solver, label in SOLVERS:
        scored = [r for r in apply_retrieval_cost(records[solver], cost) if not r.is_infra_failure]
        for condition in sorted({r.condition for r in scored}, key=lambda c: (c != "tool", c)):
            groups[f"{label} {condition}"] = [r for r in scored if r.condition == condition]
    if "4B tool" not in groups:
        raise ValueError(f"no accepted 4B `tool` run in {args.runs}; the gap closed needs it")

    lines = ["Cost against success (spec Q1).", ""]
    table, stats = frontier_rows(groups, len(expected))
    lines += table

    big = groups.get("30B tool")
    if big is None and args.published_30b_tool is None:
        raise ValueError(f"no accepted 30B `tool` run in {args.runs}; pass --published-30b-tool RATE to use a published rate")
    source = (
        "our 30B `tool` runs, on the tasks they share with the 4B runs"
        if big is not None
        else f"a published rate, {100 * args.published_30b_tool:.1f}%, which is not our run and not on this task set; "
        "it is held fixed in the resampling"
    )
    lines += [
        "",
        "Gap closed (spec Q2) = (4B condition rate − 4B `tool` rate) / (30B `tool` rate − 4B `tool` rate). "
        f"30B `tool` rate: {source}. Interval from {args.n_boot:,} paired bootstrap resamples of tasks (seed {args.seed}).",
        "",
        "| Condition | Tasks | 4B condition rate | 4B `tool` rate | 30B `tool` rate | Gap closed (95% interval) |",
        "|---|---|---|---|---|---|",
    ]
    for name, recs in groups.items():
        if not name.startswith("4B ") or name == "4B tool":
            continue
        g = gap_closed(
            recs, groups["4B tool"], big,
            reference_rate=None if big is not None else args.published_30b_tool, n_boot=args.n_boot, seed=args.seed,
        )
        if g["gap_closed"] is None:
            cell = "not defined (30B `tool` is not above 4B `tool`)"
        else:
            lo, hi = g["interval"]
            cell = f"{g['gap_closed']:.2f} ({lo:.2f} to {hi:.2f})"
            if g["undefined_resamples"]:
                cell += f"; not defined in {g['undefined_resamples']:,} resamples"
        lines.append(
            f"| `{name[3:]}` | {g['n']} | {100 * g['rate_method']:.1f}% | {100 * g['rate_tool']:.1f}% | "
            f"{100 * g['rate_big_tool']:.1f}% | {cell} |"
        )

    linked = [c for c in sorted(stage1) if f"4B {c}" in groups]
    if linked:
        lines += [
            "",
            "Stage 1 quality against Stage 2 success on the same task (4B). Recall is that of the condition's "
            "Stage 1 bundle; r is its correlation with resolved (0 or 1) and p is two-sided, from "
            f"{args.n_boot:,} random reassignments of the resolved tasks (seed {args.seed}).",
            "",
            "| Condition | Tasks | Resolved | Line recall, resolved tasks | Line recall, unresolved tasks | r (line) | p (line) | "
            "File recall, resolved tasks | File recall, unresolved tasks | r (file) | p (file) |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        pooled: dict[str, dict] = {"line_recall": {}, "file_recall": {}, "resolved": {}}
        for c in linked:
            solved = {r.instance_id: r.resolved is True for r in groups[f"4B {c}"]}
            cells = []
            for key in ("line_recall", "file_recall"):
                quality = {t: stage1[c][t][key] for t in solved}
                pooled[key].update({(c, t): v for t, v in quality.items()})
                q = quality_vs_success(quality, solved, n_perm=args.n_boot, seed=args.seed)
                cells += [_num(q["mean_resolved"]), _num(q["mean_unresolved"]), _num(q["r"], 2), _num(q["p"])]
            pooled["resolved"].update({(c, t): v for t, v in solved.items()})
            lines.append(f"| `{c}` | {q['n']} | {q['n_resolved']} | " + " | ".join(cells) + " |")
        if len(linked) > 1:
            cells = []
            for key in ("line_recall", "file_recall"):
                q = quality_vs_success(pooled[key], pooled["resolved"], n_perm=args.n_boot, seed=args.seed)
                cells += [_num(q["mean_resolved"]), _num(q["mean_unresolved"]), _num(q["r"], 2), _num(q["p"])]
            lines.append(f"| all of the above | {q['n']} | {q['n_resolved']} | " + " | ".join(cells) + " |")
            lines += ["", "The last row pools the conditions, so each task counts once per condition; its p treats those as independent."]

    text = "\n".join(lines) + "\n"
    if args.figure:
        args.figure.parent.mkdir(parents=True, exist_ok=True)
        args.figure.write_text(frontier_svg(stats, len(expected)))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
