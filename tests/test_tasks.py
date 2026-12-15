import dataclasses
import json
import subprocess
import threading
from collections import Counter

import pytest

from cvc.tasks import (
    DATASET_REVISION,
    IssueInput,
    Task,
    load_issues,
    load_pool,
    load_rows,
    make_read_lines,
    repo_at,
    select_subset,
    source_at,
    tasks_from_rows,
    write_issues,
)


def row(i, repo="astropy/astropy", gold=None):
    gold = [{"file": "a.py", "start_line": 1, "end_line": 2, "content": "x\ny"}] if gold is None else gold
    return {
        "instance_id": f"SWE-Bench-Verified__python__{i}",
        "original_inst_id": f"{repo.replace('/', '__')}-{i}",
        "repo": repo,
        "repo_url": f"https://github.com/{repo}.git",
        "language": "python",
        "base_commit": "0" * 40,
        "gold_context": json.dumps(gold),
        "patch": "diff --git a/a.py b/a.py",
        "problem_statement": "it breaks",
        "source": "Verified",
    }


def fake_pool(sizes):
    rows = [row(f"{r}{i}", repo=r) for r, k in sizes.items() for i in range(k)]
    return tasks_from_rows(rows)


def test_issueinput_has_no_gold():
    names = {f.name for f in dataclasses.fields(IssueInput)}
    assert names.isdisjoint({"gold", "patch", "gold_context"})


def test_gold_parsed_into_spans():
    (task,) = tasks_from_rows([row(1)])
    assert isinstance(task, Task)
    assert [(s.file, s.start_line, s.end_line) for s in task.gold] == [("a.py", 1, 2)]
    # Spec §4.2: ignore ContextBench's noisy content field; gold is line ranges only.
    assert [s.content for s in task.gold] == [""]


def test_empty_gold_excluded():
    tasks = tasks_from_rows([row(1, gold=[]), row(2)])
    assert [t.issue.original_inst_id for t in tasks] == ["astropy__astropy-2"]


def test_select_subset_deterministic():
    pool = fake_pool({"org/a": 50, "org/b": 30, "org/c": 20})
    first = select_subset(pool, 10, seed=0)
    again = select_subset(pool, 10, seed=0)
    assert [t.issue.instance_id for t in first] == [t.issue.instance_id for t in again]
    assert len(first) == 10
    counts = Counter(t.issue.repo for t in first)
    for repo, size in {"org/a": 50, "org/b": 30, "org/c": 20}.items():
        assert abs(counts[repo] - 10 * size / 100) <= 1


def test_issues_jsonl_roundtrip(tmp_path):
    issues = [t.issue for t in fake_pool({"org/a": 3})]
    path = tmp_path / "pool.jsonl"
    write_issues(path, issues)
    assert load_issues(path) == issues


def git(*args, cwd):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd, check=True, capture_output=True,
    )


@pytest.fixture
def local_repo(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    git("init", "-q", cwd=src)
    (src / "a.py").write_text("one\ntwo\n")
    git("add", "a.py", cwd=src)
    git("commit", "-q", "-m", "init", cwd=src)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, check=True, capture_output=True, text=True
    ).stdout.strip()
    return src, sha


def test_repo_at_cleans_up(local_repo, tmp_path):
    src, sha = local_repo
    with repo_at(str(src), sha, tmp_path / "repos") as path:
        assert (path / "a.py").read_text() == "one\ntwo\n"
        used = path
    assert not used.exists()


def test_read_lines(local_repo, tmp_path):
    src, sha = local_repo
    with repo_at(str(src), sha, tmp_path / "repos") as path:
        read = make_read_lines(path)
        assert read("./a.py") == ["one", "two"]
        with pytest.raises(FileNotFoundError):
            read("../outside.py")


def test_load_pool_keeps_only_verified(monkeypatch):
    other = dict(row(2), source="Pro", language="go")
    monkeypatch.setattr("cvc.tasks.load_rows", lambda config="default": [row(1), other])
    assert [t.issue.original_inst_id for t in load_pool()] == ["astropy__astropy-1"]


@pytest.mark.network
def test_pool_shape():
    verified = [r for r in load_rows() if r["source"] == "Verified"]
    assert all(r["language"] == "python" for r in verified)
    pool = load_pool()
    print(f"verified rows={len(verified)} pool={len(pool)}")
    assert len(pool) == len(verified) == 313


def test_load_rows_pins_revision(monkeypatch):
    seen = {}

    def fake_load_dataset(name, config, split, revision=None):
        seen.update(name=name, config=config, revision=revision)
        return []

    monkeypatch.setattr("datasets.load_dataset", fake_load_dataset)
    load_rows()
    assert seen["revision"] == DATASET_REVISION
    assert len(DATASET_REVISION) == 40


def test_repo_at_parallel_first_use(local_repo, tmp_path):
    src, sha = local_repo
    errors = []

    def use():
        try:
            with repo_at(str(src), sha, tmp_path / "repos") as path:
                assert (path / "a.py").exists()
        except Exception as e:  # noqa: BLE001 - collected and asserted below
            errors.append(e)

    threads = [threading.Thread(target=use) for _ in range(4)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert errors == []


def test_git_failure_reports_stderr(tmp_path):
    with pytest.raises(RuntimeError, match="fatal"):
        with repo_at(str(tmp_path / "no-such-repo"), "0" * 40, tmp_path / "repos"):
            pass


def test_source_at_reads_a_file_of_the_base_commit_without_a_checkout(local_repo, tmp_path):
    src, sha = local_repo
    (src / "a.py").write_text("changed later\n")
    read = source_at(str(src), sha, tmp_path / "repos")
    assert read("a.py") == "one\ntwo\n"
    assert read("missing.py") is None
    assert not list((tmp_path / "repos").glob("wt-*"))


def test_source_at_refuses_a_commit_the_clone_does_not_have(local_repo, tmp_path):
    src, _ = local_repo
    with pytest.raises(RuntimeError, match="0000000"):
        source_at(str(src), "0" * 40, tmp_path / "repos")
