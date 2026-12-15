"""The spec's questions from the Stage 2 records: cost-vs-success frontier (Q1), gap closed (Q2),
and whether Stage 1 quality goes with Stage 2 success on the same task (secondary analysis)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from cvc.cost import RunRecord, record_to_json
from cvc.stage2_questions import (
    _percentile,
    gap_closed,
    pareto_frontier,
    quality_vs_success,
)

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "stage2_questions.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("stage2_questions_script", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BUNDLE_TOKENS = 700


def _rec(iid, condition, resolved, solver="4b", gpu_s=10.0):
    return RunRecord(
        instance_id=iid, solver=solver, condition=condition, resolved=resolved, status="ok",
        gpu_s=gpu_s, wall_s=3 * gpu_s, setup_s=1.0, in_tokens=100, out_tokens=10, steps=5,
        peak_mem_gb=10.0, retrieval_gpu_s=0.0, tool_time_s=12.0,
        bundle_tokens=0 if condition == "tool" else BUNDLE_TOKENS,
    )


def test_frontier_keeps_points_no_other_point_beats():
    points = {"cheap-weak": (10.0, 0.10), "dear-strong": (100.0, 0.40), "dear-weak": (100.0, 0.10), "middle": (50.0, 0.05)}
    assert pareto_frontier(points) == {"cheap-weak", "dear-strong"}
    # Two points with the same cost and rate are both kept; neither beats the other.
    assert pareto_frontier({"a": (10.0, 0.2), "b": (10.0, 0.2)}) == {"a", "b"}


def test_gap_closed_follows_the_spec_formula_on_shared_tasks():
    tasks = [f"t{i}" for i in range(10)]
    tool = [_rec(t, "tool", i < 1) for i, t in enumerate(tasks)]          # 10%
    method = [_rec(t, "codescout", i < 2) for i, t in enumerate(tasks)]     # 20%
    big = [_rec(t, "tool", i < 5, solver="30b") for i, t in enumerate(tasks)]  # 50%
    out = gap_closed(method, tool, big, n_boot=200, seed=0)
    assert out["n"] == 10
    assert out["gap_closed"] == pytest.approx((0.2 - 0.1) / (0.5 - 0.1))
    lo, hi = out["interval"]
    assert lo <= out["gap_closed"] <= hi
    # A 30B run on fewer tasks restricts all three rates to those tasks: t0..t4 give 1/5, 2/5, 5/5.
    assert gap_closed(method, tool, big[:5], n_boot=50, seed=0)["gap_closed"] == pytest.approx((0.4 - 0.2) / (1.0 - 0.2))
    assert gap_closed(method, tool, big[:5], n_boot=50, seed=0)["n"] == 5


def test_gap_closed_with_a_published_reference_rate():
    tasks = [f"t{i}" for i in range(10)]
    tool = [_rec(t, "tool", i < 1) for i, t in enumerate(tasks)]
    method = [_rec(t, "codescout", i < 2) for i, t in enumerate(tasks)]
    out = gap_closed(method, tool, reference_rate=0.452, n_boot=200, seed=0)
    assert out["gap_closed"] == pytest.approx(0.1 / 0.352)
    with pytest.raises(ValueError, match="one of"):
        gap_closed(method, tool, n_boot=10, seed=0)


def test_gap_closed_is_undefined_when_the_big_model_is_not_better():
    tasks = ["t1", "t2"]
    tool = [_rec("t1", "tool", True), _rec("t2", "tool", False)]
    out = gap_closed([_rec(t, "codescout", True) for t in tasks], tool, [_rec(t, "tool", t == "t1", solver="30b") for t in tasks], n_boot=20, seed=0)
    assert out["gap_closed"] is None and out["interval"] is None


def test_quality_vs_success_compares_resolved_and_unresolved_tasks():
    quality = {"t1": 1.0, "t2": 0.8, "t3": 0.2, "t4": 0.0}
    resolved = {"t1": True, "t2": True, "t3": False, "t4": False}
    out = quality_vs_success(quality, resolved, n_perm=2000, seed=0)
    assert out["n"] == 4 and out["n_resolved"] == 2
    assert out["mean_resolved"] == pytest.approx(0.9) and out["mean_unresolved"] == pytest.approx(0.1)
    assert out["r"] == pytest.approx(0.9701425, abs=1e-6)  # Pearson of (1, .8, .2, 0) with (1, 1, 0, 0)
    # Of the 6 ways to pick the 2 resolved tasks, the 2 most extreme give |r| this large: p = 1/3.
    assert out["p"] == pytest.approx(1 / 3, abs=0.05)
    flat = quality_vs_success(quality, dict.fromkeys(quality, False), n_perm=10, seed=0)
    assert flat["r"] is None and flat["p"] is None


def _write(tmp_path, records, tasks):
    runs = tmp_path / "runs"
    for r in records:
        d = runs / r.condition / f"{r.instance_id}.{r.solver}.x"
        d.mkdir(parents=True)
        (d / "exit-code").write_text("0\n")
        (d / "record.jsonl").write_text(json.dumps(record_to_json(r)) + "\n")
    subset = tmp_path / "subset.jsonl"
    subset.write_text("".join(json.dumps({"instance_id": f"cb-{t}", "original_inst_id": t}) + "\n" for t in tasks))
    # Two files on purpose: the bundle the solver received was scored in Stage 1 (its own `gpu_s`, 99 s here,
    # is not the cost to report), and the retrieval was timed again on the Stage 2 card (5 s, decision 0017).
    scores = tmp_path / "codescout.scores.jsonl"
    scores.write_text("".join(
        json.dumps({
            "instance_id": f"cb-{t}", "gpu_s": 99.0, "n_tokens": BUNDLE_TOKENS,
            "file": {"recall": 1.0 if i < 2 else 0.0}, "line": {"recall": 0.5 if i < 2 else 0.0},
        }) + "\n"
        for i, t in enumerate(tasks)
    ))
    cost = tmp_path / "codescout.retimed.jsonl"
    cost.write_text("".join(json.dumps({"instance_id": f"cb-{t}", "gpu_s": 5.0}) + "\n" for t in tasks))
    return ["--runs", str(runs), "--subset", str(subset), "--n-boot", "100"], scores, cost


def _tables(text):
    out = []
    for block in text.split("\n\n"):
        lines = [ln for ln in block.splitlines() if ln.startswith("|")]
        if len(lines) < 3:
            continue
        head = [c.strip() for c in lines[0].strip("|").split("|")]
        out.append({
            cells[0].replace("`", ""): dict(zip(head, cells, strict=True))
            for cells in ([c.strip() for c in ln.strip("|").split("|")] for ln in lines[2:])
        })
    return out


def test_script_prints_frontier_gap_closed_and_stage1_link(tmp_path, capsys):
    tasks = [f"t{i}" for i in range(10)]
    recs = [_rec(t, "tool", i < 1, gpu_s=100.0) for i, t in enumerate(tasks)]
    recs += [_rec(t, "codescout", i < 2, gpu_s=40.0) for i, t in enumerate(tasks)]
    recs += [_rec(t, "oracle", i < 4, gpu_s=20.0) for i, t in enumerate(tasks)]
    recs += [_rec(t, "tool", i < 5, solver="30b", gpu_s=300.0) for i, t in enumerate(tasks)]
    args, scores, cost = _write(tmp_path, recs, tasks)
    figure = tmp_path / "frontier.svg"
    args += ["--retrieval-cost", f"codescout={cost}", "--stage1-scores", f"codescout={scores}"]
    assert _load_module().main([*args, "--figure", str(figure)]) == 0
    frontier, gap, link = _tables(capsys.readouterr().out)
    # codescout costs 40 + 5 retrieval GPU-s per task (the re-timed 5 s, not the 99 s in the Stage 1 file)
    # and beats 4B tool on both axes; oracle is a reference row.
    assert frontier["4B codescout"]["GPU-s per task"] == "45.0"
    assert frontier["4B codescout"]["On the frontier (GPU-s)"] == "yes"
    assert frontier["4B tool"]["On the frontier (GPU-s)"] == "no"
    assert frontier["30B tool"]["On the frontier (GPU-s)"] == "yes"
    assert frontier["4B oracle"]["On the frontier (GPU-s)"] == "reference (uses gold context)"
    assert gap["codescout"]["Gap closed (95% interval)"].startswith("0.25 (")
    assert gap["oracle"]["Gap closed (95% interval)"].startswith("0.75 (")
    assert link["codescout"]["Line recall, resolved tasks"] == "0.500"
    assert link["codescout"]["Line recall, unresolved tasks"] == "0.000"
    assert figure.read_text().startswith("<svg") and "4B codescout" in figure.read_text()


def test_script_labels_the_published_rate_when_there_is_no_30b_run(tmp_path, capsys):
    tasks = [f"t{i}" for i in range(10)]
    recs = [_rec(t, "tool", i < 1) for i, t in enumerate(tasks)] + [_rec(t, "oracle", i < 2) for i, t in enumerate(tasks)]
    args, _, _ = _write(tmp_path, recs, tasks)
    with pytest.raises(ValueError, match="--published-30b-tool"):
        _load_module().main(args)
    assert _load_module().main([*args, "--published-30b-tool", "0.452"]) == 0
    text = capsys.readouterr().out
    assert "published" in text and "45.2%" in text
    assert _tables(text)[1]["oracle"]["Gap closed (95% interval)"].startswith("0.28 (")


def test_script_refuses_a_retimed_condition_without_its_cost_file(tmp_path):
    tasks = ["t1", "t2"]
    recs = [_rec(t, "tool", False) for t in tasks] + [_rec(t, "codescout", False) for t in tasks]
    args, scores, _ = _write(tmp_path, recs, tasks)
    # The Stage 1 scores carry a `gpu_s` too, but it is not the re-timed cost and must not stand in for it.
    with pytest.raises(ValueError, match=r"no --retrieval-cost file for \['codescout'\]"):
        _load_module().main([*args, "--published-30b-tool", "0.452", "--stage1-scores", f"codescout={scores}"])


def test_script_refuses_stage1_scores_of_a_bundle_the_solver_did_not_receive(tmp_path):
    tasks = ["t1", "t2"]
    recs = [_rec(t, "tool", False) for t in tasks] + [_rec(t, "codescout", False) for t in tasks]
    args, scores, cost = _write(tmp_path, recs, tasks)
    rows = [json.loads(line) for line in scores.read_text().splitlines()]
    rows[1]["n_tokens"] = BUNDLE_TOKENS + 1  # e.g. the scores of the re-timed retrieval, whose output differs
    scores.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(ValueError, match=r"t2.*701 tokens.*700"):
        _load_module().main([
            *args, "--published-30b-tool", "0.452",
            "--retrieval-cost", f"codescout={cost}", "--stage1-scores", f"codescout={scores}",
        ])


def test_frontier_note_says_when_rows_are_on_different_tasks_even_with_equal_counts():
    mod = _load_module()
    tool = [_rec("t1", "tool", True), _rec("t2", "tool", False)]
    same = {"4B tool": tool, "4B codescout": [_rec("t1", "codescout", True), _rec("t2", "codescout", False)]}
    other = {"4B tool": tool, "4B codescout": [_rec("t1", "codescout", True), _rec("t3", "codescout", False)]}
    assert not any("same tasks" in line for line in mod.frontier_rows(same, 3)[0])
    assert any("not all on the same tasks" in line for line in mod.frontier_rows(other, 3)[0])


def test_percentile_is_the_nearest_rank():
    ordered = [float(i) for i in range(1, 101)]
    assert [_percentile(ordered, q) for q in (0.0, 0.025, 0.5, 0.975, 1.0)] == [1.0, 3.0, 50.0, 98.0, 100.0]
    assert _percentile([4.0, 7.0], 0.5) == 4.0 and _percentile([4.0], 0.975) == 4.0
