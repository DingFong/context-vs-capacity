"""Stage 2 summary: accepted attempts, re-timed retrieval cost, paired tests (decision 0012)."""

import json
import math

import pytest

from cvc.cost import RunRecord, record_to_json
from cvc.stage2_summary import (
    apply_retrieval_cost,
    bootstrap_cost_per_resolved_diff,
    holm,
    load_accepted,
    mcnemar_exact,
    summarize,
)


def _rec(iid, condition, resolved, gpu_s, retrieval=0.0, status="ok"):
    return RunRecord(
        instance_id=iid, solver="4b", condition=condition, resolved=resolved, status=status,
        gpu_s=gpu_s, wall_s=gpu_s * 3, setup_s=1.0, in_tokens=100, out_tokens=10, steps=5,
        peak_mem_gb=10.0, retrieval_gpu_s=retrieval,
    )


def _attempt(root, condition, name, rec, exit_code):
    d = root / condition / name
    d.mkdir(parents=True)
    (d / "exit-code").write_text(f"{exit_code}\n")
    if rec is not None:
        (d / "record.jsonl").write_text(json.dumps(record_to_json(rec)) + "\n")


def test_load_accepted_takes_only_attempts_with_exit_code_zero(tmp_path):
    _attempt(tmp_path, "tool", "t1.4b.aaa", _rec("t1", "tool", False, 9.0, status="infra_error"), 2)
    _attempt(tmp_path, "tool", "t1.4b.bbb", _rec("t1", "tool", True, 10.0), 0)
    _attempt(tmp_path, "tool", "t2.4b.ccc", None, 124)
    recs = load_accepted(tmp_path, solver="4b")
    assert [(r.instance_id, r.gpu_s) for r in recs] == [("t1", 10.0)]


def test_load_accepted_refuses_two_accepted_attempts_of_one_run(tmp_path):
    _attempt(tmp_path, "tool", "t1.4b.aaa", _rec("t1", "tool", True, 10.0), 0)
    _attempt(tmp_path, "tool", "t1.4b.bbb", _rec("t1", "tool", False, 11.0), 0)
    with pytest.raises(ValueError, match="two accepted attempts"):
        load_accepted(tmp_path, solver="4b")


def test_apply_retrieval_cost_replaces_the_stage1_value_and_needs_every_task():
    recs = [_rec("t1", "codescout", True, 10.0, retrieval=14.75), _rec("t1", "tool", True, 10.0)]
    out = apply_retrieval_cost(recs, {"codescout": {"t1": 8.0}})
    assert [(r.condition, r.retrieval_gpu_s) for r in out] == [("codescout", 8.0), ("tool", 0.0)]
    assert recs[0].retrieval_gpu_s == 14.75  # input is not changed
    with pytest.raises(KeyError, match="re-timed cost.*codescout.*t1"):
        apply_retrieval_cost(recs, {"codescout": {"other": 8.0}})


def test_summarize_cost_per_resolved_counts_all_tasks_cost():
    recs = [
        _rec("t1", "codescout", True, 10.0, retrieval=8.0),
        _rec("t2", "codescout", False, 30.0, retrieval=8.0),
    ]
    row = summarize(recs)["codescout"]
    assert row["n_tasks"] == 2 and row["n_resolved"] == 1
    assert row["gpu_s_per_resolved_task"] == pytest.approx(56.0)  # (10+8+30+8) / 1


def test_mcnemar_exact_matches_hand_calculation():
    # 6 discordant pairs, 1 against 5: 2 * (C(6,0) + C(6,1)) / 2**6 = 14/64
    assert mcnemar_exact(1, 5) == pytest.approx(14 / 64)
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(3, 3) == 1.0


def test_holm_adjusts_in_original_order():
    # sorted: 0.01*3 = 0.03, 0.03*2 = 0.06, 0.04*1 = 0.04 -> raised to 0.06
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_bootstrap_diff_is_paired_on_shared_tasks_and_zero_for_identical_conditions():
    tool = [_rec(f"t{i}", "tool", i % 2 == 0, 10.0 + i) for i in range(10)]
    same = [_rec(f"t{i}", "codescout", i % 2 == 0, 10.0 + i) for i in range(10)] + [
        _rec("only-here", "codescout", True, 1.0)
    ]
    out = bootstrap_cost_per_resolved_diff(same, tool, n_boot=200, seed=0)
    assert out["n_paired"] == 10
    assert out["diff"] == 0.0 and out["ci_low"] == 0.0 and out["ci_high"] == 0.0


def test_bootstrap_diff_point_estimate_and_undefined_resamples():
    tool = [_rec("t1", "tool", True, 10.0), _rec("t2", "tool", False, 30.0)]
    cs = [_rec("t1", "codescout", True, 5.0), _rec("t2", "codescout", True, 5.0)]
    out = bootstrap_cost_per_resolved_diff(cs, tool, n_boot=400, seed=1)
    assert out["diff"] == pytest.approx(5.0 - 40.0)  # 10/2 - 40/1
    # A resample of (t2, t2) leaves `tool` with no resolved task: its cost is infinite.
    assert 0 < out["frac_b_unresolved"] < 1
    assert out["ci_low"] == -math.inf
