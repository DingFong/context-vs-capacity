"""Tests for scripts/run_stage2.py: preparing prompts/configs and recording W1 RunRecords."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from cvc.bundle import Bundle, Span, bundle_to_json
from cvc.cost import load_records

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
