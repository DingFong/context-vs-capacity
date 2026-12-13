"""Run CodeScout-4B on a pool one task at a time and record each task's vLLM GPU-seconds.

Decision 0017 re-timing. The fork's runner is started once per task with one worker. vLLM's
`/metrics` is read before and after, so the change in its request-time sum is that task's
GPU-seconds (the rule Stage 2 uses, `cvc.cost`). Repo cloning, Python start-up and dataset
loading fall outside the task's own `wall_time_seconds`, which stays the latency.

Run with the fork's Python and `PYTHONPATH=<repo>/src`. Finished tasks are skipped on a rerun.
Writes to --out-dir: `output.jsonl` (the fork's rows), `timing.jsonl`, `failures.jsonl`.
A task that ran out of context is timed and kept (`context_overflow` in its timing row).
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from cvc.cost import fetch_vllm_metrics, vllm_metrics_delta

DATASET = "adityasoni17/SWE-bench_Verified-code-search"
PROMPTS = "benchmarks/agentic_code_search/prompts"
# The model filled its context window and gave no answer. That is the method's own outcome, kept as a timed
# empty answer as in Stage 1 (decision 0010); re-running such tasks until they answer would bias the sample.
OVERFLOW = "LLMContextWindowExceedError"


def fork_command(select: Path, llm_config: Path, workspace: Path, out: Path) -> list[str]:
    """The Stage 1 command of infra/codescout.md with one worker."""
    return [
        sys.executable, "-m", "benchmarks.agentic_code_search.run_infer",
        "--dataset", DATASET, "--llm-config-path", str(llm_config),
        "--system_prompt_file", f"{PROMPTS}/system_prompt_custom_finish_6turns.j2",
        "--user_prompt_file", f"{PROMPTS}/file_module_custom_finish.j2",
        "--tools", "terminal", "localization_finish", "--max-iterations", "15", "--num-workers", "1",
        "--select", str(select), "--runtime", "local",
        "--workspace_base_dir", str(workspace), "--output-dir", str(out),
    ]  # fmt: skip


def conversation_errors(row: dict) -> list[str]:
    return [e.get("code") for e in row.get("history") or [] if e.get("kind") == "ConversationErrorEvent"]


def check_task(row: dict | None, delta: dict) -> str:
    """`ok`, or why this task's output or measurement cannot be used."""
    if row is None:
        return "no_output_row"
    if row.get("error"):
        return "fork_error"
    if any(code != OVERFLOW for code in conversation_errors(row)):
        return "conversation_error"
    wall_s = float((row.get("test_result") or {}).get("wall_time_seconds") or 0.0)
    if delta["requests"] < 1 or not 0 < delta["gpu_s"] <= wall_s:
        return "gpu_s_outside_wall_time"
    return "ok"


def find_row(task_out: Path, iid: str) -> dict | None:
    for path in sorted(task_out.rglob("output*.jsonl")):
        for line in path.read_text().splitlines():
            if line.strip() and (row := json.loads(line)).get("instance_id") == iid:
                return row
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", type=Path, required=True, help="pool JSONL; tasks run in file order")
    ap.add_argument("--fork-dir", type=Path, required=True)
    ap.add_argument("--llm-config", type=Path, required=True)
    ap.add_argument("--base-url", required=True, help="vLLM root, e.g. http://127.0.0.1:8000")
    ap.add_argument("--workspace-base-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--limit", type=int, help="first N tasks only (smoke test)")
    args = ap.parse_args()

    ids = [json.loads(line)["original_inst_id"] for line in args.pool.read_text().splitlines() if line.strip()]
    ids = ids[: args.limit]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    timing_path = args.out_dir / "timing.jsonl"
    done = {json.loads(line)["instance_id"] for line in timing_path.read_text().splitlines()} if timing_path.exists() else set()
    where = {"node": socket.gethostname(), "job": os.environ.get("SLURM_JOB_ID")}
    failed = []

    for n, iid in enumerate(ids, 1):
        if iid in done:
            continue
        task_out = args.out_dir / "tasks" / f"{iid}-{int(time.time())}"
        task_out.mkdir(parents=True)
        select = task_out / "select.txt"
        select.write_text(iid + "\n")
        before = fetch_vllm_metrics(args.base_url)
        start = time.perf_counter()
        with open(task_out / "run.log", "w") as log:
            rc = subprocess.run(
                fork_command(select.resolve(), args.llm_config.resolve(), args.workspace_base_dir, task_out.resolve()),
                cwd=args.fork_dir, stdout=log, stderr=subprocess.STDOUT, check=False,
            ).returncode
        invocation_s = time.perf_counter() - start
        delta = vllm_metrics_delta(before, fetch_vllm_metrics(args.base_url))
        row = find_row(task_out, iid)
        status = check_task(row, delta)
        result = (row or {}).get("test_result") or {}
        record = {
            "instance_id": iid, "status": status, "gpu_s": delta["gpu_s"], "requests": delta["requests"],
            "prefill_s": delta["prefill_s"], "decode_s": delta["decode_s"], "queue_s": delta["queue_s"],
            "wall_time_seconds": result.get("wall_time_seconds"), "num_steps": result.get("num_steps"),
            "invocation_s": invocation_s, "exit_code": rc, "context_overflow": OVERFLOW in conversation_errors(row or {}),
            **where,
        }  # fmt: skip
        if status == "ok":
            with open(args.out_dir / "output.jsonl", "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(timing_path, "a") as f:
                f.write(json.dumps(record) + "\n")
        else:
            failed.append(iid)
            with open(args.out_dir / "failures.jsonl", "a") as f:
                f.write(json.dumps({**record, "task_dir": str(task_out)}) + "\n")
        print(f"[{n}/{len(ids)}] {iid} {status}{' (context overflow, empty answer)' if record['context_overflow'] else ''} gpu_s={delta['gpu_s']:.1f} wall_s={result.get('wall_time_seconds')} "
              f"requests={delta['requests']} invocation_s={invocation_s:.0f}", flush=True)  # fmt: skip

    rows = [json.loads(line) for line in timing_path.read_text().splitlines()] if timing_path.exists() else []
    timed = [r for r in rows if r["instance_id"] in set(ids)]
    if timed:
        print(f"SUMMARY ok={len(timed)}/{len(ids)} failed_this_run={len(failed)} "
              f"context_overflow={sum(bool(r.get('context_overflow')) for r in timed)} "
              f"mean_gpu_s={sum(r['gpu_s'] for r in timed) / len(timed):.2f} "
              f"mean_wall_s={sum(r['wall_time_seconds'] for r in timed) / len(timed):.2f}", flush=True)  # fmt: skip
    if failed:
        print("FAILED " + " ".join(failed), flush=True)
    return 0 if len(timed) == len(ids) else 1


if __name__ == "__main__":
    sys.exit(main())
