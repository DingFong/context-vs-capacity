"""T10 CodeScout adapter: CodeScout's located files/classes/functions -> ranked line ranges.

tests/fixtures/codescout_out.json is hand-made in the fork's output.jsonl shape until a real
CodeScout-4B run replaces it.
"""

import json
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from cvc.bundle import Span
from cvc.contract import validate_ranked_line
from cvc.methods.codescout import load_locations, locations_to_spans, main, make_retrieve
from cvc.tasks import IssueInput

FIXTURE = Path(__file__).parent.parent / "fixtures" / "codescout_out.json"


def loc(file, class_name=None, function_name=None):
    return {"file": file, "class_name": class_name, "function_name": function_name}


def test_function_location_expands_to_body(tiny_repo):
    assert locations_to_spans([loc("frob/parser.py", function_name="parse_frobnicator")], tiny_repo) == [
        Span("frob/parser.py", 4, 10)
    ]


def test_methods_and_classes_resolve_through_ast(tiny_repo):
    spans = locations_to_spans([
        loc("frob/parser.py", "FrobParser", "parse"),
        loc("frob/parser.py", "", "FrobParser.parse"),  # seen in real output: class folded into function_name
        loc("frob/parser.py", "FrobParser"),
    ], tiny_repo)
    assert spans == [Span("frob/parser.py", 14, 15), Span("frob/parser.py", 14, 15), Span("frob/parser.py", 13, 15)]


METHODS = "def top():\n    pass\n\nclass A:\n    def run(self):\n        pass\n\n    def dup(self):\n        pass\n\nclass B:\n    def dup(self):\n        pass\n"


def test_unqualified_method_resolves_only_when_unique(tmp_path):
    # Real output omits the class (e.g. "_convert_data_to_col" for Table._convert_data_to_col). Decision 0009.
    (tmp_path / "m.py").write_text(METHODS)
    spans = locations_to_spans([loc("m.py", "", "run"), loc("m.py", "", "dup"), loc("m.py", "", "top")], tmp_path)
    assert spans == [Span("m.py", 5, 6), Span("m.py", 1, 2)]  # dup is ambiguous: skipped


def test_strict_names_skip_unqualified_methods(tmp_path):
    (tmp_path / "m.py").write_text(METHODS)
    spans = locations_to_spans([loc("m.py", "", "run"), loc("m.py", "", "top")], tmp_path, strict=True)
    assert spans == [Span("m.py", 1, 2)]


NAMES = 'X_RE = 1\nLIMIT: int = 5\n\nclass Base:\n    def make(self):\n        pass\n\nclass Child(Base):\n    kind = "c"\n\nclass Avg:\n    pass\n'


def test_module_and_class_level_assignments_resolve(tmp_path):
    # Real output names globals such as django's `standard_duration_re`. Decision 0009.
    (tmp_path / "n.py").write_text(NAMES)
    spans = locations_to_spans([loc("n.py", "", "X_RE"), loc("n.py", "", "LIMIT"), loc("n.py", "Child", "kind")], tmp_path)
    assert spans == [Span("n.py", 1, 1), Span("n.py", 2, 2), Span("n.py", 9, 9)]


def test_nested_and_conditional_definitions_resolve(tmp_path):
    # Real output: django's `trim_punctuation`, defined inside `urlize`.
    src = "try:\n    import x\nexcept ImportError:\n    def fallback():\n        pass\n\ndef urlize(text):\n    def trim_punctuation(s):\n        return s\n    return text\n"
    (tmp_path / "c.py").write_text(src)
    spans = locations_to_spans([loc("c.py", "", "fallback"), loc("c.py", "", "trim_punctuation")], tmp_path)
    assert spans == [Span("c.py", 4, 5), Span("c.py", 8, 9)]


def test_class_name_repeated_as_function_is_the_class(tmp_path):
    (tmp_path / "n.py").write_text(NAMES)
    assert locations_to_spans([loc("n.py", "Avg", "Avg")], tmp_path) == [Span("n.py", 11, 12)]


def test_wrong_class_resolves_to_the_unique_method_of_that_name(tmp_path):
    # Real output: HttpResponse.make_bytes, which is defined on HttpResponseBase.
    (tmp_path / "n.py").write_text(NAMES)
    assert locations_to_spans([loc("n.py", "Child", "make")], tmp_path) == [Span("n.py", 5, 6)]
    assert locations_to_spans([loc("n.py", "Child", "make")], tmp_path, strict=True) == []


def test_file_only_location_is_whole_file(tiny_repo):
    assert locations_to_spans([loc("./frob/utils.py")], tiny_repo) == [Span("frob/utils.py", 1, 9)]


def test_preserves_codescout_order_when_present(tiny_repo):
    spans = locations_to_spans([
        loc("frob/utils.py", function_name="normalize_name"),
        loc("frob/parser.py", function_name="parse_frobnicator"),
        loc("frob/cache.py", function_name="memoize"),
    ], tiny_repo)
    assert [(s.file, s.start_line) for s in spans] == [
        ("frob/utils.py", 8), ("frob/parser.py", 4), ("frob/cache.py", 6)
    ]


def test_unknown_symbol_skipped_not_crash(tiny_repo):
    spans = locations_to_spans([
        loc("frob/parser.py", function_name="no_such_function"),
        loc("frob/parser.py", "NoSuchClass", "no_such_method"),
        loc("frob/missing.py", function_name="x"),
        loc("frob/missing.py"),
        loc("/etc/passwd"),
        loc("../outside.py"),
        loc(""),
        loc("frob/cache.py", function_name="memoize"),
    ], tiny_repo)
    assert spans == [Span("frob/cache.py", 6, 11)]


def test_loads_fork_output_and_published_rollouts(tmp_path):
    expected = [loc("frob/parser.py", None, "parse_frobnicator"), loc("frob/parser.py", "FrobParser", "parse")]
    # The fixture has no event history, so its run is taken to have had the GPU to itself.
    assert load_locations(FIXTURE) == {"org__tiny-1": {"locations": expected, "latency_s": 12.5, "gpu_s": 12.5}}

    # OpenHands/CodeScout_Eval_Rollouts rows: the last localization_finish call holds the answer.
    def call(name, args):
        return {"function": {"name": name, "arguments": json.dumps(args)}}

    rows = [
        {"instance_id": "org__tiny-1",
         "chat_messages": {"messages": [
             {"role": "assistant", "tool_calls": [call("terminal", {"command": "rg parse"})]},
             {"role": "assistant", "tool_calls": [call("localization_finish", {"locations": expected})]},
         ]},
         "metrics": {"response_latencies": [{"latency": 1.5}, {"latency": 2.0}]}},
        {"instance_id": "org__tiny-2",
         "chat_messages": {"messages": [{"role": "assistant", "tool_calls": None}]},
         "metrics": {"response_latencies": []}},
    ]
    path = tmp_path / "rollouts.parquet"
    pq.write_table(pa.Table.from_pylist(rows), path)
    assert load_locations(path) == {
        "org__tiny-1": {"locations": expected, "latency_s": 3.5, "gpu_s": 3.5},
        "org__tiny-2": {"locations": [], "latency_s": 0.0, "gpu_s": 0.0},
    }


def test_fork_gpu_seconds_are_batch_wall_time_over_tasks(tmp_path):
    # Spec §4.6: GPU-seconds per task = GPU wall time of a batch / tasks in it. Two workers share
    # the GPU from 10:00:00 to 10:01:00 (60 s, 2 tasks); a task run alone a day later is its own batch.
    def row(iid, start, end, wall):
        return {"instance_id": iid, "history": [{"timestamp": start}, {"timestamp": end}],
                "test_result": {"raw_prediction": "[]", "wall_time_seconds": wall}}

    path = tmp_path / "output.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in [
        row("a", "2026-11-06T10:00:00", "2026-11-06T10:00:40", 40.0),
        row("b", "2026-11-06T10:00:10", "2026-11-06T10:01:00", 50.0),
        row("c", "2026-11-07T09:00:00", "2026-11-07T09:00:30", 30.0),
    ]))
    assert {k: (v["latency_s"], v["gpu_s"]) for k, v in load_locations(path).items()} == {
        "a": (40.0, 30.0), "b": (50.0, 30.0), "c": (30.0, 30.0)}


def test_timing_batch_rate_applies_to_every_task(tmp_path):
    # A batch that hung did not hold the fixed concurrency (spec §4.6), so its GPU time is not the
    # method's cost: --timing-batch N gives every task batch N's rate. Batch 0 (a, b): 300 s / 2 = 150 s,
    # stretched by a hang; batch 1 (c, d): 60 s / 2 = 30 s. Latency stays each task's own wall time.
    def row(iid, start, end, wall):
        return {"instance_id": iid, "history": [{"timestamp": start}, {"timestamp": end}],
                "test_result": {"raw_prediction": "[]", "wall_time_seconds": wall}}

    path = tmp_path / "output.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in [
        row("a", "2026-11-06T10:00:00", "2026-11-06T10:00:40", 40.0),
        row("b", "2026-11-06T10:00:10", "2026-11-06T10:05:00", 290.0),
        row("c", "2026-11-08T02:00:00", "2026-11-08T02:00:50", 50.0),
        row("d", "2026-11-08T02:00:10", "2026-11-08T02:01:00", 50.0),
    ]))
    assert {k: (v["latency_s"], v["gpu_s"]) for k, v in load_locations(path, timing_batch=1).items()} == {
        "a": (40.0, 30.0), "b": (290.0, 30.0), "c": (50.0, 30.0), "d": (50.0, 30.0)}


def test_output_matches_contract(make_issue, tiny_repo, to_line):
    retrieve = make_retrieve(load_locations(FIXTURE))
    line = to_line(retrieve(make_issue("parse_frobnicator crashes on lines without '='"), tiny_repo))
    validate_ranked_line(line)
    assert line["spans"][0] == {"file": "frob/parser.py", "start_line": 4, "end_line": 10}
    assert line["gpu_s"] == 12.5


def test_task_without_codescout_output_gets_no_spans(tiny_repo):
    issue = IssueInput("cb-x", "org__unknown-9", "org/tiny", "unused", "0" * 40, "text")
    assert make_retrieve({})(issue, tiny_repo) == ([], 0.0, 0.0)


def _fork_output(tmp_path, walls):
    path = tmp_path / "output.jsonl"
    path.write_text("".join(json.dumps(
        {"instance_id": iid, "history": [{"timestamp": "2026-12-13T10:00:00"}, {"timestamp": "2026-12-13T10:00:40"}],
         "test_result": {"raw_prediction": "[]", "wall_time_seconds": wall}}) + "\n" for iid, wall in walls.items()))
    return path


def test_timing_file_gives_each_task_its_measured_gpu_seconds(tmp_path):
    # Decision 0017 re-timing runs one task at a time and reads vLLM's /metrics before and after it, so
    # each task has its own measured GPU-seconds. They replace the batch rate; latency stays the wall time.
    path = _fork_output(tmp_path, {"a": 40.0, "b": 50.0})
    timing = tmp_path / "timing.jsonl"
    timing.write_text('{"instance_id": "a", "gpu_s": 12.0}\n{"instance_id": "b", "gpu_s": 20.5}\n')
    assert {k: (v["latency_s"], v["gpu_s"]) for k, v in load_locations(path, timing_file=timing).items()} == {
        "a": (40.0, 12.0), "b": (50.0, 20.5)}


def test_timing_file_must_cover_every_task(tmp_path):
    # A task with no measurement must stop the conversion, not keep the batch rate or become 0.
    path = _fork_output(tmp_path, {"a": 40.0, "b": 50.0})
    timing = tmp_path / "timing.jsonl"
    timing.write_text('{"instance_id": "a", "gpu_s": 12.0}\n')
    with pytest.raises(ValueError, match="b"):
        load_locations(path, timing_file=timing)


def test_timing_file_rejects_gpu_seconds_outside_the_task_wall_time(tmp_path):
    # At one task at a time, the server's processing time for a task cannot exceed that task's wall
    # time and cannot be 0 for a task that ran. Either means the measurement was attributed wrongly.
    path = _fork_output(tmp_path, {"a": 40.0})
    timing = tmp_path / "timing.jsonl"
    for bad in (41.0, 0.0):
        timing.write_text(json.dumps({"instance_id": "a", "gpu_s": bad}) + "\n")
        with pytest.raises(ValueError, match="a"):
            load_locations(path, timing_file=timing)


def test_cli_latency_includes_the_agent_run(tmp_path):
    line = _run_cli(tmp_path)
    assert 12.5 <= line["latency_s"] < 13.5 and line["gpu_s"] == 12.5


def _run_cli(tmp_path):
    src = tmp_path / "src"
    shutil.copytree(Path(__file__).parent.parent / "fixtures" / "tinyrepo", src)
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "init"]):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=src, check=True)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, check=True, capture_output=True, text=True).stdout.strip()
    pool = tmp_path / "pool.jsonl"
    pool.write_text(json.dumps(asdict(IssueInput("cb-1", "org__tiny-1", "org/tiny", str(src), sha, "x"))) + "\n")
    out = tmp_path / "codescout.ranked.jsonl"
    main(["--locations", str(FIXTURE), "--pool", str(pool), "--repos-dir", str(tmp_path / "repos"), "--out", str(out)])
    (line,) = [json.loads(x) for x in out.read_text().splitlines()]
    return line


def test_cli_writes_ranked_lines(tmp_path):
    line = _run_cli(tmp_path)
    assert line["instance_id"] == "cb-1"
    assert line["spans"] == [{"file": "frob/parser.py", "start_line": 4, "end_line": 10},
                             {"file": "frob/parser.py", "start_line": 14, "end_line": 15}]
