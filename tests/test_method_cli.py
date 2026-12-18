import json
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import pytest

from cvc.methods._cli import run_method
from cvc.tasks import IssueInput

TINY = Path(__file__).parent / "fixtures" / "tinyrepo"


def git(*args, cwd):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd, check=True, capture_output=True,
    )


@pytest.fixture
def pool_file(tmp_path):
    src = tmp_path / "src"
    shutil.copytree(TINY, src)
    git("init", "-q", cwd=src)
    git("add", ".", cwd=src)
    git("commit", "-q", "-m", "init", cwd=src)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, check=True, capture_output=True, text=True
    ).stdout.strip()
    issue = IssueInput("cb-1", "org__tiny-1", "org/tiny", str(src), sha, "parse_frobnicator breaks")
    path = tmp_path / "pool.jsonl"
    path.write_text(json.dumps(asdict(issue)) + "\n")
    return path


def run(pool_file, tmp_path, retrieve):
    out = tmp_path / "out" / "m.ranked.jsonl"
    run_method(retrieve, ["--pool", str(pool_file), "--repos-dir", str(tmp_path / "repos"), "--out", str(out)])
    return [json.loads(line) for line in out.read_text().splitlines()]


def test_writes_one_contract_line_per_issue(pool_file, tmp_path):
    seen = {}

    def retrieve(issue, repo):
        seen["has_file"] = (repo / "frob" / "parser.py").exists()
        return [{"file": "frob/parser.py", "start_line": 4, "end_line": 10}]

    (line,) = run(pool_file, tmp_path, retrieve)
    assert seen["has_file"]
    assert line["instance_id"] == "cb-1"
    assert line["spans"] == [{"file": "frob/parser.py", "start_line": 4, "end_line": 10}]
    assert line["latency_s"] >= 0 and line["gpu_s"] == 0.0


def test_retrieve_may_report_gpu_seconds(pool_file, tmp_path):
    (line,) = run(pool_file, tmp_path, lambda issue, repo: ([], 1.5))
    assert line["gpu_s"] == 1.5


def test_retrieve_may_report_time_spent_before_the_call(pool_file, tmp_path):
    # e.g. CodeScout: the agent ran earlier; retrieve() only converts its answer.
    (line,) = run(pool_file, tmp_path, lambda issue, repo: ([], 1.5, 30.0))
    assert 30.0 <= line["latency_s"] < 31.0
    assert line["gpu_s"] == 1.5


def test_contract_violation_raises(pool_file, tmp_path):
    with pytest.raises(ValueError, match="file"):
        run(pool_file, tmp_path, lambda issue, repo: [{"file": "/abs/x.py", "start_line": 1, "end_line": 2}])


def test_each_line_is_on_disk_before_the_next_issue_runs(pool_file, tmp_path):
    # A preempted Slurm job must keep every finished line; buffered output is lost on SIGKILL.
    issue = json.loads(pool_file.read_text())
    pool_file.write_text(json.dumps(issue) + "\n" + json.dumps({**issue, "instance_id": "cb-2"}) + "\n")
    out = tmp_path / "out" / "m.ranked.jsonl"
    on_disk = []

    def retrieve(issue, repo):
        on_disk.append(out.read_text().count("\n"))
        return []

    run(pool_file, tmp_path, retrieve)
    assert on_disk == [0, 1]


def test_resume_skips_completed_issues_and_appends(pool_file, tmp_path):
    issue = json.loads(pool_file.read_text())
    pool_file.write_text(json.dumps(issue) + "\n" + json.dumps({**issue, "instance_id": "cb-2"}) + "\n")
    out = tmp_path / "out" / "m.ranked.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"instance_id": "cb-1", "spans": [], "latency_s": 1.0, "gpu_s": 0.5}) + "\n")

    seen = []
    run_method(
        lambda i, repo: (seen.append(i.instance_id) or [], 2.0),
        ["--pool", str(pool_file), "--repos-dir", str(tmp_path / "repos"), "--out", str(out), "--resume"],
    )
    assert seen == ["cb-2"]
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert [r["instance_id"] for r in rows] == ["cb-1", "cb-2"]
    assert [r["gpu_s"] for r in rows] == [0.5, 2.0]
