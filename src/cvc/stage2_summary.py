"""Stage 2 summary table and the paired comparisons fixed in decision 0012.

Input is the run tree that `infra/gcp/stage2-grid/grid.sh` writes:
`<root>/<condition>/<instance>.<solver>.<id>/{exit-code,record.jsonl}`. An attempt counts when its
exit code is 0; failed attempts (infrastructure errors, time limit) stay on disk and are ignored.
"""

from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from cvc.cost import RunRecord, aggregate, load_records

# Decision 0017: these conditions' retrieval GPU-seconds come from the L40S re-timing files.
RETIMED = ("bm25", "codescout", "semantic")

def accepted_attempts(root: Path, solver: str) -> list[tuple[Path, RunRecord]]:
    """(attempt folder, record) per (condition, instance) for `solver`, from attempts with exit code 0."""
    seen: dict[tuple[str, str], Path] = {}
    out: list[tuple[Path, RunRecord]] = []
    for code in sorted(Path(root).glob(f"*/*.{solver}.*/exit-code")):
        if code.read_text().strip() != "0":
            continue
        (rec,) = load_records(code.parent / "record.jsonl")
        key = (rec.condition, rec.instance_id)
        if key in seen:
            raise ValueError(f"two accepted attempts for {key}: {seen[key]} and {code.parent}")
        seen[key] = code.parent
        out.append((code.parent, rec))
    return out


def load_accepted(root: Path, solver: str) -> list[RunRecord]:
    """One record per (condition, instance) for `solver`, from attempts with exit code 0."""
    return [rec for _, rec in accepted_attempts(root, solver)]


def check_scores(root: Path, solver: str) -> list[tuple[str, str]]:
    """Compare each accepted record's `resolved` with the scorer's report.json in its attempt folder.

    Raises when a report disagrees with the record. Returns the (condition, instance) pairs recorded
    as resolved with no report in the folder (an unresolved run with no patch has no report).
    """
    unreported = []
    for folder, rec in accepted_attempts(root, solver):
        reports = sorted(folder.glob(f"logs/run_evaluation/*/*/{rec.instance_id}/report.json"))
        for report in reports:
            scored = json.loads(report.read_text())[rec.instance_id]["resolved"]
            if scored is not rec.resolved:
                raise ValueError(f"{folder / 'record.jsonl'} says resolved={rec.resolved} but {report} says {scored}")
        if rec.resolved and not reports:
            unreported.append((rec.condition, rec.instance_id))
    return unreported


def read_retrieval_cost(path: Path, subset: Path) -> dict[str, float]:
    """Per-task retrieval GPU-seconds from a re-timing file, keyed by the SWE-bench id `subset` maps to."""
    to_swe = {}
    for line in subset.read_text().splitlines():
        row = json.loads(line)
        to_swe[row["instance_id"]] = row["original_inst_id"]
    cost = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        cost[to_swe.get(row["instance_id"], row["instance_id"])] = float(row["gpu_s"])
    return cost


def apply_retrieval_cost(
    records: Sequence[RunRecord], cost: Mapping[str, Mapping[str, float]]
) -> list[RunRecord]:
    """Replace `retrieval_gpu_s` with the re-timed value (decision 0017) for the conditions in `cost`."""
    out = []
    for r in records:
        if r.condition in cost:
            if r.instance_id not in cost[r.condition]:
                raise KeyError(f"the re-timed cost file for {r.condition} has no row for {r.instance_id}")
            r = replace(r, retrieval_gpu_s=float(cost[r.condition][r.instance_id]))
        out.append(r)
    return out


def summarize(records: Sequence[RunRecord]) -> dict[str, dict[str, object]]:
    """Per condition: `cvc.cost.aggregate` plus mean tokens and steps."""
    by: dict[str, list[RunRecord]] = defaultdict(list)
    for r in records:
        by[r.condition].append(r)
    table = {}
    for condition, recs in by.items():
        row = aggregate(recs)
        scored = [r for r in recs if not r.is_infra_failure]
        n = len(scored)
        for name in ("in_tokens", "out_tokens", "steps", "bundle_tokens", "retrieval_gpu_s"):
            row[f"mean_{name}"] = sum(getattr(r, name) for r in scored) / n if n else 0.0
        row["status_counts"] = {s: sum(r.status == s for r in scored) for s in sorted({r.status for r in scored})}
        table[condition] = row
    return table


def _paired(a: Sequence[RunRecord], b: Sequence[RunRecord]) -> list[tuple[RunRecord, RunRecord]]:
    bi = {r.instance_id: r for r in b if not r.is_infra_failure}
    return [(r, bi[r.instance_id]) for r in a if not r.is_infra_failure and r.instance_id in bi]


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the two discordant counts."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2**n
    return min(1.0, 2 * tail)


def mcnemar(a: Sequence[RunRecord], b: Sequence[RunRecord]) -> dict[str, float | int]:
    """Resolve rate of condition `a` against `b` on the tasks both have."""
    pairs = _paired(a, b)
    only_a = sum(x.resolved is True and y.resolved is not True for x, y in pairs)
    only_b = sum(y.resolved is True and x.resolved is not True for x, y in pairs)
    return {"n_paired": len(pairs), "only_a": only_a, "only_b": only_b, "p": mcnemar_exact(only_a, only_b)}


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm-adjusted p-values, in the order given."""
    m = len(pvalues)
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(sorted(range(m), key=lambda i: pvalues[i])):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def _cost_per_resolved(recs: Sequence[RunRecord], value) -> float:
    k = sum(r.resolved is True for r in recs)
    return sum(value(r) for r in recs) / k if k else math.inf


def bootstrap_cost_per_resolved_diff(
    a: Sequence[RunRecord],
    b: Sequence[RunRecord],
    *,
    value=lambda r: r.total_gpu_s,
    n_boot: int = 10000,
    seed: int = 0,
) -> dict[str, float | int]:
    """Cost per resolved task of `a` minus `b`, with a paired bootstrap 95% interval over tasks.

    A resample in which a condition resolves nothing has infinite cost for it. Such resamples stay
    in the distribution as +inf or -inf; those where both are infinite are dropped and counted.
    """
    pairs = _paired(a, b)
    rng = random.Random(seed)
    diffs: list[float] = []
    a_inf = b_inf = both = 0
    for _ in range(n_boot):
        sample = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        ca = _cost_per_resolved([x for x, _ in sample], value)
        cb = _cost_per_resolved([y for _, y in sample], value)
        a_inf += ca == math.inf
        b_inf += cb == math.inf
        if ca == math.inf and cb == math.inf:
            both += 1
            continue
        diffs.append(ca - cb)
    diffs.sort()

    def pct(q: float) -> float:
        return diffs[min(len(diffs) - 1, max(0, math.ceil(q * len(diffs)) - 1))] if diffs else math.nan

    ca = _cost_per_resolved([x for x, _ in pairs], value)
    cb = _cost_per_resolved([y for _, y in pairs], value)
    return {
        "n_paired": len(pairs),
        "cost_a": ca,
        "cost_b": cb,
        "diff": ca - cb if not (ca == math.inf and cb == math.inf) else math.nan,
        "ci_low": pct(0.025),
        "ci_high": pct(0.975),
        "frac_a_unresolved": a_inf / n_boot,
        "frac_b_unresolved": b_inf / n_boot,
        "frac_both_unresolved": both / n_boot,
    }
