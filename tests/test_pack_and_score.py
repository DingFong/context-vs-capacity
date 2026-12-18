import csv
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from cvc.bundle import Span
from cvc.tasks import IssueInput, Task

# TODO: branch t12-viewed-spans adds a tool-only runner to this same script; when it
# reaches main, merge both modes into one CLI and keep both test files passing.
spec = importlib.util.spec_from_file_location(
    "pack_and_score", Path(__file__).parents[1] / "scripts" / "pack_and_score.py"
)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

TINY = Path(__file__).parent / "fixtures" / "tinyrepo"
WS = lambda text: len(text.split())  # noqa: E731
# TODO: add "block" when symbol-level scoring lands (deferred past the midpoint in the plan).
SCORE_KEYS = {"instance_id", "file", "line", "useful_per_token", "n_tokens", "latency_s", "gpu_s"}


def git(*args, cwd):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd, check=True, capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    src = tmp_path / "src"
    shutil.copytree(TINY, src)
    (src / "huge.py").write_text("x y z\n" * 5000)  # 15,000 whitespace tokens, over budget
    git("init", "-q", cwd=src)
    git("add", ".", cwd=src)
    git("commit", "-q", "-m", "init", cwd=src)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, check=True, capture_output=True, text=True
    ).stdout.strip()
    return src, sha


def fake_pool(src, sha):
    def task(i, gold):
        issue = IssueInput(f"cb-{i}", f"org__tiny-{i}", "org/tiny", str(src), sha, "frob breaks")
        return Task(issue, gold, "")

    return [
        task(1, [Span("frob/parser.py", 4, 10)]),
        task(2, [Span("frob/cache.py", 1, 11)]),
    ]


def write_ranked(path, lines):
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))


# TODO: once the team decides, test a pool task missing from the ranked file (method
# crashed): scored as all zeros, or skipped and reported.
# TODO: test that offline_cost_ref points at <name>.offline.json when a method writes one.
# TODO: if Ting-Feng agrees to save packed bundles for Stage 2, assert they are written.
def test_runner_end_to_end(repo, tmp_path):
    src, sha = repo
    ranked = tmp_path / "stage1" / "fake.ranked.jsonl"
    ranked.parent.mkdir()
    write_ranked(ranked, [
        {"instance_id": "cb-1", "latency_s": 0.5, "gpu_s": 0.0,
         "spans": [{"file": "frob/parser.py", "start_line": 4, "end_line": 10}]},
        {"instance_id": "cb-2", "latency_s": 2.0, "gpu_s": 1.5,
         "spans": [{"file": "huge.py", "start_line": 1, "end_line": 5000},
                   {"file": "frob/cache.py", "start_line": 1, "end_line": 11}]},
    ])

    out = runner.score_ranked_file(
        ranked, fake_pool(src, sha), repos_dir=tmp_path / "repos",
        out_dir=tmp_path / "stage1", count_tokens=WS,
    )

    assert out == tmp_path / "stage1" / "fake.scores.jsonl"
    rows = {r["instance_id"]: r for r in map(json.loads, out.read_text().splitlines())}
    assert set(rows) == {"cb-1", "cb-2"}
    for r in rows.values():
        assert SCORE_KEYS <= set(r)
        assert r["n_tokens"] <= 8192

    exact = rows["cb-1"]
    assert exact["line"] == {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    assert exact["file"]["f1"] == 1.0
    assert (exact["latency_s"], exact["gpu_s"]) == (0.5, 0.0)

    # huge.py fills the budget, so the gold file ranked second never reaches the bundle.
    cut = rows["cb-2"]
    assert cut["n_tokens"] > 8000
    assert cut["line"]["recall"] == 0.0
    assert cut["file"]["recall"] == 0.0
    assert (cut["latency_s"], cut["gpu_s"]) == (2.0, 1.5)


@pytest.mark.parametrize("ids, match", [(["cb-1", "cb-1"], "duplicate"), (["cb-9"], "not in the pool")])
def test_bad_instance_ids_raise(repo, tmp_path, ids, match):
    src, sha = repo
    ranked = tmp_path / "bad.ranked.jsonl"
    write_ranked(ranked, [{"instance_id": i, "spans": [], "latency_s": 0.0, "gpu_s": 0.0} for i in ids])
    with pytest.raises(ValueError, match=match):
        runner.score_ranked_file(ranked, fake_pool(src, sha), tmp_path / "repos", tmp_path, WS)


def score_row(method, f1, n_spans=1):
    prf = {"precision": f1, "recall": f1, "f1": f1}
    return {"instance_id": f"{method}-{f1}-{n_spans}", "method": method, "file": prf, "line": prf,
            "useful_per_token": f1, "n_tokens": 100 * n_spans, "latency_s": 1.0, "gpu_s": 0.0,
            "n_spans": n_spans}


def test_summary_mean_and_bootstrap_ci_per_method():
    rows = [score_row("a", f1) for f1 in (0.0, 0.5, 1.0)] + [score_row("b", 1.0)]
    by = {s["method"]: s for s in runner.summarize(rows)}

    assert set(by) == {"a", "b"}
    a, b = by["a"], by["b"]
    assert a["n_tasks"] == 3 and b["n_tasks"] == 1
    assert a["line_f1_mean"] == 0.5
    assert a["line_f1_ci_low"] < 0.5 < a["line_f1_ci_high"]
    assert b["line_f1_ci_low"] == b["line_f1_mean"] == b["line_f1_ci_high"] == 1.0
    for metric in runner.METRICS:
        assert {f"{metric}_mean", f"{metric}_ci_low", f"{metric}_ci_high"} <= set(a)
    assert runner.summarize(rows) == runner.summarize(rows)  # seed=0: reproducible
    assert {s["tasks"] for s in runner.summarize(rows)} == {"all"}


def test_summary_adds_answered_only_row_when_a_method_returns_nothing():
    # Decision 0010: empty bundles score 0 in the headline row over all tasks; a supplement
    # row averages over the answered tasks only.
    rows = [score_row("cs", 1.0), score_row("cs", 0.5), score_row("cs", 0.0, n_spans=0),
            score_row("full", 0.5)]
    by = {(s["method"], s["tasks"]): s for s in runner.summarize(rows)}

    assert set(by) == {("cs", "all"), ("cs", "answered"), ("full", "all")}
    assert by["cs", "all"]["n_tasks"] == 3 and by["cs", "all"]["line_f1_mean"] == 0.5
    assert by["cs", "answered"]["n_tasks"] == 2 and by["cs", "answered"]["line_f1_mean"] == 0.75


def test_cli_summarizes_existing_scores_without_rescoring(tmp_path):
    scores = []
    for method, f1s in (("a", (0.0, 1.0)), ("b", (0.5,))):
        path = tmp_path / f"{method}.scores.jsonl"
        path.write_text("".join(json.dumps(score_row(method, f1)) + "\n" for f1 in f1s))
        scores.append(str(path))
    summary = tmp_path / "summary.csv"

    runner.main(["--scores", *scores, "--summary", str(summary)])

    by = {r["method"]: r for r in csv.DictReader(summary.open())}
    assert set(by) == {"a", "b"}
    assert by["a"]["n_tasks"] == "2" and float(by["a"]["line_f1_mean"]) == 0.5


def test_summary_csv_roundtrip(tmp_path):
    summary = runner.summarize([score_row("a", 0.5)])
    path = tmp_path / "reports" / "stage1_summary.csv"
    runner.write_summary(path, summary)
    (row,) = csv.DictReader(path.open())
    assert row["method"] == "a" and float(row["line_f1_mean"]) == 0.5


def test_score_ranked_file_writes_stage2_bundles_when_requested(repo, tmp_path):
    src, sha = repo
    ranked = tmp_path / "stage1" / "semantic.ranked.jsonl"
    ranked.parent.mkdir()
    write_ranked(ranked, [
        {"instance_id": "cb-1", "latency_s": 3.5, "gpu_s": 2.1,
         "spans": [{"file": "frob/parser.py", "start_line": 4, "end_line": 10}]},
    ])
    runner.score_ranked_file(
        ranked, fake_pool(src, sha), repos_dir=tmp_path / "repos",
        out_dir=tmp_path / "stage1", count_tokens=WS, write_bundles=True,
    )
    bundles_path = tmp_path / "stage1" / "semantic.bundles.jsonl"
    assert bundles_path.exists()
    (bundle,) = [json.loads(l) for l in bundles_path.read_text().splitlines() if l.strip()]
    assert bundle["instance_id"] == "cb-1"
    assert bundle["method"] == "semantic"
    assert bundle["gpu_s"] == 2.1
    assert bundle["latency_s"] == 3.5
    assert len(bundle["spans"]) == 1 and bundle["spans"][0]["content"]
