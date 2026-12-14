"""Tests for W4: infrastructure-failure detection (tunnel drop, VM crash, vLLM reset)."""

from __future__ import annotations

import json
from pathlib import Path

from cvc.cost import parse_vllm_metrics
from cvc.infra_check import classify_infra_failure, main, partition_output_file


def test_rejects_tunnel_drop_and_vllm_reset() -> None:
    tunnel_drop_row = {
        "instance_id": "sympy__sympy-15875",
        "error": "litellm.APIConnectionError: Connection refused to http://172.17.0.1:8000/v1",
        "test_result": {"git_patch": ""},
        "history": [
            {"id": 1, "action": "run", "timestamp": "2026-12-02T01:00:00Z"},
            {"id": 2, "observation": "error", "content": "Connection reset by peer"},
        ],
    }
    reason = classify_infra_failure(tunnel_drop_row)
    assert reason is not None
    assert "infra_error" in reason

    before = parse_vllm_metrics(
        'vllm:request_inference_time_seconds_sum{model_name="m"} 40.0\n'
        'vllm:request_inference_time_seconds_count{model_name="m"} 5.0\n'
    )
    after_reset = parse_vllm_metrics(
        'vllm:request_inference_time_seconds_sum{model_name="m"} 2.0\n'
        'vllm:request_inference_time_seconds_count{model_name="m"} 1.0\n'
    )
    ok_row = {
        "instance_id": "sympy__sympy-15875",
        "test_result": {"git_patch": "diff --git a/x.py b/x.py\n"},
        "history": [{"id": 1, "action": "finish"}],
    }
    assert classify_infra_failure(ok_row, before, after_reset) == "vllm_counter_reset"
    assert classify_infra_failure(ok_row, before, before) == "zero_vllm_requests"


def test_rejects_sdk_service_unavailable_event_with_no_top_level_error() -> None:
    # Observed in the December 8 H6 tunnel-drop trajectory.
    row = {
        "error": None,
        "history": [{
            "kind": "ConversationErrorEvent",
            "source": "environment",
            "code": "LLMServiceUnavailableError",
            "detail": "litellm.InternalServerError: InternalServerError: OpenAIException - Connection error.",
        }],
    }
    assert classify_infra_failure(row) == "infra_error:ServiceUnavailableError"


def test_accepts_normal_unresolved_and_max_steps_runs() -> None:
    empty_patch_ok = {
        "instance_id": "sympy__sympy-15875",
        "error": None,
        "test_result": {"git_patch": ""},
        "history": [
            {"id": 1, "action": "run"},
            {"id": 2, "observation": "run", "content": "pytest failed"},
            {"id": 3, "action": "finish"},
        ],
    }
    max_steps_row = {
        "instance_id": "django__django-10097",
        "error": "Agent reached max_iterations (100)",
        "test_result": {"git_patch": ""},
        "history": [{"id": i, "action": "run"} for i in range(1, 5)],
    }
    assert classify_infra_failure(empty_patch_ok) is None
    assert classify_infra_failure(max_steps_row) is None


def test_partition_and_cli_reject_broken_or_missing_runs(tmp_path: Path) -> None:
    out_file = tmp_path / "output.jsonl"
    out_file.write_text(
        json.dumps(
            {
                "instance_id": "sympy__sympy-15875",
                "error": "502 Bad Gateway from tunnel",
                "test_result": {"git_patch": ""},
                "history": [],
            }
        )
        + "\n"
        + json.dumps(
            {
                "instance_id": "django__django-10097",
                "error": None,
                "test_result": {"git_patch": "diff --git a/a.py b/a.py\n"},
                "history": [{"id": 1, "action": "finish"}],
            }
        )
        + "\n"
    )
    inst_file = tmp_path / "instances.txt"
    inst_file.write_text("sympy__sympy-15875\ndjango__django-10097\npsf__requests-1142\n")

    valid, rejected, missing = partition_output_file(
        out_file, expected_ids={"sympy__sympy-15875", "django__django-10097", "psf__requests-1142"}
    )
    assert [r["instance_id"] for r in valid] == ["django__django-10097"]
    assert [r["instance_id"] for r in rejected] == ["sympy__sympy-15875"]
    assert missing == ["psf__requests-1142"]
    assert main([str(out_file), "--instances", str(inst_file)]) == 1

    clean_file = tmp_path / "clean.jsonl"
    clean_file.write_text(json.dumps(valid[0]) + "\n")
    clean_inst = tmp_path / "clean_inst.txt"
    clean_inst.write_text("django__django-10097\n")
    assert main([str(clean_file), "--instances", str(clean_inst)]) == 0


def test_rejects_solver_request_timeout_and_dropped_connection() -> None:
    # The pinned SDK maps a litellm request timeout to LLMTimeoutError (llm/exceptions/mapping.py).
    # With one request at a time on a healthy server this only happens when the tunnel stalls.
    timeout_event = {
        "error": None,
        "history": [{
            "kind": "ConversationErrorEvent",
            "source": "environment",
            "code": "LLMTimeoutError",
            "detail": "litellm.Timeout: APITimeoutError - Request timed out.",
        }],
    }
    assert classify_infra_failure(timeout_event) == "infra_error:LLMTimeoutError"
    for error in (
        "litellm.Timeout: APITimeoutError - Request timed out.",
        "litellm.InternalServerError: InternalServerError: OpenAIException - Connection error.",
        "litellm.APIError: Server disconnected without sending a response.",
    ):
        row = {"error": error, "test_result": {"git_patch": ""}, "history": [{"id": 1, "action": "run"}]}
        reason = classify_infra_failure(row)
        assert reason is not None and reason.startswith("infra_error:"), error


def test_agent_side_timeouts_stay_scored() -> None:
    # A command that timed out inside the task container is the agent's outcome, not a rerun.
    row = {
        "error": None,
        "test_result": {"git_patch": ""},
        "history": [
            {"id": 1, "action": "run"},
            {"id": 2, "observation": "error", "content": "Command timed out after 120 seconds"},
        ],
    }
    assert classify_infra_failure(row) is None
