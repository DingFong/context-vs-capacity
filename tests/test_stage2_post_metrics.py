"""scripts/stage2_post_metrics.py: decision 0012's must-have metrics 5 to 7 from a run tree."""

from __future__ import annotations

import difflib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from cvc.cost import RunRecord, record_to_json

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "stage2_post_metrics.py"
MOD = "pkg/deletion.py"
SRC = """class Collector:
    def collect(self, objs):
        return list(objs)

    def delete(self):
        a = 1
        b = 2
        c = 3
        d = 4
        e = 5
        return a + b + c + d + e


def helper(x):
    return x
"""


def _load_module():
    spec = importlib.util.spec_from_file_location("stage2_post_metrics", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _patch(new: str) -> str:
    body = difflib.unified_diff(SRC.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{MOD}", f"b/{MOD}")
    return f"diff --git a/{MOD} b/{MOD}\n" + "".join(body)


GOOD = _patch(SRC.replace("e = 5", "e = 50"))
WRONG_FUNCTION = _patch(SRC.replace("return x", "return x + 1"))
NEW_FILE = "diff --git a/other.py b/other.py\nnew file mode 100644\n--- /dev/null\n+++ b/other.py\n@@ -0,0 +1 @@\n+x = 1\n"


def _git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def inputs(tmp_path):
    """A repo, a subset file, a LocAgent-format gold file, and a function that adds one run."""
    src = tmp_path / "src"
    (src / "pkg").mkdir(parents=True)
    (src / MOD).write_text(SRC)
    _git("init", "-q", cwd=src)
    _git("add", MOD, cwd=src)
    _git("commit", "-q", "-m", "init", cwd=src)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, check=True, capture_output=True, text=True).stdout.strip()
    tasks = ["t1", "t2", "t3", "t4", "t5"]
    subset = tmp_path / "subset.jsonl"
    subset.write_text("".join(
        json.dumps({"instance_id": f"cb-{t}", "original_inst_id": t, "repo_url": str(src), "base_commit": sha}) + "\n" for t in tasks
    ))
    gold = tmp_path / "gold.jsonl"
    located = {"file": MOD, "changes": {"edited_entities": [f"{MOD}:Collector.delete"], "edited_modules": [f"{MOD}:Collector"]}}
    gold.write_text("".join(
        json.dumps({"instance_id": t, "file_changes": [] if t == "t4" else [located]}) + "\n" for t in tasks
    ))
    runs = tmp_path / "runs"

    def add(task, patch, *, resolved=False, status="ok", applied=True, f2p=(0, 2), p2p_broken=0, condition="oracle", scored=None):
        d = runs / condition / f"{task}.4b.x"
        d.mkdir(parents=True)
        (d / "exit-code").write_text("0\n")
        rec = RunRecord(
            instance_id=task, solver="4b", condition=condition, resolved=resolved, status=status,
            gpu_s=10.0, wall_s=30.0, setup_s=1.0, in_tokens=100, out_tokens=10, steps=5,
            peak_mem_gb=10.0, retrieval_gpu_s=0.0, tool_time_s=12.0,
        )
        (d / "record.jsonl").write_text(json.dumps(record_to_json(rec)) + "\n")
        (d / "predictions.jsonl").write_text(json.dumps({"instance_id": task, "model_name_or_path": "m", "model_patch": patch}) + "\n")
        if patch:
            report = d / "logs" / "run_evaluation" / "stage2-x" / "4b" / task / "report.json"
            report.parent.mkdir(parents=True)
            report.write_text(json.dumps({task: {
                "patch_is_None": False, "patch_exists": True, "patch_successfully_applied": applied, "resolved": resolved if scored is None else scored,
                "tests_status": {
                    "FAIL_TO_PASS": {"success": ["p"] * f2p[0], "failure": ["f"] * (f2p[1] - f2p[0])},
                    "PASS_TO_PASS": {"success": ["s"] * 3, "failure": ["b"] * p2p_broken},
                },
            }}))

    args = ["--runs", str(runs), "--solver", "4b", "--subset", str(subset), "--gold", str(gold), "--repos-dir", str(tmp_path / "repos")]
    return add, args


def _table(text):
    lines = [ln for ln in text.splitlines() if ln.startswith("|")]
    head = [c.strip() for c in lines[0].strip("|").split("|")]
    return {
        cells[0].strip("`"): dict(zip(head, cells, strict=True))
        for cells in ([c.strip() for c in ln.strip("|").split("|")] for ln in lines[2:])
    }


def test_one_condition_end_to_end(inputs, tmp_path, capsys):
    add, args = inputs
    add("t1", GOOD, resolved=True, f2p=(2, 2))
    add("t2", WRONG_FUNCTION, f2p=(1, 2), p2p_broken=3)
    add("t3", "")
    add("t4", GOOD, f2p=(0, 2))
    add("t5", GOOD + NEW_FILE, status="max_steps", f2p=(0, 2))
    out = tmp_path / "rows.jsonl"
    assert _load_module().main([*args, "--out", str(out)]) == 0
    text = capsys.readouterr().out
    row = _table(text)["oracle"]
    assert row["Runs"] == "5 of 5"
    # t4 has no gold location: file F1 over t1 1, t2 1, t3 0 (no patch), t5 2/3 (one extra file).
    assert row["File F1"] == "0.667 (4)"
    # function F1: t1 1, t2 0, t3 0, t5 1 (the new file defines no function).
    assert row["Function F1"] == "0.500 (4)"
    # FAIL_TO_PASS share: 1, 0.5, 0, 0, 0 over all five runs.
    assert row["FAIL_TO_PASS passed"] == "0.300"
    assert row["Runs breaking PASS_TO_PASS"] == "1" and row["PASS_TO_PASS tests broken"] == "3"
    assert [row[k] for k in ("Resolved", "No patch", "Patch does not apply", "Step or context limit", "Wrong file", "Right file, wrong fix", "No gold location")] == ["1", "1", "0", "1", "0", "1", "1"]
    assert "t4" in text  # the task left out of the location columns is named
    rows = {r["instance_id"]: r for r in map(json.loads, out.read_text().splitlines())}
    assert rows["t1"] == {
        "condition": "oracle", "instance_id": "t1", "resolved": True, "status": "ok", "file_f1": 1.0, "function_f1": 1.0,
        "f2p_passed": 2, "f2p_total": 2, "f2p_pass_rate": 1.0, "p2p_broken": 0, "failure_type": None, "patch_breaks_syntax": False,
    }
    assert rows["t4"]["file_f1"] is None and rows["t4"]["function_f1"] is None
    assert rows["t4"]["failure_type"] == "location_unknown"
    assert rows["t3"]["failure_type"] == "no_patch" and rows["t3"]["file_f1"] == 0.0


def test_a_patch_that_does_not_apply_is_its_own_failure_type(inputs, capsys):
    add, args = inputs
    add("t1", GOOD, applied=False)
    assert _load_module().main(args) == 0
    text = capsys.readouterr().out
    row = _table(text)["oracle"]
    assert row["Patch does not apply"] == "1" and row["FAIL_TO_PASS passed"] == "0.000"
    assert "patch_successfully_applied" in text  # the column is the scorer's field, and the note says so


def test_a_run_for_a_task_outside_the_subset_is_refused(inputs):
    add, args = inputs
    add("t1", GOOD, resolved=True, f2p=(2, 2))
    add("t9", GOOD)
    with pytest.raises(ValueError, match="t9"):
        _load_module().main(args)


def test_a_patch_with_no_evaluation_report_is_refused(inputs):
    # A non-empty patch is always scored; a missing report would otherwise count as "does not apply".
    add, args = inputs
    add("t1", GOOD)
    report = next((Path(args[1]) / "oracle").glob("t1.4b.x/logs/run_evaluation/*/*/t1/report.json"))
    report.unlink()
    with pytest.raises(ValueError, match="report.json"):
        _load_module().main(args)


def test_a_record_that_disagrees_with_the_scorer_report_is_refused(inputs):
    add, args = inputs
    add("t1", GOOD, resolved=True, scored=False, f2p=(1, 2))
    with pytest.raises(ValueError, match="t1.4b.x.*resolved"):
        _load_module().main(args)


def test_a_run_recorded_as_resolved_with_no_patch_is_refused(inputs):
    add, args = inputs
    add("t1", "", resolved=True)
    with pytest.raises(ValueError, match="t1.4b.x.*resolved"):
        _load_module().main(args)


def test_a_patch_that_does_not_fit_the_source_names_its_attempt(inputs):
    add, args = inputs
    other = SRC.replace("d = 4", "d = 44")
    body = difflib.unified_diff(other.splitlines(keepends=True), other.replace("e = 5", "e = 50").splitlines(keepends=True), f"a/{MOD}", f"b/{MOD}")
    add("t1", f"diff --git a/{MOD} b/{MOD}\n" + "".join(body))
    with pytest.raises(ValueError, match="t1.4b.x.*does not match"):
        _load_module().main(args)
