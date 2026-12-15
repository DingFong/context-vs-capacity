"""The spec's questions, computed from Stage 2 records.

Q1: which (solver, context method) configurations are on the cost-vs-success frontier.
Q2: `gap_closed(m) = (R(4B, m) - R(4B, tool)) / (R(30B, tool) - R(4B, tool))`.
Secondary: does Stage 1 context quality go with Stage 2 success on the same task.
"""

from __future__ import annotations

import math
import random
from collections.abc import Hashable, Mapping, Sequence

from cvc.cost import RunRecord


def pareto_frontier(points: Mapping[str, tuple[float, float]]) -> set[str]:
    """Names of the (cost, success rate) points that no other point beats.

    A point is beaten when another one costs no more and succeeds no less, and is better on one of the two.
    """
    return {
        name
        for name, (cost, rate) in points.items()
        if not any(
            c <= cost and r >= rate and (c < cost or r > rate) for other, (c, r) in points.items() if other != name
        )
    }


def _percentile(ordered: Sequence[float], q: float) -> float:
    return ordered[min(len(ordered) - 1, max(0, math.ceil(q * len(ordered)) - 1))]


def gap_closed(
    method: Sequence[RunRecord],
    tool: Sequence[RunRecord],
    big_tool: Sequence[RunRecord] | None = None,
    *,
    reference_rate: float | None = None,
    n_boot: int = 10000,
    seed: int = 0,
) -> dict[str, object]:
    """Spec Q2 for one small-solver condition, on the tasks that all the runs given share.

    The large solver's `tool` rate comes from `big_tool` (our runs, resampled with the others) or
    from `reference_rate` (a published number, held fixed). The value is None when that rate is not
    above the small solver's `tool` rate; resamples where this happens are dropped and counted.
    """
    if (big_tool is None) == (reference_rate is None):
        raise ValueError("give one of big_tool and reference_rate")
    groups = [method, tool] if big_tool is None else [method, tool, big_tool]
    solved = [{r.instance_id: r.resolved is True for r in recs if not r.is_infra_failure} for recs in groups]
    tasks = sorted(set.intersection(*(set(s) for s in solved)))
    if not tasks:
        raise ValueError("the runs share no task")

    def rates(sample: Sequence[str]) -> list[float]:
        found = [sum(s[t] for t in sample) / len(sample) for s in solved]
        return found if big_tool is not None else [*found, float(reference_rate)]

    def value(sample: Sequence[str]) -> float | None:
        m, t, top = rates(sample)
        return (m - t) / (top - t) if top > t else None

    point = value(tasks)
    rng = random.Random(seed)
    draws = [value(rng.choices(tasks, k=len(tasks))) for _ in range(n_boot)]
    valid = sorted(d for d in draws if d is not None)
    m, t, top = rates(tasks)
    return {
        "n": len(tasks),
        "rate_method": m,
        "rate_tool": t,
        "rate_big_tool": top,
        "gap_closed": point,
        "interval": (_percentile(valid, 0.025), _percentile(valid, 0.975)) if point is not None and valid else None,
        "undefined_resamples": n_boot - len(valid),
    }


def _pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True)) / math.sqrt(sxx * syy)


def quality_vs_success(
    quality: Mapping[Hashable, float], resolved: Mapping[Hashable, bool], *, n_perm: int = 10000, seed: int = 0
) -> dict[str, object]:
    """Stage 1 quality of the tasks a condition resolved against those it did not.

    `r` is the Pearson correlation of the quality with resolved (0 or 1); `p` is two-sided, from
    `n_perm` random reassignments of which tasks are resolved. Both are None when every task has the
    same outcome or the same quality.
    """
    tasks = sorted(set(quality) & set(resolved), key=str)
    x = [float(quality[t]) for t in tasks]
    y = [1.0 if resolved[t] else 0.0 for t in tasks]
    yes = [a for a, b in zip(x, y, strict=True) if b]
    no = [a for a, b in zip(x, y, strict=True) if not b]
    r = _pearson(x, y) if tasks else None
    p = None
    if r is not None:
        rng = random.Random(seed)
        shuffled = list(y)
        as_extreme = 0
        for _ in range(n_perm):
            rng.shuffle(shuffled)
            as_extreme += abs(_pearson(x, shuffled) or 0.0) >= abs(r) - 1e-12
        p = (as_extreme + 1) / (n_perm + 1)
    return {
        "n": len(tasks),
        "n_resolved": len(yes),
        "mean_resolved": sum(yes) / len(yes) if yes else None,
        "mean_unresolved": sum(no) / len(no) if no else None,
        "r": r,
        "p": p,
    }
