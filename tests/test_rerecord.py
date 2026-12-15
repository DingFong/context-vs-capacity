"""`infra/gcp/stage2-grid/rerecord.py` rebuilds records from the raw files an attempt folder keeps."""

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "infra" / "gcp" / "stage2-grid" / "rerecord.py"
PROM = (
    'vllm:request_inference_time_seconds_sum{{model_name="m"}} {}\n'
    'vllm:request_inference_time_seconds_count{{model_name="m"}} {}\n'
    'vllm:request_prefill_time_seconds_sum{{model_name="m"}} {}\n'
    'vllm:request_decode_time_seconds_sum{{model_name="m"}} {}\n'
    'vllm:request_queue_time_seconds_sum{{model_name="m"}} 0.0\n'
)
LIMIT = "django__django-15930"  # ends at the step limit
PLAIN = "sympy__sympy-15875"


def _run(*args: object, cwd: Path = REPO) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(REPO / "src")}
    return subprocess.run([sys.executable, *map(str, args)], cwd=cwd, env=env, capture_output=True, text=True, check=False)


def _tree(root: Path) -> dict[str, Path]:
    """Two accepted 4B `tool` attempts as one.sh leaves them, each with the record the record step writes now."""
    cond = root / "tool"
    cond.mkdir(parents=True)
    prompts = cond / "tool.prompts.jsonl"
    prompts.write_text(
        "".join(
            json.dumps({"instance_id": i, "condition": "tool", "problem_statement": f"Issue text of {i}"}) + "\n"
            for i in (LIMIT, PLAIN)
        )
    )
    folders = {}
    for inst in (LIMIT, PLAIN):
        a = cond / f"{inst}.4b.Ab12Cd"
        (a / "infer" / "x").mkdir(parents=True)
        history = [
            {"id": 1, "source": "agent", "action": "run", "timestamp": "2026-12-02T01:00:00Z"},
            {"id": 2, "source": "environment", "observation": "run", "cause": 1, "timestamp": "2026-12-02T01:00:10Z"},
        ]
        if inst == LIMIT:
            history.append(
                {
                    "kind": "ConversationErrorEvent",
                    "source": "environment",
                    "code": "MaxIterationsReached",
                    "detail": "Agent reached maximum iterations limit (100).",
                }
            )
        row = {
            "instance_id": inst,
            "error": None,
            "test_result": {"git_patch": "diff --git a/a.py b/a.py\n"},
            "instruction": f"Fix it.\n<issue_description>\nIssue text of {inst}\n</issue_description>\n",
            "metrics": {
                "accumulated_token_usage": {"prompt_tokens": 12000, "completion_tokens": 900},
                "token_usages": [
                    {"prompt_tokens": 4000, "completion_tokens": 300},
                    {"prompt_tokens": 8000, "completion_tokens": 600},
                ],
            },
            "history": history,
        }
        output = a / "infer" / "x" / "output.jsonl"
        output.write_text(json.dumps(row) + "\n")
        (a / "before.prom").write_text(PROM.format(10.0, 2.0, 3.0, 7.0))
        (a / "after.prom").write_text(PROM.format(25.0, 4.0, 6.0, 19.0))
        (a / "4b.stage2-Ab12Cd.json").write_text(json.dumps({"resolved_ids": [], "unresolved_ids": [inst]}))
        (a / "exit-code").write_text("0\n")
        done = _run(
            REPO / "scripts" / "run_stage2.py", "record", "--output", output, "--solver", "4b", "--condition", "tool",
            "--wall-s", 40, "--setup-s", 5, "--prompts", prompts, "--metrics-before", a / "before.prom",
            "--metrics-after", a / "after.prom", "--report", a / "4b.stage2-Ab12Cd.json",
            "--subset", REPO / "data" / "subset50.jsonl", "--out", a / "record.jsonl",
        )  # fmt: skip
        assert done.returncode == 0, done.stderr
        folders[inst] = a
    return folders


def _with_old_label(record: Path) -> str:
    """Put back the label the grid wrote for a step-limit run before the record step was fixed."""
    rec = json.loads(record.read_text())
    assert rec["status"] == "max_steps"
    rec["status"] = "crash"
    record.write_text(json.dumps(rec) + "\n")
    return record.read_text()


def test_reports_what_changes_and_writes_only_when_asked(tmp_path):
    folders = _tree(tmp_path / "stage2")
    record = folders[LIMIT] / "record.jsonl"
    old_text = _with_old_label(record)
    plain_text = (folders[PLAIN] / "record.jsonl").read_text()

    dry = _run(SCRIPT, tmp_path / "stage2", "--solver", "4b")
    assert dry.returncode == 0, dry.stderr
    assert f"tool/{LIMIT}.4b.Ab12Cd: status 'crash' -> 'max_steps'" in dry.stdout
    assert PLAIN not in dry.stdout
    assert "2 accepted 4b records rebuilt, 1 differ; fields: status (1); nothing written" in dry.stdout
    assert record.read_text() == old_text

    wrote = _run(SCRIPT, tmp_path / "stage2", "--solver", "4b", "--write")
    assert wrote.returncode == 0, wrote.stderr
    assert json.loads(record.read_text())["status"] == "max_steps"
    assert (folders[LIMIT] / "record.jsonl.before-rerecord").read_text() == old_text
    assert (folders[PLAIN] / "record.jsonl").read_text() == plain_text
    assert not (folders[PLAIN] / "record.jsonl.before-rerecord").exists()

    again = _run(SCRIPT, tmp_path / "stage2", "--solver", "4b", "--write")
    assert "2 accepted 4b records rebuilt, 0 differ" in again.stdout
    assert (folders[LIMIT] / "record.jsonl.before-rerecord").read_text() == old_text


def test_a_missing_raw_file_stops_the_run_and_names_the_attempt(tmp_path):
    folders = _tree(tmp_path / "stage2")
    (folders[PLAIN] / "after.prom").unlink()
    done = _run(SCRIPT, tmp_path / "stage2", "--solver", "4b", "--write")
    assert done.returncode != 0
    assert f"{PLAIN}.4b.Ab12Cd: the record step failed" in done.stderr
    assert "after.prom" in done.stderr


def test_attempts_that_did_not_exit_cleanly_are_left_alone(tmp_path):
    folders = _tree(tmp_path / "stage2")
    (folders[LIMIT] / "exit-code").write_text("1\n")
    _with_old_label(folders[LIMIT] / "record.jsonl")
    done = _run(SCRIPT, tmp_path / "stage2", "--solver", "4b")
    assert done.returncode == 0, done.stderr
    assert "1 accepted 4b records rebuilt, 0 differ" in done.stdout
