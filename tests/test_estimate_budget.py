"""Tests for W7: scripts/estimate_budget.py pilot billing reproduction and Stage 2 projection."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from cvc.cost import RunRecord, write_records

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "estimate_budget.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("estimate_budget", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pilot_records() -> list[RunRecord]:
    # 10 clean 4B pilot runs: each wall_s=300, setup_s=60 -> 360 s = 0.10 VM-h per run -> 1.00 VM-h total.
    recs = [
        RunRecord(
            instance_id=f"task-{i}",
            solver="4b",
            condition="tool" if i < 5 else "oracle",
            resolved=(i % 3 == 0),
            status="ok",
            gpu_s=90.0,
            wall_s=300.0,
            setup_s=60.0,
            in_tokens=10000,
            out_tokens=1000,
            steps=15,
            peak_mem_gb=16.61,
        )
        for i in range(10)
    ]
    # Plus 1 infra_error rerun (0.05 VM-h billed, excluded from per-clean-run mean).
    recs.append(
        RunRecord(
            instance_id="task-0",
            solver="4b",
            condition="tool",
            resolved=None,
            status="infra_error",
            gpu_s=0.0,
            wall_s=120.0,
            setup_s=60.0,
            in_tokens=0,
            out_tokens=0,
            steps=0,
            peak_mem_gb=7.61,
        )
    )
    return recs


def test_reproduces_pilot_billed_hours_and_projects_stage2() -> None:
    mod = _load_module()
    records = _pilot_records()
    result = mod.project_stage2(
        records,
        price_per_h=0.40,
        remaining_credit_usd=200.0,
        n_tasks=50,
        n_conditions_4b=5,
        n_conditions_30b=1,
        ratio_30b=1.0,
    )
    # 10 clean runs * 0.10 h = 1.00 h; with 1 infra rerun (+0.05 h) = 1.05 h.
    assert result["pilot_clean_vm_h"] == pytest.approx(1.0)
    assert result["pilot_billed_vm_h"] == pytest.approx(1.05)
    assert result["pilot_billed_usd"] == pytest.approx(0.42)
    assert result["infra_reruns"] == 1
    assert result["vm_h_per_run"]["4b"] == pytest.approx(0.10)
    assert result["vm_h_per_run"]["30b"] == pytest.approx(0.10)
    # 50 * (5 + 1) * 0.10 h = 30.0 VM-h; at $0.40/h = $12.00 <= 80% of $200 ($160).
    assert result["projected_vm_h"] == pytest.approx(30.0)
    assert result["projected_usd"] == pytest.approx(12.0)
    assert result["budget_limit_usd"] == pytest.approx(160.0)
    assert result["passes_g3"] is True


def test_cli_fails_when_projection_exceeds_80_percent_credit(tmp_path: Path, capsys) -> None:
    mod = _load_module()
    records_path = tmp_path / "pilot.jsonl"
    write_records(records_path, _pilot_records())

    # 30 VM-h * $1.00/h = $30.00 > 80% of $30 ($24.00) -> exit code 1.
    rc = mod.main(
        [
            "--records",
            str(records_path),
            "--price-per-h",
            "1.0",
            "--credit-usd",
            "30.0",
            "--json",
        ]
    )
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["passes_g3"] is False
    assert payload["projected_usd"] == pytest.approx(30.0)
