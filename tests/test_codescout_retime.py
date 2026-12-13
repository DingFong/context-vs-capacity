"""The CodeScout re-timing driver (decision 0017), run against a stand-in for the fork's runner."""

import importlib.util
import json
import sys
from pathlib import Path

from cvc.cost import VllmMetricsSnapshot

DRIVER = Path(__file__).parent.parent / "infra/insomnia/codescout-retime-l40s-50/run_codescout_timed.py"

# Stand-in for the fork's run_infer: writes the row the real runner would, in a nested output directory.
# `t-error` goes to output_errors.jsonl as the fork does; `t-short` reports a wall time below its GPU time;
# `t-overflow` and `t-conv` end in a conversation error (context window exceeded; server unavailable).
FAKE_RUNNER = """
import json, pathlib, sys
a = sys.argv
iid = pathlib.Path(a[a.index("--select") + 1]).read_text().strip()
out = pathlib.Path(a[a.index("--output-dir") + 1]) / "dataset" / "model_maxiter_15"
out.mkdir(parents=True)
codes = {"t-overflow": "LLMContextWindowExceedError", "t-conv": "LLMServiceUnavailableError"}
history = [{"kind": "ConversationErrorEvent", "code": codes[iid]}] if iid in codes else []
row = {"instance_id": iid, "error": "boom" if iid == "t-error" else None, "history": history,
       "test_result": {"raw_prediction": "[]", "wall_time_seconds": 5.0 if iid == "t-short" else 40.0, "num_steps": 4}}
(out / ("output_errors.jsonl" if row["error"] else "output.jsonl")).write_text(json.dumps(row) + "\\n")
"""


def _setup(tmp_path, ids):
    spec = importlib.util.spec_from_file_location("run_codescout_timed", DRIVER)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    fork = tmp_path / "fork"
    (fork / "benchmarks/agentic_code_search").mkdir(parents=True, exist_ok=True)
    (fork / "benchmarks/agentic_code_search/run_infer.py").write_text(FAKE_RUNNER)
    pool = tmp_path / "pool.jsonl"
    pool.write_text("".join(json.dumps({"original_inst_id": i}) + "\n" for i in ids))
    return driver, fork, pool


def test_each_task_gets_its_own_gpu_seconds_and_unusable_tasks_are_set_aside(tmp_path, monkeypatch):
    driver, fork, pool = _setup(tmp_path, ["t-1", "t-error", "t-short", "t-2"])
    # (request-time sum, request count) read before and after each of the four tasks, in order
    snaps = iter([(100.0, 0.0), (112.5, 3.0), (112.5, 3.0), (120.0, 5.0), (120.0, 5.0), (132.5, 8.0),
                  (132.5, 8.0), (145.0, 11.0)])
    monkeypatch.setattr(driver, "fetch_vllm_metrics", lambda _url: VllmMetricsSnapshot(*next(snaps)))
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["x", "--pool", str(pool), "--fork-dir", str(fork), "--llm-config", str(pool),
                                      "--base-url", "http://unused", "--workspace-base-dir", str(tmp_path / "ws"),
                                      "--out-dir", str(out)])
    assert driver.main() == 1  # two of four tasks have no usable measurement

    timing = [json.loads(x) for x in (out / "timing.jsonl").read_text().splitlines()]
    assert [(r["instance_id"], r["gpu_s"], r["requests"], r["wall_time_seconds"]) for r in timing] == [
        ("t-1", 12.5, 3, 40.0), ("t-2", 12.5, 3, 40.0)]
    assert [json.loads(x)["instance_id"] for x in (out / "output.jsonl").read_text().splitlines()] == ["t-1", "t-2"]
    failures = {r["instance_id"]: r["status"] for r in map(json.loads, (out / "failures.jsonl").read_text().splitlines())}
    assert failures == {"t-error": "fork_error", "t-short": "gpu_s_outside_wall_time"}


def test_rerun_skips_timed_tasks(tmp_path, monkeypatch):
    driver, fork, pool = _setup(tmp_path, ["t-1", "t-2"])
    out = tmp_path / "out"
    out.mkdir()
    (out / "timing.jsonl").write_text(json.dumps({"instance_id": "t-1", "gpu_s": 9.0, "wall_time_seconds": 30.0}) + "\n")
    snaps = iter([(100.0, 0.0), (112.5, 3.0)])  # exactly one task may read the server
    monkeypatch.setattr(driver, "fetch_vllm_metrics", lambda _url: VllmMetricsSnapshot(*next(snaps)))
    monkeypatch.setattr(sys, "argv", ["x", "--pool", str(pool), "--fork-dir", str(fork), "--llm-config", str(pool),
                                      "--base-url", "http://unused", "--workspace-base-dir", str(tmp_path / "ws"),
                                      "--out-dir", str(out)])
    assert driver.main() == 0
    assert [(r["instance_id"], r["gpu_s"]) for r in map(json.loads, (out / "timing.jsonl").read_text().splitlines())] == [
        ("t-1", 9.0), ("t-2", 12.5)]


def test_context_overflow_is_a_timed_empty_answer_and_other_conversation_errors_are_set_aside(tmp_path, monkeypatch):
    # Running out of context is the model's own outcome (Stage 1 kept such tasks as empty answers, decision
    # 0010): setting it aside and re-running until it answers would keep only the lucky samples.
    driver, fork, pool = _setup(tmp_path, ["t-overflow", "t-conv"])
    snaps = iter([(100.0, 0.0), (112.5, 3.0), (112.5, 3.0), (120.0, 5.0)])
    monkeypatch.setattr(driver, "fetch_vllm_metrics", lambda _url: VllmMetricsSnapshot(*next(snaps)))
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["x", "--pool", str(pool), "--fork-dir", str(fork), "--llm-config", str(pool),
                                      "--base-url", "http://unused", "--workspace-base-dir", str(tmp_path / "ws"),
                                      "--out-dir", str(out)])
    assert driver.main() == 1

    timing = [json.loads(x) for x in (out / "timing.jsonl").read_text().splitlines()]
    assert [(r["instance_id"], r["status"], r["context_overflow"], r["gpu_s"]) for r in timing] == [
        ("t-overflow", "ok", True, 12.5)]
    assert [json.loads(x)["instance_id"] for x in (out / "output.jsonl").read_text().splitlines()] == ["t-overflow"]
    failures = {r["instance_id"]: r["status"] for r in map(json.loads, (out / "failures.jsonl").read_text().splitlines())}
    assert failures == {"t-conv": "conversation_error"}
