"""Tests for Stage 2 cost accounting, vLLM /metrics capture, and 3-way time split."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cvc.cost import (
    RunRecord,
    VllmMetricsSnapshot,
    aggregate,
    billed_usd,
    estimate_peak_mem_gb,
    extrapolate,
    extract_tool_time_s,
    gpu_seconds_per_task,
    load_records,
    parse_vllm_metrics,
    vllm_metrics_delta,
    write_records,
)


def _record(**overrides: object) -> RunRecord:
    base = dict(
        instance_id="sympy__sympy-15875",
        solver="4b",
        condition="tool",
        resolved=True,
        status="ok",
        gpu_s=40.0,
        wall_s=100.0,
        setup_s=10.0,
        in_tokens=5000,
        out_tokens=800,
        steps=12,
        peak_mem_gb=16.61,
        retrieval_gpu_s=0.0,
        tool_time_s=45.0,
        longest_request_tokens=65536,
    )
    base.update(overrides)
    return RunRecord(**base)


def test_failed_runs_count_as_unresolved() -> None:
    records = [
        _record(instance_id="t1", resolved=True, status="ok", gpu_s=40.0, wall_s=100.0),
        _record(instance_id="t2", resolved=None, status="crash", gpu_s=20.0, wall_s=50.0),
        _record(instance_id="t3", resolved=None, status="timeout", gpu_s=60.0, wall_s=150.0),
        _record(instance_id="t4", resolved=None, status="max_steps", gpu_s=80.0, wall_s=200.0),
        _record(instance_id="t5", resolved=None, status="infra_error", gpu_s=999.0, wall_s=999.0),
    ]
    summary = aggregate(records)
    assert summary["n_tasks"] == 4
    assert summary["n_resolved"] == 1
    assert summary["infra_reruns"] == 1
    assert summary["resolve_rate"] == pytest.approx(0.25)
    lo, hi = summary["resolve_rate_ci"]
    assert 0.0 < lo < 0.25 < hi < 1.0
    assert summary["total_gpu_s"] == pytest.approx(200.0)
    assert summary["mean_gpu_s_per_task"] == pytest.approx(50.0)
    assert summary["gpu_s_per_resolved_task"] == pytest.approx(200.0)
    assert summary["mean_wall_s"] == pytest.approx(125.0)


def test_setup_excluded_from_gpu_s_but_billed() -> None:
    rec = _record(gpu_s=30.0, wall_s=120.0, setup_s=60.0, retrieval_gpu_s=0.0)
    summary = aggregate([rec])
    assert summary["mean_gpu_s_per_task"] == pytest.approx(30.0)
    assert gpu_seconds_per_task(100.0, 220.0, n_tasks=4, n_gpus=1) == pytest.approx(30.0)
    # Setup + wall time are both billed on the VM (180 s = 0.05 h at $2/h -> $0.10).
    assert billed_usd(rec.wall_s + rec.setup_s, price_per_h=2.0) == pytest.approx(0.10)


def test_extrapolate() -> None:
    vm_hours, usd = extrapolate(
        {"4b": 0.05, "30b": 0.15},
        n_tasks=50,
        n_conditions={"4b": 6, "30b": 6},
        price_per_h=5.0,
    )
    assert vm_hours == pytest.approx(60.0)
    assert usd == pytest.approx(300.0)


def test_extrapolate_raises_on_missing_solver() -> None:
    with pytest.raises(ValueError, match="30b"):
        extrapolate(
            {"4b": 0.05},
            n_tasks=50,
            n_conditions={"4b": 5, "30b": 1},
            price_per_h=5.0,
        )


def test_parse_vllm_metrics_and_delta() -> None:
    before_txt = """
# HELP vllm:request_inference_time_seconds_sum Inference time
vllm:request_inference_time_seconds_sum{model_name="Qwen/Qwen3-4B-Instruct-2507"} 12.5
vllm:request_inference_time_seconds_count{model_name="Qwen/Qwen3-4B-Instruct-2507"} 3.0
vllm:request_prefill_time_seconds_sum{model_name="Qwen/Qwen3-4B-Instruct-2507"} 4.0
vllm:request_decode_time_seconds_sum{model_name="Qwen/Qwen3-4B-Instruct-2507"} 8.5
vllm:request_queue_time_seconds_sum{model_name="Qwen/Qwen3-4B-Instruct-2507"} 0.05
vllm:gpu_cache_usage_perc{model_name="Qwen/Qwen3-4B-Instruct-2507"} 0.0
vllm:kv_cache_usage_perc{model_name="Qwen/Qwen3-4B-Instruct-2507"} 0.0
"""
    after_txt = """
vllm:request_inference_time_seconds_sum{model_name="Qwen/Qwen3-4B-Instruct-2507"} 55.0
vllm:request_inference_time_seconds_count{model_name="Qwen/Qwen3-4B-Instruct-2507"} 11.0
vllm:request_prefill_time_seconds_sum{model_name="Qwen/Qwen3-4B-Instruct-2507"} 14.0
vllm:request_decode_time_seconds_sum{model_name="Qwen/Qwen3-4B-Instruct-2507"} 41.0
vllm:request_queue_time_seconds_sum{model_name="Qwen/Qwen3-4B-Instruct-2507"} 0.15
vllm:gpu_cache_usage_perc{model_name="Qwen/Qwen3-4B-Instruct-2507"} 0.25
vllm:kv_cache_usage_perc{model_name="Qwen/Qwen3-4B-Instruct-2507"} 0.25
"""
    before = parse_vllm_metrics(before_txt)
    after = parse_vllm_metrics(after_txt)
    assert isinstance(before, VllmMetricsSnapshot)
    delta = vllm_metrics_delta(before, after)
    assert delta["gpu_s"] == pytest.approx(42.5)
    assert delta["requests"] == 8
    assert delta["prefill_s"] == pytest.approx(10.0)
    assert delta["decode_s"] == pytest.approx(32.5)
    assert delta["queue_s"] == pytest.approx(0.10)
    assert delta["kv_cache_usage_perc"] == pytest.approx(0.25)


def test_vllm_metrics_delta_rejects_counter_reset() -> None:
    before = parse_vllm_metrics(
        'vllm:request_inference_time_seconds_sum{model_name="m"} 50.0\n'
        'vllm:request_inference_time_seconds_count{model_name="m"} 10.0\n'
    )
    after = parse_vllm_metrics(
        'vllm:request_inference_time_seconds_sum{model_name="m"} 3.0\n'
        'vllm:request_inference_time_seconds_count{model_name="m"} 1.0\n'
    )
    with pytest.raises(ValueError, match="reset"):
        vllm_metrics_delta(before, after)


def test_parse_vllm_metrics_rejects_non_vllm_payload() -> None:
    with pytest.raises(ValueError, match="vLLM metrics"):
        parse_vllm_metrics("<html>502 Bad Gateway</html>")
    with pytest.raises(ValueError, match="vLLM metrics"):
        parse_vllm_metrics("")
    # Fresh vLLM server with 0 completed requests still exposes cache gauges.
    fresh = parse_vllm_metrics('vllm:gpu_cache_usage_perc{model_name="m"} 0.0\n')
    assert fresh.inference_time_sum == 0.0
    assert fresh.gpu_cache_usage_perc == 0.0


def test_wall_time_three_way_split() -> None:
    rec = _record(gpu_s=35.0, tool_time_s=45.0, wall_s=92.5)
    assert rec.other_time_s == pytest.approx(12.5)
    assert rec.gpu_s + rec.tool_time_s + rec.other_time_s == pytest.approx(rec.wall_s)

    clamped = _record(gpu_s=50.0005, tool_time_s=50.0, wall_s=100.0)
    assert clamped.other_time_s == 0.0


def test_extract_tool_time_from_openhands_events() -> None:
    events = [
        {"id": 1, "source": "agent", "action": "run", "timestamp": "2026-12-02T01:27:00.000000+00:00"},
        {"id": 2, "source": "environment", "observation": "run", "cause": 1, "timestamp": "2026-12-02T01:27:04.500000+00:00"},
        {"id": 3, "source": "agent", "action": "read", "timestamp": "2026-12-02T01:27:10+00:00"},
        # State change / unrelated cause must not steal action 3's timestamp.
        {"id": 99, "source": "agent", "observation": "agent_state_changed", "cause": 0, "timestamp": "2026-12-02T01:27:10.500000Z"},
        {"id": 4, "source": "environment", "observation": "read", "cause": 3, "timestamp": "2026-12-02T01:27:11.250000Z"},
        # Think / message actions without environment observation do not count as VM tool time.
        {"id": 5, "source": "agent", "action": "finish", "timestamp": "2026-12-02T01:27:20Z"},
        {"id": 6, "source": "environment", "observation": "error", "cause": 999, "timestamp": "2026-12-02T01:27:30Z"},
    ]
    assert extract_tool_time_s(events) == pytest.approx(5.75)

    # New OpenHands SDK links ObservationEvent -> ActionEvent via `action_id` (including parallel tool calls).
    parallel_events = [
        {"id": "a1", "action": "run", "timestamp": "2026-12-08T01:00:00.000Z"},
        {"id": "a2", "action": "read", "timestamp": "2026-12-08T01:00:00.500Z"},
        {"id": "o1", "action_id": "a1", "observation": "run", "source": "environment", "timestamp": "2026-12-08T01:00:02.000Z"},
        {"id": "o2", "action_id": "a2", "observation": "read", "source": "environment", "timestamp": "2026-12-08T01:00:03.000Z"},
    ]
    assert extract_tool_time_s(parallel_events) == pytest.approx(4.5)


def test_estimate_peak_mem_gb_and_memory_time() -> None:
    # 4B: 7.61 GiB weights + 65,536 * 144 KiB = 7.61 + 9.00 = 16.61 GiB
    assert estimate_peak_mem_gb("4b", 65536) == pytest.approx(16.61)
    # 30B: 29.10 GiB weights + 65,536 * 96 KiB = 29.10 + 6.00 = 35.10 GiB
    assert estimate_peak_mem_gb("30b", 65536) == pytest.approx(35.10)

    rec = _record(solver="30b", gpu_s=20.0, retrieval_gpu_s=5.0, wall_s=60.0, peak_mem_gb=35.10)
    assert rec.total_gpu_s == pytest.approx(25.0)
    assert rec.memory_time_gpu_gb_s == pytest.approx(35.10 * 20.0)
    assert rec.memory_time_wall_gb_s == pytest.approx(35.10 * 60.0)

    agg = aggregate([rec, _record(instance_id="t2", resolved=False, solver="30b", gpu_s=10.0, wall_s=30.0, peak_mem_gb=35.10)])
    assert agg["mem_time_gpu_gb_s_per_resolved_task"] == pytest.approx(35.10 * 30.0)
    assert agg["mem_time_wall_gb_s_per_resolved_task"] == pytest.approx(35.10 * 90.0)


def test_record_jsonl_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "records.jsonl"
    rec = _record(
        serving_config={"gpu": "L40S", "max_model_len": 65536, "max_output_tokens": 4096},
        prefill_gpu_s=12.0,
        decode_gpu_s=28.0,
        queue_s=0.1,
    )
    write_records(path, [rec])
    loaded = load_records(path)
    assert len(loaded) == 1
    assert loaded[0] == rec
    raw = json.loads(path.read_text().strip())
    assert raw["serving_config"]["max_output_tokens"] == 4096


def test_vllm_metrics_delta_reports_token_counts_only_when_the_server_exposes_them() -> None:
    base = (
        'vllm:request_inference_time_seconds_sum{model_name="m"} 10.0\n'
        'vllm:request_inference_time_seconds_count{model_name="m"} 2.0\n'
    )
    tokens = (
        'vllm:request_prompt_tokens_sum{{model_name="m"}} {p}\n'
        'vllm:request_generation_tokens_sum{{model_name="m"}} {g}\n'
    )
    before = parse_vllm_metrics(base + tokens.format(p=5000.0, g=100.0))
    after = parse_vllm_metrics(base + tokens.format(p=6200.0, g=150.0))
    delta = vllm_metrics_delta(before, after)
    assert (delta["prompt_tokens"], delta["generation_tokens"]) == (1200, 50)

    without = vllm_metrics_delta(parse_vllm_metrics(base), parse_vllm_metrics(base))
    assert without["prompt_tokens"] is None and without["generation_tokens"] is None
