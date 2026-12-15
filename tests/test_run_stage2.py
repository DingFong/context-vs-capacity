"""Tests for scripts/run_stage2.py: preparing prompts/configs and recording W1 RunRecords."""

from __future__ import annotations

import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest

from cvc.bundle import Bundle, Span, bundle_to_json
from cvc.cost import estimate_peak_mem_gb, load_records

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "run_stage2.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("run_stage2", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_prepare_generates_pilot_prompts_instances_and_4096_llm_configs(tmp_path: Path) -> None:
    mod = _load_module()
    subset = Path(__file__).resolve().parents[1] / "data" / "subset50.jsonl"
    out_dir = tmp_path / "g3"

    rc = mod.main(
        [
            "prepare",
            "--subset",
            str(subset),
            "--condition",
            "tool",
            "--limit",
            "5",
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc == 0

    instances = [line.strip() for line in (out_dir / "instances.txt").read_text().splitlines() if line.strip()]
    assert len(instances) == 5
    assert instances[0] == "sympy__sympy-15875"

    prompts = [json.loads(line) for line in (out_dir / "tool.prompts.jsonl").read_text().splitlines() if line.strip()]
    assert len(prompts) == 5
    assert prompts[0]["instance_id"] == "sympy__sympy-15875"
    assert prompts[0]["condition"] == "tool"

    cfg_4b = json.loads((out_dir / "llm_4b_l40s.json").read_text())
    cfg_30b = json.loads((out_dir / "llm_30b_fp8_l40s.json").read_text())
    assert cfg_4b["max_output_tokens"] == 4096
    assert cfg_30b["max_output_tokens"] == 4096
    assert cfg_4b["base_url"] == "http://172.17.0.1:8000/v1"
    assert "Qwen3-4B-Instruct-2507" in cfg_4b["model"]
    assert "Qwen3-Coder-30B-A3B-Instruct-FP8" in cfg_30b["model"]


def test_record_builds_run_record_from_openhands_metrics_and_report(tmp_path: Path) -> None:
    mod = _load_module()
    oh_out = tmp_path / "output.jsonl"
    oh_row = {
        "instance_id": "sympy__sympy-15875",
        "error": None,
        "test_result": {"git_patch": "diff --git a/a.py b/a.py\n"},
        "metrics": {
            "accumulated_token_usage": {"prompt_tokens": 12000, "completion_tokens": 900},
            "token_usages": [
                {"prompt_tokens": 4000, "completion_tokens": 300},
                {"prompt_tokens": 8000, "completion_tokens": 600},
            ],
        },
        "history": [
            {"id": 1, "source": "agent", "action": "run", "timestamp": "2026-12-02T01:00:00Z"},
            {"id": 2, "source": "environment", "observation": "run", "cause": 1, "timestamp": "2026-12-02T01:00:10Z"},
            {"id": 3, "source": "agent", "action": "finish", "timestamp": "2026-12-02T01:00:25Z"},
        ],
    }
    oh_out.write_text(json.dumps(oh_row) + "\n")

    m_before = tmp_path / "before.prom"
    m_before.write_text(
        'vllm:request_inference_time_seconds_sum{model_name="m"} 10.0\n'
        'vllm:request_inference_time_seconds_count{model_name="m"} 2.0\n'
        'vllm:request_prefill_time_seconds_sum{model_name="m"} 3.0\n'
        'vllm:request_decode_time_seconds_sum{model_name="m"} 7.0\n'
        'vllm:request_queue_time_seconds_sum{model_name="m"} 0.0\n'
    )
    m_after = tmp_path / "after.prom"
    m_after.write_text(
        'vllm:request_inference_time_seconds_sum{model_name="m"} 25.0\n'
        'vllm:request_inference_time_seconds_count{model_name="m"} 4.0\n'
        'vllm:request_prefill_time_seconds_sum{model_name="m"} 6.0\n'
        'vllm:request_decode_time_seconds_sum{model_name="m"} 19.0\n'
        'vllm:request_queue_time_seconds_sum{model_name="m"} 0.2\n'
    )

    report = tmp_path / "report.json"
    report.write_text(json.dumps({"sympy__sympy-15875": {"resolved": True}}))

    bundles_path = tmp_path / "codescout.bundles.jsonl"
    # Keyed by ContextBench instance_id (different from OpenHands original_inst_id).
    b = Bundle(
        "SWE-Bench-Verified__python__maintenance__bugfix__01aef133",
        "codescout",
        [Span("a.py", 1, 2, "x=1\n")],
        512,
        30.0,
        14.75,
    )
    bundles_path.write_text(json.dumps(bundle_to_json(b)) + "\n")

    subset = Path(__file__).resolve().parents[1] / "data" / "subset50.jsonl"
    out_records = tmp_path / "records.jsonl"
    rc = mod.main(
        [
            "record",
            "--output",
            str(oh_out),
            "--solver",
            "4b",
            "--condition",
            "codescout",
            "--wall-s",
            "40.0",
            "--setup-s",
            "5.0",
            "--metrics-before",
            str(m_before),
            "--metrics-after",
            str(m_after),
            "--report",
            str(report),
            "--bundles",
            str(bundles_path),
            "--subset",
            str(subset),
            "--out",
            str(out_records),
        ]
    )
    assert rc == 0
    recs = load_records(out_records)
    assert len(recs) == 1
    r = recs[0]
    assert r.instance_id == "sympy__sympy-15875"
    assert r.resolved is True
    assert r.status == "ok"
    assert r.gpu_s == pytest.approx(15.0)
    assert r.retrieval_gpu_s == pytest.approx(14.75)
    assert r.bundle_tokens == 512
    assert r.tool_time_s == pytest.approx(10.0)
    assert r.other_time_s == pytest.approx(15.0)
    assert r.in_tokens == 12000
    assert r.out_tokens == 900
    assert r.longest_request_tokens == 8600
    assert r.steps == 2
    assert r.serving_config["gpu"] == "L40S"
    assert r.serving_config["max_output_tokens"] == 4096


def test_record_official_summary_by_task_and_infra_precedence(tmp_path):
    outcomes = {
        "resolved_ids": ["solved", "dropped"],
        "unresolved_ids": ["failed"],
        "empty_patch_ids": ["empty"],
    }
    log = tmp_path / "output.jsonl"
    rows = [{"instance_id": name, "history": [{"action": "read"}]} for name in
            ("solved", "failed", "empty", "dropped")]
    rows[-1]["history"].append({
        "kind": "ConversationErrorEvent", "source": "environment",
        "code": "LLM_SERVICE_UNAVAILABLE", "detail": "litellm.APIConnectionError",
    })
    log.write_text("".join(json.dumps(row) + "\n" for row in rows))
    report = tmp_path / "aggregate.json"
    report.write_text(json.dumps(outcomes))
    out = tmp_path / "records.jsonl"
    _load_module().main(["record", "--output", str(log), "--solver", "4b",
                         "--condition", "tool", "--wall-s", "20",
                         "--report", str(report), "--out", str(out)])
    assert {r.instance_id: r.resolved for r in load_records(out)} == {
        "solved": True, "failed": False, "empty": False, "dropped": None,
    }


@pytest.mark.parametrize("report", [
    {"resolved_ids": [], "unresolved_ids": [], "error_ids": ["task"]},
    {"resolved_ids": [], "unresolved_ids": [], "incomplete_ids": ["task"]},
    {"resolved_ids": ["other"], "unresolved_ids": []},
    {"resolved_ids": ["task"], "unresolved_ids": ["task"]},
    {"resolved_ids": "task", "unresolved_ids": []},
    {"task": {"resolved": "false"}},
    {"task": {"resolved": False, "error": "Modal client closed"}},
])
def test_record_rejects_missing_or_ambiguous_score(tmp_path, report):
    log = tmp_path / "output.jsonl"
    log.write_text(json.dumps({"instance_id": "task", "history": [{"action": "read"}]}))
    score = tmp_path / "report.json"
    score.write_text(json.dumps(report))
    out = tmp_path / "records.jsonl"
    with pytest.raises(ValueError):
        _load_module().main(["record", "--output", str(log), "--solver", "4b",
                             "--condition", "tool", "--wall-s", "10",
                             "--report", str(score), "--out", str(out)])
    assert not out.exists()


def test_record_checks_the_prepared_issue_against_the_captured_instruction(tmp_path):
    mod = _load_module()
    text = "<seed_context>\nexample.py:5\n</seed_context>\n\nFix rounding."
    prompts = tmp_path / "oracle.prompts.jsonl"
    prompts.write_text(json.dumps({"instance_id": "task", "condition": "oracle",
                                  "problem_statement": text}))
    output = tmp_path / "output.jsonl"
    out = tmp_path / "records.jsonl"
    argv = ["record", "--output", str(output), "--solver", "4b", "--condition", "oracle",
            "--wall-s", "2", "--prompts", str(prompts), "--out", str(out)]
    for actual in ("Fix rounding.", text):
        output.write_text(json.dumps({"instance_id": "task", "history": [{"action": "read"}],
                                      "instruction": f"Intro\n<issue_description>\n{actual}\n</issue_description>\nEnd"}))
        if actual != text:
            with pytest.raises(ValueError, match="instruction"):
                mod.main(argv)
            assert not out.exists()
        else:
            assert mod.main(argv) == 0
    assert load_records(out)[0].condition == "oracle"


def test_native_stats_keep_the_largest_turn_not_the_sum_or_last_turn():
    history: list[dict[str, object]] = [
        {"kind": "ConversationStateUpdateEvent", "key": "stats", "value": None},
        {"kind": "ConversationStateUpdateEvent", "key": "stats", "value": {}},
    ]
    for prompt, completion, turn in [(700, 100, 800), (1900, 140, 1240), (2100, 160, 220)]:
        usage = {"prompt_tokens": prompt, "completion_tokens": completion, "per_turn_token": turn}
        history.append({
            "kind": "ConversationStateUpdateEvent", "key": "stats",
            "value": {"usage_to_metrics": {"default": {"accumulated_token_usage": usage}}},
        })
    row = {"history": history, "metrics": {"accumulated_token_usage": usage}}
    assert _load_module()._extract_openhands_usage(row)[:3] == (2100, 160, 1240)


def test_record_rejects_missing_bundle_when_bundles_flag_is_passed(tmp_path):
    log = tmp_path / "output.jsonl"
    log.write_text(json.dumps({"instance_id": "sympy__sympy-15875", "history": [{"action": "read"}]}))
    bundles = tmp_path / "semantic.bundles.jsonl"
    bundles.write_text(
        json.dumps(
            {
                "instance_id": "SWE-Bench-Verified__python__other",
                "method": "semantic",
                "spans": [],
                "n_tokens": 0,
                "latency_s": 1.0,
                "gpu_s": 2.5,
            }
        )
        + "\n"
    )
    out = tmp_path / "records.jsonl"
    with pytest.raises(ValueError, match="no bundle found"):
        _load_module().main(
            [
                "record",
                "--output",
                str(log),
                "--solver",
                "4b",
                "--condition",
                "semantic",
                "--wall-s",
                "10",
                "--bundles",
                str(bundles),
                "--out",
                str(out),
            ]
        )
    assert not out.exists()


def test_record_detects_context_limit_from_conversation_error_event(tmp_path):
    log = tmp_path / "output.jsonl"
    log.write_text(
        json.dumps(
            {
                "instance_id": "sympy__sympy-15875",
                "error": None,
                "history": [
                    {"action": "read"},
                    {
                        "kind": "ConversationErrorEvent",
                        "source": "environment",
                        "code": "ContextWindowExceededError",
                        "detail": "This model's maximum context length is 65536 tokens.",
                    },
                ],
            }
        )
        + "\n"
    )
    out = tmp_path / "records.jsonl"
    assert _load_module().main(
        [
            "record",
            "--output",
            str(log),
            "--solver",
            "4b",
            "--condition",
            "tool",
            "--wall-s",
            "15",
            "--out",
            str(out),
        ]
    ) == 0
    (rec,) = load_records(out)
    assert rec.status == "context_limit"


def test_record_labels_the_pinned_forks_step_limit_event_as_max_steps(tmp_path):
    # Seen on 2026-12-14 (4B semantic, django__django-15930, 100 action events): the pinned OpenHands
    # fork ends a run at the step limit with this event, which was recorded as `crash`.
    log = tmp_path / "output.jsonl"
    log.write_text(
        json.dumps(
            {
                "instance_id": "django__django-15930",
                "error": None,
                "history": [
                    {"action": "read"},
                    {
                        "kind": "ConversationErrorEvent",
                        "source": "environment",
                        "code": "MaxIterationsReached",
                        "detail": "Agent reached maximum iterations limit (100).",
                    },
                ],
            }
        )
        + "\n"
    )
    out = tmp_path / "records.jsonl"
    args = ["record", "--output", str(log), "--solver", "4b", "--condition", "tool", "--wall-s", "15", "--out", str(out)]
    assert _load_module().main(args) == 0
    (rec,) = load_records(out)
    assert rec.status == "max_steps"


def _prom(requests: float, gpu_s: float, prompt_tokens: float | None = None, generation_tokens: float | None = None) -> str:
    text = (
        f'vllm:request_inference_time_seconds_sum{{model_name="m"}} {gpu_s}\n'
        f'vllm:request_inference_time_seconds_count{{model_name="m"}} {requests}\n'
    )
    if prompt_tokens is not None:
        text += f'vllm:request_prompt_tokens_sum{{model_name="m"}} {prompt_tokens}\n'
    if generation_tokens is not None:
        text += f'vllm:request_generation_tokens_sum{{model_name="m"}} {generation_tokens}\n'
    return text


def _run_without_events_in_the_output_row(tmp_path: Path, *, archive_prompt_tokens: int | None) -> list[str]:
    """Files of one run whose `output.jsonl` row kept only the first three events and no token usage.

    Seen on 2026-12-15 on nine 4B runs (three Django tasks in each of codescout, semantic and oracle):
    the server had answered requests, and the harness's conversation archive next to `output.jsonl`
    held every event and the final token counts. `archive_prompt_tokens=None` leaves the archive out.
    """
    inst = "django__django-15569"
    first_events = [
        {"kind": "SystemPromptEvent", "id": "e0", "source": "agent", "timestamp": "2026-12-15T01:00:00"},
        {"kind": "ConversationStateUpdateEvent", "id": "e1", "source": "environment", "key": "full_state", "value": {}},
        {"kind": "MessageEvent", "id": "e2", "source": "user", "timestamp": "2026-12-15T01:00:01"},
    ]
    row = {
        "instance_id": inst,
        "error": None,
        "test_result": {"git_patch": "diff --git a/a.py b/a.py\n"},
        "metrics": {"accumulated_token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "per_turn_token": 0}},
        "history": first_events,
    }
    out_dir = tmp_path / "infer"
    out_dir.mkdir()
    (out_dir / "output.jsonl").write_text(json.dumps(row) + "\n")

    def stats(prompt: int, completion: int, turn: int) -> dict:
        usage = {"prompt_tokens": prompt, "completion_tokens": completion, "per_turn_token": turn}
        return {"usage_to_metrics": {"default": {"accumulated_token_usage": usage}}}

    if archive_prompt_tokens is not None:
        events = [
            first_events[0],
            first_events[2],
            {"kind": "ActionEvent", "id": "a1", "source": "agent", "timestamp": "2026-12-15T01:00:05",
             "tool_name": "terminal", "action": {"kind": "TerminalAction"}},
            {"kind": "ObservationEvent", "id": "o1", "source": "environment", "timestamp": "2026-12-15T01:00:09",
             "action_id": "a1", "observation": {"kind": "TerminalObservation"}},
            {"kind": "ConversationStateUpdateEvent", "id": "s1", "source": "environment", "key": "stats",
             "value": stats(700, 30, 730)},
            # A tool call that failed validation: the archive stores this event without an `action` key.
            {"kind": "ActionEvent", "id": "a2", "source": "agent", "timestamp": "2026-12-15T01:00:12", "tool_name": "grep"},
            {"kind": "AgentErrorEvent", "id": "x2", "source": "agent", "timestamp": "2026-12-15T01:00:12"},
            {"kind": "ConversationStateUpdateEvent", "id": "s2", "source": "environment", "key": "stats",
             "value": stats(1200, 50, 520)},
            {"kind": "ConversationErrorEvent", "id": "c1", "source": "environment", "code": "MaxIterationsReached",
             "detail": "Agent reached maximum iterations limit (100)."},
        ]  # fmt: skip
        members = {f"workspace/conversations/abc/events/event-{i:05d}-{e['id']}.json": json.dumps(e) for i, e in enumerate(events)}
        members["workspace/conversations/abc/base_state.json"] = json.dumps({"stats": stats(archive_prompt_tokens, 50, 520)})
        members["workspace/bash_events/bash_output_a9f1a917.txt"] = "not JSON"
        (out_dir / "conversations").mkdir()
        with tarfile.open(out_dir / "conversations" / f"{inst}.tar.gz", "w:gz") as tf:
            for name, text in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(text.encode())
                tf.addfile(info, io.BytesIO(text.encode()))

    (tmp_path / "before.prom").write_text(_prom(4, 10.0, prompt_tokens=5000, generation_tokens=100))
    (tmp_path / "after.prom").write_text(_prom(6, 13.5, prompt_tokens=6200, generation_tokens=150))
    return [
        "record", "--output", str(out_dir / "output.jsonl"), "--solver", "4b", "--condition", "tool", "--wall-s", "30",
        "--metrics-before", str(tmp_path / "before.prom"), "--metrics-after", str(tmp_path / "after.prom"),
        "--out", str(tmp_path / "records.jsonl"),
    ]  # fmt: skip


def test_record_reads_usage_and_events_from_the_conversation_archive_when_the_output_row_has_none(tmp_path, capsys):
    args = _run_without_events_in_the_output_row(tmp_path, archive_prompt_tokens=1200)
    assert _load_module().main(args) == 0
    (rec,) = load_records(tmp_path / "records.jsonl")
    assert (rec.in_tokens, rec.out_tokens, rec.longest_request_tokens) == (1200, 50, 730)
    assert rec.steps == 2  # the failed tool call is a step, as it is in a normal output row
    assert rec.tool_time_s == pytest.approx(4.0)
    assert rec.status == "max_steps"  # the step-limit event is only in the archive
    assert rec.gpu_s == pytest.approx(3.5)
    assert rec.peak_mem_gb == pytest.approx(estimate_peak_mem_gb("4b", 730))
    assert "django__django-15569" in capsys.readouterr().out


def test_record_stops_when_the_server_answered_requests_and_no_usage_can_be_found(tmp_path):
    args = _run_without_events_in_the_output_row(tmp_path, archive_prompt_tokens=None)
    with pytest.raises(ValueError, match="django__django-15569.*no token usage"):
        _load_module().main(args)


def test_record_stops_when_the_archive_and_the_server_counters_disagree_on_tokens(tmp_path):
    args = _run_without_events_in_the_output_row(tmp_path, archive_prompt_tokens=900)
    with pytest.raises(ValueError, match="django__django-15569.*900.*1200"):
        _load_module().main(args)
