"""Stage 2 preparation and W1/W4 RunRecord capture CLI (Decision 0016)."""

from __future__ import annotations

import argparse
import json
import tarfile
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from cvc.cost import (
    RunRecord,
    VllmMetricsSnapshot,
    estimate_peak_mem_gb,
    extract_tool_time_s,
    parse_vllm_metrics,
    vllm_metrics_delta,
    write_records,
)
from cvc.infra_check import classify_infra_failure, iter_error_texts
from cvc.oracle_loc import load_gold_locations, write_oracle_loc_dataset
from cvc.prompt import load_bundles_by_id, write_prompt_dataset
from cvc.tasks import load_issues

DEFAULT_BASE_URL = "http://172.17.0.1:8000/v1"
DEFAULT_MAX_OUTPUT_TOKENS = 4096

SOLVER_MODELS = {
    "4b": ("Qwen/Qwen3-4B-Instruct-2507", "hermes"),
    "30b": ("Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8", "qwen3_coder"),
}


def build_llm_config(
    solver: str,
    *,
    base_url: str = DEFAULT_BASE_URL,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
) -> dict[str, Any]:
    """Generate an OpenHands LLM config JSON pinned to Decision 0016 settings."""
    if solver not in SOLVER_MODELS:
        raise ValueError(f"unknown solver {solver!r}; expected one of {sorted(SOLVER_MODELS)}")
    model_id, _ = SOLVER_MODELS[solver]
    return {
        "model": f"openai/{model_id}",
        "base_url": base_url,
        "api_key": "EMPTY",
        "max_output_tokens": max_output_tokens,
        "seed": 0,
    }


def _default_serving_config(solver: str, max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS) -> dict[str, Any]:
    model_id, parser = SOLVER_MODELS[solver]
    return {
        "gpu": "L40S",
        "model": model_id,
        "dtype": "bfloat16" if solver == "4b" else "fp8",
        "max_model_len": 65536,
        "max_num_seqs": 1,
        "max_output_tokens": max_output_tokens,
        "tool_call_parser": parser,
        "vllm_version": "0.10.2",
        "transformers_constraint": "<5",
        "seed": 0,
    }


def _extract_openhands_usage(row: Mapping[str, Any], *, infra_error: bool = False) -> tuple[int, int, int, int]:
    """Return `(in_tokens, out_tokens, longest_request_tokens, steps)` from OpenHands row."""
    metrics = row.get("metrics") if isinstance(row.get("metrics"), Mapping) else {}
    acc = metrics.get("accumulated_token_usage") if isinstance(metrics, Mapping) else None
    in_tok = int(acc.get("prompt_tokens", 0)) if isinstance(acc, Mapping) else 0
    out_tok = int(acc.get("completion_tokens", 0)) if isinstance(acc, Mapping) else 0

    longest = 0
    usages = metrics.get("token_usages") if isinstance(metrics, Mapping) else None
    if isinstance(usages, list):
        for u in usages:
            if isinstance(u, Mapping):
                tot = int(u.get("prompt_tokens", 0)) + int(u.get("completion_tokens", 0))
                longest = max(longest, tot)
        if not in_tok and not out_tok:
            in_tok = sum(int(u.get("prompt_tokens", 0)) for u in usages if isinstance(u, Mapping))
            out_tok = sum(int(u.get("completion_tokens", 0)) for u in usages if isinstance(u, Mapping))
    history = row.get("history") or []
    if not longest:
        for event in history:
            if not isinstance(event, Mapping):
                continue
            if event.get("kind") != "ConversationStateUpdateEvent" or event.get("key") != "stats":
                continue
            val = event.get("value")
            utm = val.get("usage_to_metrics") if isinstance(val, Mapping) else None
            if not isinstance(utm, Mapping):
                continue
            for stats in utm.values():
                if not isinstance(stats, Mapping):
                    continue
                usage = stats.get("accumulated_token_usage")
                if isinstance(usage, Mapping):
                    longest = max(longest, int(usage.get("per_turn_token") or 0))
    if not longest and (in_tok or out_tok) and not infra_error:
        raise ValueError(f"missing per-request token usage for {row.get('instance_id')}")
    # A tool call that failed validation is an ActionEvent with no action: `"action": null` in an
    # output row, no `action` key in the conversation archive. It is a step in both.
    steps = sum(
        1 for ev in history if isinstance(ev, Mapping) and ("action" in ev or ev.get("kind") == "ActionEvent")
    )
    return in_tok, out_tok, longest, steps


def _row_from_conversation_archive(row: Mapping[str, Any], archive: Path) -> dict[str, Any]:
    """Return `row` with the token totals and the events that the harness's conversation archive holds.

    The archive (`conversations/<task>.tar.gz` next to `output.jsonl`) is the agent server's own copy
    of the conversation: `base_state.json` with the final token counts and one `events/event-NNNNN-*.json`
    per event. On 2026-12-15, 168 of 168 4B runs with a complete output row had the same tokens, longest
    request, steps and tool time in both places.
    """
    states: list[Mapping[str, Any]] = []
    events: list[tuple[str, dict[str, Any]]] = []
    with tarfile.open(archive) as tf:
        for member in tf.getmembers():
            name = PurePosixPath(member.name)
            if not member.isfile():
                continue
            if name.name == "base_state.json":
                states.append(json.loads(tf.extractfile(member).read()))
            elif name.parent.name == "events" and name.name.startswith("event-") and name.suffix == ".json":
                events.append((name.name, json.loads(tf.extractfile(member).read())))
    if len(states) != 1 or not events:
        raise ValueError(f"{archive}: expected one base_state.json and its events, found {len(states)} and {len(events)}")
    usages = [
        stats["accumulated_token_usage"]
        for stats in states[0]["stats"]["usage_to_metrics"].values()
        if isinstance(stats.get("accumulated_token_usage"), Mapping)
    ]
    totals = {key: sum(int(u.get(key) or 0) for u in usages) for key in ("prompt_tokens", "completion_tokens")}
    return {**row, "metrics": {"accumulated_token_usage": totals}, "history": [ev for _, ev in sorted(events)]}


def _cmd_prepare(args: argparse.Namespace) -> int:
    issues = load_issues(args.subset)
    if args.limit is not None:
        issues = issues[: args.limit]
    args.out_dir.mkdir(parents=True, exist_ok=True)

    inst_path = args.out_dir / "instances.txt"
    inst_path.write_text("\n".join(i.original_inst_id for i in issues) + "\n")

    prompts_path = args.out_dir / f"{args.condition}.prompts.jsonl"
    if args.condition == "tool":
        n_rows = write_prompt_dataset(issues, prompts_path, bundles_by_id=None, condition="tool")
    elif args.condition == "oracle-loc":
        if args.gold_locations is None:
            raise ValueError("--gold-locations is required for condition=oracle-loc")
        locs = load_gold_locations(args.gold_locations)
        n_rows = write_oracle_loc_dataset(issues, locs, prompts_path)
    else:
        if args.bundles is None:
            raise ValueError(f"--bundles is required for condition={args.condition}")
        bundles = load_bundles_by_id(args.bundles)
        n_rows = write_prompt_dataset(issues, prompts_path, bundles_by_id=bundles, condition=args.condition)

    for solver, fname in (("4b", "llm_4b_l40s.json"), ("30b", "llm_30b_fp8_l40s.json")):
        cfg = build_llm_config(solver, base_url=args.base_url, max_output_tokens=args.max_output_tokens)
        (args.out_dir / fname).write_text(json.dumps(cfg, indent=2) + "\n")

    print(f"prepared {n_rows} tasks for condition={args.condition} in {args.out_dir}")
    return 0


def _read_scores(path: Path) -> dict[str, bool]:
    """Read official SWE-bench aggregate or per-instance evaluation outcomes."""
    report = json.loads(path.read_text())
    if not isinstance(report, dict):
        raise ValueError(f"expected an evaluation report object in {path}")  # noqa: TRY004 (malformed file content; tests pin ValueError)
    scores: dict[str, bool] = {}
    if "resolved_ids" in report or "unresolved_ids" in report:
        seen: set[str] = set()
        for key, outcome in (
            ("resolved_ids", True), ("unresolved_ids", False), ("empty_patch_ids", False),
            ("error_ids", None), ("incomplete_ids", None),
        ):
            ids = report.get(key, [] if key not in ("resolved_ids", "unresolved_ids") else None)
            if not isinstance(ids, list):
                raise ValueError(f"expected a list of task IDs in {key}")  # noqa: TRY004 (malformed file content; tests pin ValueError)
            for inst_id in ids:
                if not isinstance(inst_id, str) or inst_id in seen:
                    raise ValueError(f"invalid or repeated task ID {inst_id!r} in {key}")
                seen.add(inst_id)
                if outcome is not None:
                    scores[inst_id] = outcome
        return scores
    for inst_id, row in report.items():
        if isinstance(row, dict) and "resolved" in row:
            if row.get("error"):
                continue
            if not isinstance(row["resolved"], bool):
                raise ValueError(f"expected a boolean resolved value for {inst_id}")
            scores[inst_id] = row["resolved"]
    return scores


def _expected_statements(path: Path, condition: str) -> dict[str, str]:
    statements: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        inst_id = row["instance_id"]
        if row["condition"] != condition or inst_id in statements:
            raise ValueError(f"unexpected condition or duplicate prompt for {inst_id} in {path}")
        statements[inst_id] = row["problem_statement"]
    return statements


def _row_without_usage(
    row: Mapping[str, Any], archive: Path, delta: Mapping[str, float | int | None], n_rows: int
) -> Mapping[str, Any]:
    """Handle an output row with no token usage: fill it from the conversation archive, or stop.

    The row is returned unchanged only when nothing says the solver was used: the archive is missing
    or empty too, and the server counters (when given) show no answered request.
    """
    inst_id = row.get("instance_id")
    filled = _row_from_conversation_archive(row, archive) if archive.is_file() else row
    in_tok, out_tok = _extract_openhands_usage(filled, infra_error=True)[:2]
    if not in_tok and not out_tok:
        if delta.get("requests"):
            raise ValueError(
                f"{inst_id}: the server answered {delta['requests']} request(s) but no token usage is in the "
                f"output row or in {archive}"
            )
        return row
    counted = (delta.get("prompt_tokens"), delta.get("generation_tokens"))
    if n_rows == 1 and None not in counted and counted != (in_tok, out_tok):
        raise ValueError(
            f"{inst_id}: the conversation archive has {in_tok} prompt and {out_tok} completion tokens, "
            f"the server counted {counted[0]} and {counted[1]}"
        )
    print(f"{inst_id}: the output row has no token usage; tokens and events read from {archive}")
    return filled


def _cmd_record(args: argparse.Namespace) -> int:
    rows = [json.loads(line) for line in args.output.read_text().splitlines() if line.strip()]
    if not rows:
        raise ValueError(f"no OpenHands rows in {args.output}")

    before: VllmMetricsSnapshot | None = (
        parse_vllm_metrics(args.metrics_before.read_text()) if args.metrics_before else None
    )
    after: VllmMetricsSnapshot | None = (
        parse_vllm_metrics(args.metrics_after.read_text()) if args.metrics_after else None
    )

    statements = _expected_statements(args.prompts, args.condition) if args.prompts else None
    scores = _read_scores(args.report) if args.report else None

    bundles_by_id = load_bundles_by_id(args.bundles) if args.bundles else {}
    orig_to_cb = (
        {i.original_inst_id: i.instance_id for i in load_issues(args.subset)}
        if args.subset
        else {}
    )

    per_task_gpu = 0.0
    per_task_prefill = 0.0
    per_task_decode = 0.0
    per_task_queue = 0.0
    metrics_reset = False
    delta: dict[str, float | int | None] = {}
    if before is not None and after is not None:
        try:
            delta = vllm_metrics_delta(before, after)
            per_task_gpu = float(delta["gpu_s"]) / len(rows)
            per_task_prefill = float(delta["prefill_s"]) / len(rows)
            per_task_decode = float(delta["decode_s"]) / len(rows)
            per_task_queue = float(delta["queue_s"]) / len(rows)
        except ValueError:
            metrics_reset = True

    records: list[RunRecord] = []
    for row in rows:
        inst_id = str(row["instance_id"])
        if not any(_extract_openhands_usage(row, infra_error=True)[:2]):
            row = _row_without_usage(row, args.output.parent / "conversations" / f"{inst_id}.tar.gz", delta, len(rows))
        infra_reason = classify_infra_failure(row, before, after)
        if metrics_reset and infra_reason is None:
            infra_reason = "vllm_counter_reset"

        if infra_reason is not None:
            status = "infra_error"
            resolved: bool | None = None
        else:
            if statements is not None:
                if inst_id not in statements:
                    raise ValueError(f"missing prepared prompt for {inst_id}")
                # The pinned fork saves the string given to Conversation.send_message as instruction.
                issue_block = f"\n<issue_description>\n{statements[inst_id]}\n</issue_description>\n"
                if issue_block not in (row.get("instruction") or ""):
                    raise ValueError(f"captured instruction differs from {args.condition} prompt for {inst_id}")
            err_parts = iter_error_texts(row)
            err_lower = "\n".join(err_parts).lower()
            # The pinned fork reports the step limit as code `MaxIterationsReached`.
            if any(k in err_lower for k in ("max_iterations", "max_steps", "maxiterationsreached")):
                status = "max_steps"
            elif any(k in err_lower for k in ("context_length", "context window", "context_window", "contextwindowexceeded", "maximum context")):
                status = "context_limit"
            elif "timeout" in err_lower:
                status = "timeout"
            elif err_parts:
                status = "crash"
            else:
                status = "ok"
            if scores is not None and inst_id not in scores:
                raise ValueError(f"no scored outcome for {inst_id} in {args.report}")
            resolved = scores[inst_id] if scores is not None else None

        in_tok, out_tok, longest, steps = _extract_openhands_usage(row, infra_error=infra_reason is not None)
        tool_s = extract_tool_time_s(row.get("history") or [])
        peak_mem = estimate_peak_mem_gb(args.solver, longest)

        bundle = bundles_by_id.get(inst_id) or bundles_by_id.get(orig_to_cb.get(inst_id, ""))
        if args.bundles and bundle is None and infra_reason is None:
            raise ValueError(
                f"no bundle found for {inst_id!r} in {args.bundles} "
                "(pass --subset if bundles use ContextBench IDs)"
            )
        retrieval_gpu_s = bundle.gpu_s if bundle is not None else 0.0
        bundle_tokens = bundle.n_tokens if bundle is not None else 0

        records.append(
            RunRecord(
                instance_id=inst_id,
                solver=args.solver,
                condition=args.condition,
                resolved=resolved,
                status=status,
                gpu_s=per_task_gpu,
                wall_s=args.wall_s / len(rows),
                setup_s=args.setup_s / len(rows),
                in_tokens=in_tok,
                out_tokens=out_tok,
                steps=steps,
                peak_mem_gb=peak_mem,
                retrieval_gpu_s=retrieval_gpu_s,
                bundle_tokens=bundle_tokens,
                longest_request_tokens=longest,
                tool_time_s=tool_s,
                prefill_gpu_s=per_task_prefill,
                decode_gpu_s=per_task_decode,
                queue_s=per_task_queue,
                serving_config=_default_serving_config(args.solver),
            )
        )

    write_records(args.out, records)
    print(f"wrote {len(records)} RunRecord(s) to {args.out}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Stage 2 preparation and RunRecord capture CLI.")
    sub = p.add_subparsers(dest="cmd", required=True)

    prep = sub.add_parser("prepare", help="Generate prompt JSONL, instances.txt, and L40S LLM configs.")
    prep.add_argument("--subset", type=Path, default=Path("data/subset50.jsonl"))
    prep.add_argument("--condition", required=True, choices=["tool", "semantic", "codescout", "bm25", "oracle", "oracle-loc"])
    prep.add_argument("--bundles", type=Path, default=None, help="Stage 1 *.bundles.jsonl for bundle conditions")
    prep.add_argument("--gold-locations", type=Path, default=None, help="Gold locations JSONL for oracle-loc")
    prep.add_argument("--limit", type=int, default=None, help="Limit tasks (e.g. 5 for Gate G3 pilot)")
    prep.add_argument("--base-url", default=DEFAULT_BASE_URL)
    prep.add_argument("--max-output-tokens", type=int, default=DEFAULT_MAX_OUTPUT_TOKENS)
    prep.add_argument("--out-dir", type=Path, required=True)

    rec = sub.add_parser("record", help="Build W1 RunRecord JSONL from OpenHands output and vLLM /metrics.")
    rec.add_argument("--output", type=Path, required=True, help="OpenHands output.jsonl")
    rec.add_argument("--solver", required=True, choices=["4b", "30b"])
    rec.add_argument("--condition", required=True)
    rec.add_argument("--wall-s", type=float, required=True, help="End-to-end wall seconds for this run")
    rec.add_argument("--setup-s", type=float, default=0.0, help="VM / container setup seconds")
    rec.add_argument("--metrics-before", type=Path, default=None, help="Saved vLLM /metrics before task")
    rec.add_argument("--metrics-after", type=Path, default=None, help="Saved vLLM /metrics after task")
    rec.add_argument("--prompts", type=Path, help="Prepared condition JSONL to check against the captured instruction")
    rec.add_argument("--report", type=Path, default=None, help="Official SWE-bench evaluation report JSON")
    rec.add_argument("--bundles", type=Path, default=None, help="Optional Stage 1 *.bundles.jsonl for retrieval_gpu_s")
    rec.add_argument("--subset", type=Path, default=None, help="Optional subset JSONL to map original_inst_id -> ContextBench id")
    rec.add_argument("--out", type=Path, required=True, help="Destination RunRecord JSONL")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "prepare":
        return _cmd_prepare(args)
    return _cmd_record(args)


if __name__ == "__main__":
    raise SystemExit(main())
