"""CodeScout-4B explorer turned into a bundle. Owner: Ting-Feng. Plan task T10, issue #10.

CodeScout is an agent, not a ranker: OpenHands/CodeScout-4B (served by vLLM) explores the repo
with a terminal for up to ~15 steps, then calls `localization_finish` with an ordered list of
`{"file", "class_name", "function_name"}` (class and function optional). This adapter reads that
list from a finished run and turns each location into line ranges, keeping CodeScout's order:
- file + class + function, or function "Class.method": that method, decorators to last line (ast)
- file + function: that top-level function or module-level assignment; file + class: the whole class
- otherwise (decision 0009): class repeated as function -> the class; a missing or wrong class ->
  the one definition of that name in the file; ambiguous names skipped (`--strict-names`: exact only)
- file only: the whole file
Unknown files or symbols, and paths outside the repo, are skipped. No fallback order is needed,
because the output is ordered. Gold context is never read.

Two sources are accepted (`--locations`), keyed by SWE-bench id (`original_inst_id`):
- our own run of the fork (adityasoni9998/benchmarks@agentic_code_search, run_infer):
  output.jsonl, answer in `test_result.raw_prediction`
- the authors' published runs, OpenHands/CodeScout_Eval_Rollouts (config codescout_4b, split
  swe_bench_verified, a .parquet; 311 of our 313 tasks): answer in the last `localization_finish`
  call
Tasks missing from the source get no spans.

The agent ran before this adapter, so its time is read from the source and added to latency_s:
- fork output: latency = `test_result.wall_time_seconds`. Workers share one GPU, so gpu_s follows
  spec §4.6: a batch's GPU wall time / its tasks. A batch is a run of tasks whose event histories
  overlap or follow within 10 minutes; its wall time is first event to last. A row without event
  timestamps is taken to have had the GPU to itself (gpu_s = wall time). `--timing-batch N` gives
  every task batch N's rate, when another batch did not hold the fixed concurrency (our pool run:
  N = 1, because the 11/6 batch hung; see infra/codescout.md).
- published runs: latency = gpu_s = sum of `metrics.response_latencies` (their hardware, not ours).

Run:  uv run python -m cvc.methods.codescout --locations <output.jsonl|rollouts.parquet> \\
        --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/codescout.ranked.jsonl
Test: uv run pytest tests/methods/test_codescout.py
"""

from __future__ import annotations

import argparse
import ast
import json
import posixpath
from datetime import datetime
from pathlib import Path

from cvc.bundle import Span
from cvc.methods._cli import run_method
from cvc.tasks import IssueInput

Locations = dict[str, dict]  # SWE-bench id -> {"locations": [...], "latency_s": float, "gpu_s": float}
BATCH_GAP_S = 600


def _definitions(source: str) -> dict[str, tuple[int, int]]:
    """Qualified name ("f", "C", "C.m", "C.Inner.m", "X", "C.attr") -> (first line incl. decorators, last line).

    Module- and class-level assignments count too: CodeScout names globals such as regexes.
    Definitions under if/try/with/for/while and functions nested in functions ("urlize.trim_punctuation")
    are included; local variables inside functions are not.
    """
    found: dict[str, tuple[int, int]] = {}

    def visit(body: list[ast.stmt], prefix: str, in_function: bool) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                found.setdefault(name, (start, node.end_lineno or node.lineno))
                visit(node.body, name + ".", not isinstance(node, ast.ClassDef))
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                if in_function:
                    continue
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    for t in target.elts if isinstance(target, ast.Tuple) else [target]:
                        if isinstance(t, ast.Name):
                            found.setdefault(prefix + t.id, (node.lineno, node.end_lineno or node.lineno))
            else:  # compound statements keep the enclosing scope
                for field in ("body", "orelse", "finalbody"):
                    visit(getattr(node, field, None) or [], prefix, in_function)
                for handler in getattr(node, "handlers", None) or []:
                    visit(handler.body, prefix, in_function)

    visit(ast.parse(source).body, "", False)
    return found


def locations_to_spans(locs: list[dict], repo_dir: Path, strict: bool = False) -> list[Span]:
    """CodeScout's ordered locations -> repo-relative spans, same order; unresolvable ones skipped.

    Exact names win. Otherwise (decision 0009): a class repeated as the function ("Avg", "Avg")
    is the class, and a name with a missing or wrong class ("_convert_data_to_col" for
    Table._convert_data_to_col, "HttpResponse.make_bytes" for HttpResponseBase.make_bytes)
    resolves to the one definition of that name in the file; ambiguous names are skipped.
    `strict=True` keeps exact names only (sensitivity check).
    """
    root = repo_dir.resolve()
    spans = []
    parsed: dict[str, dict[str, tuple[int, int]] | None] = {}
    for loc in locs:
        file = posixpath.normpath(loc.get("file") or ".")
        if file == "." or file.startswith("/") or file == ".." or file.startswith("../"):
            continue
        path = (root / file).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            continue
        class_name, function_name = loc.get("class_name") or "", loc.get("function_name") or ""
        if not class_name and not function_name:
            n_lines = len(path.read_text(errors="replace").splitlines())
            if n_lines:
                spans.append(Span(file, 1, n_lines))
            continue
        if file not in parsed:
            try:
                parsed[file] = _definitions(path.read_text(errors="replace"))
            except (SyntaxError, ValueError):
                parsed[file] = None
        name = ".".join(part for part in (class_name, function_name) if part)
        defs = parsed[file]
        if not defs:
            continue
        if name in defs:
            spans.append(Span(file, *defs[name]))
        elif strict:
            continue
        elif class_name and function_name == class_name and class_name in defs:
            spans.append(Span(file, *defs[class_name]))
        else:
            tail = function_name.rsplit(".", 1)[-1]
            matches = [q for q in defs if q == tail or q.endswith("." + tail)]
            if tail and len(matches) == 1:
                spans.append(Span(file, *defs[matches[0]]))
    return spans


def _from_rollout(row: dict) -> dict:
    calls = [call["function"] for m in row["chat_messages"]["messages"] for call in (m.get("tool_calls") or [])]
    answers = [c["arguments"] for c in calls if c["name"] == "localization_finish"]
    latencies = (row.get("metrics") or {}).get("response_latencies") or []
    model_s = float(sum(x["latency"] for x in latencies))
    return {"locations": json.loads(answers[-1]).get("locations", []) if answers else [],
            "latency_s": model_s, "gpu_s": model_s}


def _from_fork_output(row: dict) -> dict:
    result = row.get("test_result") or {}
    raw = result.get("raw_prediction") or ""
    wall_s = float(result.get("wall_time_seconds") or 0.0)
    return {"locations": json.loads(raw) if raw else [], "latency_s": wall_s, "gpu_s": wall_s}


def _event_span(row: dict) -> tuple[datetime, datetime] | None:
    stamps = [datetime.fromisoformat(e["timestamp"]) for e in row.get("history") or [] if e.get("timestamp")]
    return (min(stamps), max(stamps)) if stamps else None


def _batch_gpu_seconds(rows: list[dict], out: Locations, timing_batch: int | None = None) -> None:
    """Overwrite gpu_s of timestamped rows with their batch's wall time / tasks (spec §4.6).

    With `timing_batch`, every timestamped row gets that batch's rate (batches ordered by start), for
    runs where another batch did not hold the fixed concurrency (e.g. workers hung)."""
    timed = sorted((span, row["instance_id"]) for row in rows if (span := _event_span(row)))
    batches: list[tuple[datetime, datetime, list[str]]] = []
    for (start, end), iid in timed:
        if batches and (start - batches[-1][1]).total_seconds() <= BATCH_GAP_S:
            first, last, ids = batches[-1]
            batches[-1] = (first, max(last, end), ids + [iid])
        else:
            batches.append((start, end, [iid]))
    rates = [(last - first).total_seconds() / len(ids) for first, last, ids in batches]
    for rate, (_, _, ids) in zip(rates, batches):
        for iid in ids:
            out[iid]["gpu_s"] = rate if timing_batch is None else rates[timing_batch]


def _measured_gpu_seconds(timing_file: Path, out: Locations) -> None:
    """Overwrite gpu_s with each task's own measurement (JSONL rows of `instance_id`, `gpu_s`).

    For runs at one task at a time where vLLM's `/metrics` was read before and after each task
    (decision 0017). Every task must have a measurement with 0 < gpu_s <= its wall time."""
    measured = {r["instance_id"]: float(r["gpu_s"])
                for r in map(json.loads, filter(str.strip, timing_file.read_text().splitlines()))}
    if missing := sorted(set(out) - set(measured)):
        raise ValueError(f"no GPU-seconds measurement for: {', '.join(missing)}")
    for iid, found in out.items():
        if not 0 < measured[iid] <= found["latency_s"]:
            raise ValueError(f"{iid}: gpu_s {measured[iid]} is not within (0, wall time {found['latency_s']}]")
        found["gpu_s"] = measured[iid]


def load_locations(path: Path, timing_batch: int | None = None, timing_file: Path | None = None) -> Locations:
    """Read CodeScout answers from the fork's output.jsonl or the published rollouts .parquet."""
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq

        return {row["instance_id"]: _from_rollout(row) for row in pq.read_table(path).to_pylist()}
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    out = {row["instance_id"]: _from_fork_output(row) for row in rows}
    if timing_file is not None:
        _measured_gpu_seconds(timing_file, out)
    else:
        _batch_gpu_seconds(rows, out, timing_batch)
    return out


def make_retrieve(locations: Locations, strict: bool = False):
    """A `retrieve(issue, repo)` for the shared CLI that serves precomputed CodeScout answers."""

    def retrieve(issue: IssueInput, repo: Path) -> tuple[list[dict], float, float]:
        found = locations.get(issue.original_inst_id, {"locations": [], "latency_s": 0.0, "gpu_s": 0.0})
        spans = locations_to_spans(found["locations"], repo, strict)
        ranked = [{"file": s.file, "start_line": s.start_line, "end_line": s.end_line} for s in spans]
        return ranked, found["gpu_s"], found["latency_s"]

    return retrieve


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--locations", type=Path, required=True)
    ap.add_argument("--strict-names", action="store_true", help="no class-less method lookup (decision 0009)")
    ap.add_argument("--timing-batch", type=int, help="give every task this batch's gpu_s (0 = earliest)")
    ap.add_argument("--timing-file", type=Path, help="JSONL of instance_id and measured gpu_s per task")
    args, rest = ap.parse_known_args(argv)
    locations = load_locations(args.locations, args.timing_batch, args.timing_file)
    run_method(make_retrieve(locations, args.strict_names), rest)


if __name__ == "__main__":
    main()
