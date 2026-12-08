"""W7 (T13): project billed GCP VM hours and USD for Stage 2 from Gate G3 pilot records."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Sequence

from cvc.cost import RunRecord, billed_usd, extrapolate, load_records


def pilot_summary(records: Sequence[RunRecord], ratio_30b: float = 1.0) -> dict[str, object]:
    """Reproduce exact pilot billed VM hours and mean billed VM hours per clean run."""
    if not records:
        raise ValueError("pilot records list is empty")
    if ratio_30b <= 0:
        raise ValueError("ratio_30b must be positive")

    scored = [r for r in records if not r.is_infra_failure]
    if not scored:
        raise ValueError("no non-infrastructure-failure records in pilot")

    pilot_clean_vm_s = sum(r.wall_s + r.setup_s for r in scored)
    pilot_billed_vm_s = sum(r.wall_s + r.setup_s for r in records)

    by_solver: dict[str, list[float]] = defaultdict(list)
    for r in scored:
        by_solver[r.solver].append((r.wall_s + r.setup_s) / 3600.0)

    vm_h_per_run = {s: sum(hs) / len(hs) for s, hs in by_solver.items()}
    if "30b" not in vm_h_per_run and "4b" in vm_h_per_run:
        vm_h_per_run["30b"] = vm_h_per_run["4b"] * ratio_30b

    return {
        "pilot_tasks": len(scored),
        "infra_reruns": len(records) - len(scored),
        "pilot_clean_vm_h": pilot_clean_vm_s / 3600.0,
        "pilot_billed_vm_h": pilot_billed_vm_s / 3600.0,
        "vm_h_per_run": vm_h_per_run,
    }


def project_stage2(
    records: Sequence[RunRecord],
    price_per_h: float,
    remaining_credit_usd: float,
    n_tasks: int = 50,
    n_conditions_4b: int = 5,
    n_conditions_30b: int = 1,
    ratio_30b: float = 1.0,
    max_credit_fraction: float = 0.80,
) -> dict[str, object]:
    """Project billed GCP VM hours and USD for Stage 2 against the 80% Gate G3 credit cap."""
    if remaining_credit_usd <= 0:
        raise ValueError("remaining_credit_usd must be positive")
    if not (0.0 < max_credit_fraction <= 1.0):
        raise ValueError("max_credit_fraction must be in (0, 1]")

    base = pilot_summary(records, ratio_30b=ratio_30b)
    vm_h_per_run: dict[str, float] = base["vm_h_per_run"]  # type: ignore[assignment]
    pilot_billed_vm_h: float = base["pilot_billed_vm_h"]  # type: ignore[assignment]
    pilot_billed_usd = billed_usd(pilot_billed_vm_h * 3600.0, price_per_h)

    n_conditions = {"4b": n_conditions_4b, "30b": n_conditions_30b}
    projected_vm_h, projected_usd = extrapolate(
        vm_h_per_run, n_tasks=n_tasks, n_conditions=n_conditions, price_per_h=price_per_h
    )
    budget_limit_usd = remaining_credit_usd * max_credit_fraction

    alternatives: dict[str, dict[str, float]] = {}
    if "4b" in vm_h_per_run and "30b" in vm_h_per_run:
        full_vm_h, full_usd = extrapolate(
            vm_h_per_run, n_tasks=n_tasks, n_conditions={"4b": 6, "30b": 2}, price_per_h=price_per_h
        )
        reduced_30b_h = (
            vm_h_per_run["4b"] * n_tasks * n_conditions_4b
            + vm_h_per_run["30b"] * min(15, n_tasks)
        )
        alternatives["full_6x4b_2x30b"] = {"vm_h": full_vm_h, "usd": full_usd}
        alternatives["reduced_5x4b_15x30b"] = {"vm_h": reduced_30b_h, "usd": reduced_30b_h * price_per_h}

    return {
        **base,
        "price_per_h": price_per_h,
        "pilot_billed_usd": pilot_billed_usd,
        "n_tasks": n_tasks,
        "n_conditions": n_conditions,
        "projected_vm_h": projected_vm_h,
        "projected_usd": projected_usd,
        "remaining_credit_usd": remaining_credit_usd,
        "budget_limit_usd": budget_limit_usd,
        "credit_fraction_used": projected_usd / remaining_credit_usd,
        "passes_g3": projected_usd <= budget_limit_usd + 1e-9,
        "alternatives": alternatives,
    }


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Project Stage 2 billed GCP VM hours and USD from Gate G3 records.")
    p.add_argument("--records", type=Path, required=True, help="Path to pilot RunRecord JSONL file")
    p.add_argument("--price-per-h", type=float, required=True, help="GCP CPU VM hourly price in USD (e.g. 0.388)")
    p.add_argument("--credit-usd", type=float, required=True, help="Remaining GCP credit across accounts in USD")
    p.add_argument("--n-tasks", type=int, default=50, help="Stage 2 task count (default: 50)")
    p.add_argument("--conditions-4b", type=int, default=5, help="4B conditions (default: 5; 6 with bm25)")
    p.add_argument("--conditions-30b", type=int, default=1, help="30B conditions (default: 1; 2 with best bundle)")
    p.add_argument(
        "--ratio-30b",
        type=float,
        default=1.0,
        help="Projected 30B / 4B VM wall-time ratio when 30B is not in pilot (default: 1.0 conservative)",
    )
    p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    records = load_records(args.records)
    summary = project_stage2(
        records,
        price_per_h=args.price_per_h,
        remaining_credit_usd=args.credit_usd,
        n_tasks=args.n_tasks,
        n_conditions_4b=args.conditions_4b,
        n_conditions_30b=args.conditions_30b,
        ratio_30b=args.ratio_30b,
    )
    if args.as_json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        status = "PASS" if summary["passes_g3"] else "FAIL"
        print(
            f"Gate G3 Budget Check: {status}\n"
            f"  Pilot billed: {summary['pilot_billed_vm_h']:.3f} VM-h "
            f"(${summary['pilot_billed_usd']:.2f}, {summary['pilot_tasks']} clean + {summary['infra_reruns']} infra reruns)\n"
            f"  Projected Stage 2: {summary['projected_vm_h']:.2f} VM-h "
            f"(${summary['projected_usd']:.2f} / limit ${summary['budget_limit_usd']:.2f}, "
            f"{summary['credit_fraction_used'] * 100:.1f}% of credit)"
        )
    return 0 if summary["passes_g3"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
