"""T9: real Aider integration plus independently specified adapter behaviour."""

import sys
from types import SimpleNamespace

import pytest

from cvc.contract import validate_ranked_line
from cvc.methods import repomap
from cvc.methods.repomap import retrieve


@pytest.fixture
def aider_available():
    pytest.importorskip("aider.repomap", reason="Run with envs/repomap/bin/python")


def test_mentioned_file_in_map(make_issue, tiny_repo, aider_available):
    spans = retrieve(make_issue("normalize_name in frob/utils.py should also strip underscores"), tiny_repo)
    assert "frob/utils.py" in {s["file"] for s in spans}


def test_ranges_valid(make_issue, tiny_repo, aider_available):
    for s in retrieve(make_issue("FrobParser.parse fails on empty input"), tiny_repo):
        n_lines = len((tiny_repo / s["file"]).read_text().splitlines())
        assert 1 <= s["start_line"] <= s["end_line"] <= n_lines


def test_output_matches_contract(make_issue, tiny_repo, to_line, aider_available):
    validate_ranked_line(to_line(retrieve(make_issue("memoize grows without bound"), tiny_repo)))


def test_tags_reach_ranking_once_in_stable_order(tiny_repo, aider_available):
    mapper = repomap._mapper(tiny_repo)
    for path in repomap._source_files(tiny_repo):
        tags = list(mapper.get_tags(str(path), path.relative_to(tiny_repo).as_posix()))
        assert tags and tags == sorted(set(tags))


class Exec(Exception):
    pass


def test_cli_reexecs_with_fixed_hash_seed(monkeypatch):
    seen = {}

    def execve(path, argv, env):
        seen.update(argv=argv, seed=env["PYTHONHASHSEED"])
        raise Exec

    monkeypatch.setenv("PYTHONHASHSEED", "1")
    monkeypatch.setattr(sys, "argv", ["repomap.py", "--pool", "p.jsonl"])
    monkeypatch.setattr(repomap.os, "execve", execve)
    monkeypatch.setattr(repomap, "run_method", lambda retrieve: pytest.fail("ran unpinned"))
    with pytest.raises(Exec):
        repomap.main()
    assert seen == {"argv": [sys.executable, "-m", "cvc.methods.repomap", "--pool", "p.jsonl"], "seed": "0"}


def test_cli_runs_directly_when_hash_seed_pinned(monkeypatch):
    ran = []
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    monkeypatch.setattr(repomap.os, "execve", lambda *args: pytest.fail("re-exec loop"))
    monkeypatch.setattr(repomap, "run_method", ran.append)
    repomap.main()
    assert ran == [repomap.retrieve]


def tag(file, line, name):
    return SimpleNamespace(rel_fname=file, line=line, name=name, kind="def")


def test_preserves_rank_and_expands_complete_definitions(monkeypatch, make_issue, tmp_path):
    (tmp_path / "mod.py").write_text(
        "def first():\n    return 1\n\n@decorate\nasync def second():\n    return 2\n"
    )
    # Deliberately rank the later definition first, and repeat it.
    monkeypatch.setattr(repomap, "_rank_tags", lambda *args: [
        tag("mod.py", 4, "second"), tag("mod.py", 0, "first"), tag("mod.py", 4, "second")
    ], raising=False)
    assert retrieve(make_issue("second"), tmp_path) == [
        {"file": "mod.py", "start_line": 4, "end_line": 6},
        {"file": "mod.py", "start_line": 1, "end_line": 2},
    ]


def test_hints_and_source_selection(monkeypatch, make_issue, tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg/utils.py").write_text("def normalize_name(x):\n    return x\n")
    for directory in (".venv", "tests", "envs", "build"):
        (tmp_path / directory).mkdir()
        (tmp_path / directory / "hidden.py").write_text("raise RuntimeError\n")
    (tmp_path / "test_secret.py").write_text("raise RuntimeError\n")
    (tmp_path / "outside.py").symlink_to(tmp_path.parent / "not_repo.py")

    def rank(repo, files, mentioned_fnames, mentioned_idents):
        assert [p.relative_to(repo).as_posix() for p in files] == ["pkg/utils.py"]
        assert mentioned_fnames == {"pkg/utils.py"}
        assert "normalize_name" in mentioned_idents
        return [tag("pkg/utils.py", 0, "normalize_name")]

    monkeypatch.setattr(repomap, "_rank_tags", rank, raising=False)
    spans = retrieve(make_issue("`normalize_name` in `utils.py:1` breaks"), tmp_path)
    assert spans == [{"file": "pkg/utils.py", "start_line": 1, "end_line": 2}]


def test_file_only_tags_and_invalid_locations(monkeypatch, make_issue, tmp_path):
    (tmp_path / "data.py").write_text("# constants\nVALUE = (\n    42\n)\n")
    (tmp_path / "empty.py").write_text("")
    monkeypatch.setattr(repomap, "_rank_tags", lambda *args: [
        tag("data.py", 1, "VALUE"), tag("data.py", 99, "missing"),
        tag("../escape.py", 0, "escape"), ("data.py",), ("empty.py",)
    ], raising=False)
    assert retrieve(make_issue("VALUE"), tmp_path) == [
        {"file": "data.py", "start_line": 2, "end_line": 4},
        {"file": "data.py", "start_line": 1, "end_line": 4},
    ]


def test_syntax_error_uses_tag_line(monkeypatch, make_issue, tmp_path):
    (tmp_path / "broken.py").write_text("def broken():\n    print 'legacy syntax'\n")
    monkeypatch.setattr(repomap, "_rank_tags", lambda *args: [tag("broken.py", 0, "broken")], raising=False)
    assert retrieve(make_issue("broken"), tmp_path) == [
        {"file": "broken.py", "start_line": 1, "end_line": 1}
    ]


def test_empty_repo_does_not_call_aider(monkeypatch, make_issue, tmp_path):
    def unexpected(*args):
        pytest.fail("Do not rank an empty repository")
    monkeypatch.setattr(repomap, "_rank_tags", unexpected, raising=False)
    assert retrieve(make_issue("anything"), tmp_path) == []


def test_large_definition_is_not_budget_truncated(monkeypatch, make_issue, tmp_path):
    (tmp_path / "large.py").write_text(
        "class Large:\n    def value(self):\n        return " + repr("word " * 9000) + "\n"
    )
    monkeypatch.setattr(repomap, "_rank_tags", lambda *args: [tag("large.py", 0, "Large")])
    assert retrieve(make_issue("Large"), tmp_path) == [
        {"file": "large.py", "start_line": 1, "end_line": 3}
    ]


def test_retrieval_does_not_write_into_repo(make_issue, tiny_repo, tmp_path, aider_available):
    import shutil
    repo = tmp_path / "source"
    shutil.copytree(tiny_repo, repo)
    before = {p.relative_to(repo): p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    first = retrieve(make_issue("parse_frobnicator"), repo)
    assert first
    assert retrieve(make_issue("parse_frobnicator"), repo) == first
    assert {p.relative_to(repo): p.read_bytes() for p in repo.rglob("*") if p.is_file()} == before
