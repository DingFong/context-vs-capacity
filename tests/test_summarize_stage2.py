"""scripts/summarize_stage2.py: one memory-time definition, the decision-0012 Holm family, loud input checks."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from cvc.cost import RunRecord, record_to_json

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "summarize_stage2.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("summarize_stage2", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rec(iid, condition, resolved, retrieval=0.0, status="ok", in_tokens=100, out_tokens=10):
    return RunRecord(
        instance_id=iid, solver="4b", condition=condition, resolved=resolved, status=status,
        gpu_s=10.0, wall_s=30.0, setup_s=1.0, in_tokens=in_tokens, out_tokens=out_tokens, steps=5,
        peak_mem_gb=10.0, retrieval_gpu_s=retrieval, tool_time_s=12.0,
    )


def _tables(text):
    """Each Markdown table of `text` as {condition: {column header: cell}}."""
    out = []
    for block in text.split("\n\n"):
        lines = [ln for ln in block.splitlines() if ln.startswith("|")]
        if len(lines) < 3:
            continue
        head = [c.strip() for c in lines[0].strip("|").split("|")]
        rows = {}
        for line in lines[2:]:
            cells = [c.strip() for c in line.strip("|").split("|")]
            rows[cells[0].strip("`")] = dict(zip(head, cells, strict=True))
        out.append(rows)
    return out


def _write_inputs(tmp_path, records, tasks):
    runs = tmp_path / "runs"
    for r in records:
        d = runs / r.condition / f"{r.instance_id}.4b.x"
        d.mkdir(parents=True)
        (d / "exit-code").write_text("0\n")
        (d / "record.jsonl").write_text(json.dumps(record_to_json(r)) + "\n")
    subset = tmp_path / "subset.jsonl"
    subset.write_text("".join(json.dumps({"instance_id": f"cb-{t}", "original_inst_id": t}) + "\n" for t in tasks))
    cost = tmp_path / "cost.jsonl"
    cost.write_text("".join(json.dumps({"instance_id": f"cb-{t}", "gpu_s": 70.0}) + "\n" for t in tasks))
    return ["--runs", str(runs), "--solver", "4b", "--subset", str(subset), "--n-boot", "50"], cost


def test_paired_memory_time_uses_the_table_definition():
    # Decision 0012, P0 item 4: memory-time = footprint x solver GPU-seconds. Retrieval GPU-seconds
    # count in the GPU-s column only, so equal solver time and footprint must give a difference of 0.
    tasks = ["t1", "t2", "t3"]
    recs = [_rec(t, "tool", t == "t1") for t in tasks]
    recs += [_rec(t, "semantic", t == "t1", retrieval=70.0) for t in tasks]
    summary, paired = _tables(_load_module().render(recs, baseline="tool", n_boot=200, seed=0))
    assert summary["semantic"]["GB·s per resolved"] == summary["tool"]["GB·s per resolved"] == "300"
    assert paired["semantic"]["GB·s per resolved, difference (95% interval)"].startswith("0 (")
    assert paired["semantic"]["GPU-s per resolved, difference (95% interval)"].startswith("210.0 (")


def test_summary_shows_wall_memory_time_and_the_time_split():
    # Decision 0012 item 4 (second form) and decision 0017 (solver GPU / VM tool / other time).
    recs = [_rec(t, "tool", t == "t1") for t in ("t1", "t2")]
    (summary,) = _tables(_load_module().render(recs, baseline="tool", n_boot=10, seed=0))
    assert summary["tool"]["GB·s (wall) per resolved"] == "600"  # 2 tasks x 10 GB x 30 s / 1 resolved
    assert summary["tool"]["Tool s"] == "12.0"
    assert summary["tool"]["Other s"] == "8.0"  # 30 wall - 10 solver GPU - 12 tool


def test_holm_covers_only_the_bundle_conditions_of_decision_0012():
    tasks = ["t1", "t2", "t3", "t4", "t5"]
    recs = [_rec(t, "tool", t != "t5") for t in tasks]
    recs += [_rec(t, "codescout", False) for t in tasks]
    recs += [_rec(t, "oracle-loc", t != "t5") for t in tasks]
    _, paired = _tables(_load_module().render(recs, baseline="tool", n_boot=50, seed=0))
    assert paired["codescout"]["McNemar p"] == "0.125"  # 0 against 4 discordant tasks
    assert paired["codescout"]["Holm p"] == "0.125"  # the only family member present
    assert paired["oracle-loc"]["Holm p"] == "—"  # not a bundle condition: descriptive only


def test_main_refuses_a_retrieval_cost_for_a_condition_without_runs(tmp_path):
    tasks = ["t1", "t2"]
    args, cost = _write_inputs(tmp_path, [_rec(t, "tool", True) for t in tasks], tasks)
    with pytest.raises(ValueError, match="semantc"):
        _load_module().main([*args, "--retrieval-cost", f"semantc={cost}"])


def test_main_refuses_a_retimed_condition_without_its_cost_file(tmp_path):
    # Stage 1 bundles carry 0.0 (semantic) or a batch average (codescout); decision 0017 wants the re-timing.
    tasks = ["t1", "t2"]
    recs = [_rec(t, c, True) for t in tasks for c in ("tool", "semantic")]
    args, _ = _write_inputs(tmp_path, recs, tasks)
    with pytest.raises(ValueError, match="semantic"):
        _load_module().main(args)


def test_main_refuses_tasks_outside_the_subset(tmp_path):
    args, _ = _write_inputs(tmp_path, [_rec(t, "tool", True) for t in ("t1", "zz")], ["t1", "t2"])
    with pytest.raises(ValueError, match="zz"):
        _load_module().main(args)


def test_incomplete_conditions_are_named_and_fail_with_require_complete(tmp_path, capsys):
    tasks = ["t1", "t2", "t3"]
    recs = [_rec(t, "tool", True) for t in tasks]
    recs += [_rec("t1", "oracle", True), _rec("t2", "oracle", False, status="infra_error")]
    args, _ = _write_inputs(tmp_path, recs, tasks)
    mod = _load_module()

    assert mod.main(args) == 0
    text = capsys.readouterr().out
    summary = _tables(text)[0]
    assert summary["tool"]["Tasks"] == "3 of 3"
    assert summary["oracle"]["Tasks"] == "1 of 3"
    assert "`oracle` has no scored run for 2 of 3 tasks: t2, t3" in text
    assert "`oracle` excludes 1 run as an infrastructure error: t2" in text

    assert mod.main([*args, "--require-complete"]) == 1


def test_runs_without_saved_token_usage_are_named(tmp_path, capsys):
    tasks = ["t1", "t2"]
    recs = [_rec("t1", "tool", True), _rec("t2", "tool", True, in_tokens=0, out_tokens=0)]
    args, _ = _write_inputs(tmp_path, recs, tasks)
    assert _load_module().main(args) == 0
    assert "`tool` has 1 run with no token usage" in capsys.readouterr().out


def _write_report(tmp_path, rec, resolved):
    d = tmp_path / "runs" / rec.condition / f"{rec.instance_id}.4b.x" / "logs/run_evaluation/stage2-x/4b" / rec.instance_id
    d.mkdir(parents=True)
    (d / "report.json").write_text(json.dumps({rec.instance_id: {"patch_exists": True, "resolved": resolved}}))


def test_main_refuses_a_record_that_contradicts_its_evaluation_report(tmp_path):
    # The headline number is the `resolved` flag of record.jsonl; the scorer's own report.json in the
    # attempt folder is the independent copy. A flipped flag must not reach the table.
    recs = [_rec("t1", "tool", True), _rec("t2", "tool", True)]
    args, _ = _write_inputs(tmp_path, recs, ["t1", "t2"])
    _write_report(tmp_path, recs[0], True)
    _write_report(tmp_path, recs[1], False)
    with pytest.raises(ValueError, match=r"t2.*report\.json"):
        _load_module().main(args)


def test_resolved_runs_without_a_saved_report_are_named(tmp_path, capsys):
    recs = [_rec("t1", "tool", True), _rec("t2", "tool", True), _rec("t3", "tool", False)]
    args, _ = _write_inputs(tmp_path, recs, ["t1", "t2", "t3"])
    _write_report(tmp_path, recs[0], True)
    assert _load_module().main(args) == 0
    assert "`tool` counts 1 run as resolved with no evaluation report in its folder: t2" in capsys.readouterr().out
