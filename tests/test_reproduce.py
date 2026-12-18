"""Check the public, offline results entry point and its input safeguards."""
import io
import json
import shutil
import tarfile
from pathlib import Path

import pytest

from cvc.reproduce import archived_runs, reproduce


def test_published_results():
    # T03 paper Table VI, eight independent sets of 50 tasks.
    root = Path(__file__).resolve().parents[1]
    report = reproduce(root)
    assert report.split("\n\n", 1)[0] in (root / "README.md").read_text()
    assert "400 attempts" in report and "109 without scorer reports" in report
    assert "12.7 GPU-hours" in report
    assert "19/48" in report and "9 changed" in report
    for solver, condition, fixed, cost in [
        ("4B", "tool", 7, "458.3"), ("4B", "bm25", 6, "522.6"),
        ("4B", "codescout", 5, "595.9"), ("4B", "semantic", 5, "1,224.9"),
        ("4B", "oracle-loc", 7, "666.1"), ("4B", "oracle", 8, "380.2"),
        ("30B", "tool", 20, "558.1"), ("30B", "codescout", 20, "564.7"),
    ]:
        prefix = f"| {solver} | {condition} | {fixed}/50 |"
        row, = [line for line in report.splitlines() if line.startswith(prefix)]
        assert row.endswith(f" {cost} |")


@pytest.mark.parametrize("error", [
    "score mismatch", "missing report", "duplicate", "failed exit",
    "invalid solver time", "unexpected GPU", "solver mismatch", "report identity",
])
def test_reject_bad_archive(tmp_path, error):
    path = tmp_path / "runs.tgz"
    row = dict(instance_id="repo-7", condition="tool", solver="4b", resolved=True,
               status="ok", gpu_s=2, wall_s=4, setup_s=0, in_tokens=3,
               out_tokens=2, steps=1, peak_mem_gb=1, serving_config={"gpu": "L40S"})
    if error == "solver mismatch":
        row["solver"] = "30b"
    if error == "invalid solver time":
        row["gpu_s"] = True
    if error == "unexpected GPU":
        row["serving_config"]["gpu"] = "L4"
    files = {"record.jsonl": json.dumps(row), "exit-code": "1" if error == "failed exit" else "0"}
    if error != "missing report":
        label = "30b" if error == "report identity" else "4b"
        files[f"logs/run_evaluation/test/{label}/repo-7/report.json"] = json.dumps(
            {"repo-7": {"resolved": error != "score mismatch"}})
    with tarfile.open(path, "w:gz") as archive:
        for attempt in range(2 if error == "duplicate" else 1):
            for name, data in files.items():
                info = tarfile.TarInfo(f"runs/stage2/tool/repo-7.4b.{attempt}/{name}")
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data.encode()))
    with pytest.raises(ValueError, match=error):
        archived_runs(path)


def test_swapped_timing_source(tmp_path):
    root = Path(__file__).resolve().parents[1]
    (tmp_path / "data").mkdir()
    shutil.copy(root / "data/subset50.jsonl", tmp_path / "data")
    rel = Path("reports/stage1/retime-l40s-50")
    (tmp_path / rel).mkdir(parents=True)
    for method in ("semantic", "codescout"):
        shutil.copy(root / rel / "codescout50.l40s.scores.jsonl",
                    tmp_path / rel / f"{method}50.l40s.scores.jsonl")
    (tmp_path / "reports/stage2").symlink_to(root / "reports/stage2", target_is_directory=True)
    with pytest.raises(ValueError, match="unexpected timing method"):
        reproduce(tmp_path)
