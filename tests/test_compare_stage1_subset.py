import importlib.util
import json
import shlex
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT_PATH = ROOT / "scripts" / "compare_stage1_subset.py"
PACK_SCRIPT_PATH = ROOT / "scripts" / "pack_and_score.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module {name} from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pack_and_score = _load_module("pack_and_score", PACK_SCRIPT_PATH)


def load_compare():
    return _load_module("compare_stage1_subset", SCRIPT_PATH)


def _write_jsonl(path: Path, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def _manifest_rows(ids: list[str]) -> list[dict]:
    return [{"instance_id": iid, "repo": "org/repo"} for iid in ids]


def _score_row(
    instance_id: str,
    method: str,
    file_f1: float,
    line_recall: float,
    n_spans: int = 1,
) -> dict:
    return {
        "instance_id": instance_id,
        "method": method,
        "file": {"precision": file_f1, "recall": file_f1, "f1": file_f1},
        "line": {"precision": line_recall, "recall": line_recall, "f1": line_recall},
        "useful_per_token": 0.0,
        "n_tokens": 0 if n_spans == 0 else 100 * n_spans,
        "latency_s": 1.0,
        "gpu_s": 0.0,
        "n_spans": n_spans,
        "dropped": 0,
    }


def _hand_fixture(tmp_path: Path):
    """4-task pool (t1..t4) and 2-task subset (t2, t4), including a zero-span row.

    Hand-calculated values (sorted ID order):
    - semantic pool (t1, t2, t3, t4):
        file_f1     = [0.0, 0.2, 0.6, 0.8] -> mean = 1.6 / 4 = 0.4
        line_recall = [0.0, 0.4, 0.6, 1.0] -> mean = 2.0 / 4 = 0.5
        empty (n_spans == 0): 1 of 4 (25.0%) [t1]
    - semantic subset (t2, t4):
        file_f1     = [0.2, 0.8] -> mean = 0.5
        line_recall = [0.4, 1.0] -> mean = 0.7
        empty: 0 of 2 (0.0%)
    - bm25 pool (t1, t2, t3, t4):
        file_f1     = [0.4, 0.0, 0.2, 0.2] -> mean = 0.8 / 4 = 0.2
        line_recall = [0.6, 0.0, 0.2, 0.4] -> mean = 1.2 / 4 = 0.3
        empty (n_spans == 0): 1 of 4 (25.0%) [t2]
    - bm25 subset (t2, t4):
        file_f1     = [0.0, 0.2] -> mean = 0.1
        line_recall = [0.0, 0.4] -> mean = 0.2
        empty: 1 of 2 (50.0%) [t2]
    """
    pool_path = _write_jsonl(tmp_path / "pool.jsonl", _manifest_rows(["t1", "t2", "t3", "t4"]))
    subset_path = _write_jsonl(tmp_path / "subset.jsonl", _manifest_rows(["t2", "t4"]))
    scores_dir = tmp_path / "scores"
    _write_jsonl(
        scores_dir / "semantic.scores.jsonl",
        [
            _score_row("t1", "semantic", 0.0, 0.0, n_spans=0),
            _score_row("t2", "semantic", 0.2, 0.4, n_spans=3),
            _score_row("t3", "semantic", 0.6, 0.6, n_spans=2),
            _score_row("t4", "semantic", 0.8, 1.0, n_spans=5),
        ],
    )
    _write_jsonl(
        scores_dir / "bm25.scores.jsonl",
        [
            _score_row("t1", "bm25", 0.4, 0.6, n_spans=4),
            _score_row("t2", "bm25", 0.0, 0.0, n_spans=0),
            _score_row("t3", "bm25", 0.2, 0.2, n_spans=1),
            _score_row("t4", "bm25", 0.2, 0.4, n_spans=2),
        ],
    )
    return pool_path, subset_path, scores_dir


def test_hand_calculated_fixture_includes_zero_spans_and_matches_bootstrap_convention(tmp_path):
    mod = load_compare()
    pool_path, subset_path, scores_dir = _hand_fixture(tmp_path)

    result = mod.compare_methods(
        scores_dir=scores_dir,
        pool_path=pool_path,
        subset_path=subset_path,
        methods=("semantic", "bm25"),
    )

    sem_pool = result["semantic"]["pool"]
    sem_sub = result["semantic"]["subset"]
    bm25_pool = result["bm25"]["pool"]
    bm25_sub = result["bm25"]["subset"]

    assert sem_pool.n_tasks == 4
    assert sem_pool.file_f1_mean == pytest.approx(0.4)
    assert sem_pool.line_recall_mean == pytest.approx(0.5)
    assert sem_pool.n_empty == 1
    assert sem_pool.empty_pct == pytest.approx(25.0)
    assert (sem_pool.file_f1_ci_low, sem_pool.file_f1_ci_high) == pack_and_score.bootstrap_ci(
        [0.0, 0.2, 0.6, 0.8], n=1000, seed=0
    )
    assert (
        sem_pool.line_recall_ci_low,
        sem_pool.line_recall_ci_high,
    ) == pack_and_score.bootstrap_ci([0.0, 0.4, 0.6, 1.0], n=1000, seed=0)

    assert sem_sub.n_tasks == 2
    assert sem_sub.file_f1_mean == pytest.approx(0.5)
    assert sem_sub.line_recall_mean == pytest.approx(0.7)
    assert sem_sub.n_empty == 0
    assert sem_sub.empty_pct == pytest.approx(0.0)
    assert (sem_sub.file_f1_ci_low, sem_sub.file_f1_ci_high) == pack_and_score.bootstrap_ci(
        [0.2, 0.8], n=1000, seed=0
    )
    assert (
        sem_sub.line_recall_ci_low,
        sem_sub.line_recall_ci_high,
    ) == pack_and_score.bootstrap_ci([0.4, 1.0], n=1000, seed=0)

    assert bm25_pool.n_tasks == 4
    assert bm25_pool.file_f1_mean == pytest.approx(0.2)
    assert bm25_pool.line_recall_mean == pytest.approx(0.3)
    assert bm25_pool.n_empty == 1
    assert bm25_pool.empty_pct == pytest.approx(25.0)

    assert bm25_sub.n_tasks == 2
    assert bm25_sub.file_f1_mean == pytest.approx(0.1)
    assert bm25_sub.line_recall_mean == pytest.approx(0.2)
    assert bm25_sub.n_empty == 1
    assert bm25_sub.empty_pct == pytest.approx(50.0)


def test_estimates_and_intervals_are_invariant_to_score_row_order(tmp_path):
    mod = load_compare()
    pool_path, subset_path, scores_dir = _hand_fixture(tmp_path / "orig")
    orig = mod.compare_methods(
        scores_dir=scores_dir,
        pool_path=pool_path,
        subset_path=subset_path,
        methods=("semantic", "bm25"),
    )

    shuf_scores = tmp_path / "shuffled_scores"
    _write_jsonl(
        shuf_scores / "semantic.scores.jsonl",
        [
            _score_row("t4", "semantic", 0.8, 1.0, n_spans=5),
            _score_row("t2", "semantic", 0.2, 0.4, n_spans=3),
            _score_row("t1", "semantic", 0.0, 0.0, n_spans=0),
            _score_row("t3", "semantic", 0.6, 0.6, n_spans=2),
        ],
    )
    _write_jsonl(
        shuf_scores / "bm25.scores.jsonl",
        [
            _score_row("t3", "bm25", 0.2, 0.2, n_spans=1),
            _score_row("t4", "bm25", 0.2, 0.4, n_spans=2),
            _score_row("t2", "bm25", 0.0, 0.0, n_spans=0),
            _score_row("t1", "bm25", 0.4, 0.6, n_spans=4),
        ],
    )

    shuffled = mod.compare_methods(
        scores_dir=shuf_scores,
        pool_path=pool_path,
        subset_path=subset_path,
        methods=("semantic", "bm25"),
    )

    assert shuffled == orig


def test_duplicate_score_ids_raise(tmp_path):
    mod = load_compare()
    pool_path, subset_path, scores_dir = _hand_fixture(tmp_path)
    _write_jsonl(
        scores_dir / "semantic.scores.jsonl",
        [
            _score_row("t1", "semantic", 0.0, 0.0, n_spans=0),
            _score_row("t1", "semantic", 0.2, 0.4, n_spans=1),
            _score_row("t3", "semantic", 0.6, 0.6, n_spans=1),
            _score_row("t4", "semantic", 0.8, 1.0, n_spans=1),
        ],
    )
    with pytest.raises(ValueError, match="duplicate"):
        mod.compare_methods(scores_dir, pool_path, subset_path, methods=("semantic", "bm25"))


def test_duplicate_manifest_ids_raise(tmp_path):
    mod = load_compare()
    pool_path, subset_path, scores_dir = _hand_fixture(tmp_path)
    bad_pool = _write_jsonl(tmp_path / "bad_pool.jsonl", _manifest_rows(["t1", "t1", "t2", "t3"]))
    with pytest.raises(ValueError, match="duplicate"):
        mod.compare_methods(scores_dir, bad_pool, subset_path, methods=("semantic", "bm25"))

    bad_sub = _write_jsonl(tmp_path / "bad_sub.jsonl", _manifest_rows(["t2", "t2"]))
    with pytest.raises(ValueError, match="duplicate"):
        mod.compare_methods(scores_dir, pool_path, bad_sub, methods=("semantic", "bm25"))


def test_missing_pool_id_in_scores_raises(tmp_path):
    mod = load_compare()
    pool_path, subset_path, scores_dir = _hand_fixture(tmp_path)
    _write_jsonl(
        scores_dir / "bm25.scores.jsonl",
        [
            _score_row("t1", "bm25", 0.4, 0.6),
            _score_row("t2", "bm25", 0.0, 0.0, n_spans=0),
            _score_row("t4", "bm25", 0.2, 0.4),
        ],
    )
    with pytest.raises(ValueError, match="missing"):
        mod.compare_methods(scores_dir, pool_path, subset_path, methods=("semantic", "bm25"))


def test_extra_unknown_id_in_scores_raises(tmp_path):
    mod = load_compare()
    pool_path, subset_path, scores_dir = _hand_fixture(tmp_path)
    _write_jsonl(
        scores_dir / "bm25.scores.jsonl",
        [
            _score_row("t1", "bm25", 0.4, 0.6),
            _score_row("t2", "bm25", 0.0, 0.0, n_spans=0),
            _score_row("t3", "bm25", 0.2, 0.2),
            _score_row("t4", "bm25", 0.2, 0.4),
            _score_row("t99", "bm25", 0.5, 0.5),
        ],
    )
    with pytest.raises(ValueError, match="unexpected|extra"):
        mod.compare_methods(scores_dir, pool_path, subset_path, methods=("semantic", "bm25"))


def test_subset_id_outside_pool_raises(tmp_path):
    mod = load_compare()
    pool_path, _, scores_dir = _hand_fixture(tmp_path)
    bad_sub = _write_jsonl(tmp_path / "bad_sub.jsonl", _manifest_rows(["t2", "t_missing"]))
    with pytest.raises(ValueError, match="subset"):
        mod.compare_methods(scores_dir, pool_path, bad_sub, methods=("semantic", "bm25"))


def test_wrong_method_identity_raises(tmp_path):
    mod = load_compare()
    pool_path, subset_path, scores_dir = _hand_fixture(tmp_path)
    _write_jsonl(
        scores_dir / "semantic.scores.jsonl",
        [
            _score_row("t1", "semantic", 0.0, 0.0, n_spans=0),
            _score_row("t2", "bm25", 0.2, 0.4),
            _score_row("t3", "semantic", 0.6, 0.6),
            _score_row("t4", "semantic", 0.8, 1.0),
        ],
    )
    with pytest.raises(ValueError, match="method"):
        mod.compare_methods(scores_dir, pool_path, subset_path, methods=("semantic", "bm25"))


def test_ranking_change_detection(tmp_path):
    mod = load_compare()
    pool_path = _write_jsonl(tmp_path / "pool.jsonl", _manifest_rows(["t1", "t2", "t3", "t4"]))
    subset_path = _write_jsonl(tmp_path / "subset.jsonl", _manifest_rows(["t1", "t2"]))
    scores_dir = tmp_path / "scores"
    # Pool means: semantic file_f1=0.6 > bm25=0.4; semantic line_recall=0.6 > bm25=0.4.
    # Subset (t1, t2) means: semantic file_f1=0.2 < bm25=0.6 (flipped!);
    #                        semantic line_recall=0.6 > bm25=0.4 (unchanged).
    _write_jsonl(
        scores_dir / "semantic.scores.jsonl",
        [
            _score_row("t1", "semantic", 0.2, 0.6),
            _score_row("t2", "semantic", 0.2, 0.6),
            _score_row("t3", "semantic", 1.0, 0.6),
            _score_row("t4", "semantic", 1.0, 0.6),
        ],
    )
    _write_jsonl(
        scores_dir / "bm25.scores.jsonl",
        [
            _score_row("t1", "bm25", 0.6, 0.4),
            _score_row("t2", "bm25", 0.6, 0.4),
            _score_row("t3", "bm25", 0.2, 0.4),
            _score_row("t4", "bm25", 0.2, 0.4),
        ],
    )
    results = mod.compare_methods(scores_dir, pool_path, subset_path, methods=("semantic", "bm25"))
    rankings = mod.compare_rankings(results)

    assert rankings["file_f1"]["pool"] == ["semantic", "bm25"]
    assert rankings["file_f1"]["subset"] == ["bm25", "semantic"]
    assert rankings["file_f1"]["changed"] is True
    assert rankings["line_recall"]["pool"] == ["semantic", "bm25"]
    assert rankings["line_recall"]["subset"] == ["semantic", "bm25"]
    assert rankings["line_recall"]["changed"] is False


def test_cli_writes_markdown_report(tmp_path):
    mod = load_compare()
    pool_path, subset_path, scores_dir = _hand_fixture(tmp_path)
    report_path = tmp_path / "reports" / "comparison.md"

    mod.main(
        [
            "--scores-dir",
            str(scores_dir),
            "--pool",
            str(pool_path),
            "--subset",
            str(subset_path),
            "--report",
            str(report_path),
        ]
    )

    text = report_path.read_text()
    assert "Semantic" in text
    assert "BM25" in text
    assert "All 4 (95% interval)" in text
    assert "The 2 subset tasks (95% interval)" in text
    assert "1 of 4 (25.0%)" in text
    assert "1 of 2 (50.0%)" in text
    assert "0.400" in text
    assert "0.500" in text
    assert "0.200" in text
    assert "0.300" in text
    assert "overlapping" in text.lower()


def test_custom_50_task_subset_reports_measured_changes_and_replayable_command(tmp_path):
    mod = load_compare()
    ids = [f"t{i}" for i in range(313)]
    pool = _write_jsonl(tmp_path / "pool.jsonl", _manifest_rows(ids))
    subset = _write_jsonl(tmp_path / "alternate 50.jsonl", _manifest_rows(ids[:50]))
    scores = tmp_path / "scores"
    methods = ["bm25", "semantic"]
    for method in methods:
        rows = []
        for i, iid in enumerate(ids):
            score = float(i < 50) if method == "semantic" else float(i >= 50)
            rows.append(_score_row(iid, method, score, score, int(score > 0)))
        _write_jsonl(scores / f"{method}.scores.jsonl", rows)

    report = tmp_path / "report.md"
    args = ["--scores-dir", str(scores), "--pool", str(pool), "--subset", str(subset),
            "--report", str(report), "--methods", *methods, "--n-resamples", "100", "--seed", "7"]
    mod.main(args)
    result = report.read_text()
    assert "all three methods" not in result
    assert "CodeScout (Part 4 ref)" not in result
    assert "identical bootstrap intervals" not in result
    assert "+0.840" in result and "-0.840" in result
    assert "| Line recall | BM25 > Semantic | Semantic > BM25 | Yes |" in result
    command = next(line for line in result.splitlines() if line.startswith("uv run python "))
    mod.main(shlex.split(command)[4:])
    assert report.read_text() == result
