"""CodeScout-4B explorer turned into a bundle. Owner: Ting-Feng. Plan task T10, issue #10.

CodeScout is an agent, not a ranker: OpenHands/CodeScout-4B (served by vLLM) explores the repo
with a terminal for up to ~15 steps, then calls `localization_finish` with an ordered list of
`{"file", "class_name", "function_name"}` (class and function optional). This adapter reads that
list from a finished run and turns each location into line ranges, keeping CodeScout's order:
- file + class + function, or function "Class.method": that method, decorators to last line (ast)
- file + function: that top-level function, else the one method of that name (decision 0009);
  file + class: the whole class
- file only: the whole file
Unknown files or symbols, and paths outside the repo, are skipped. No fallback order is needed,
because the output is ordered. Gold context is never read.

Two sources are accepted (`--locations`), keyed by SWE-bench id (`original_inst_id`):
- our own run of the fork (adityasoni9998/benchmarks@agentic_code_search, run_infer):
  output.jsonl, answer in `test_result.raw_prediction`, time in `test_result.wall_time_seconds`
- the authors' published runs, OpenHands/CodeScout_Eval_Rollouts (config codescout_4b, split
  swe_bench_verified, a .parquet; 311 of our 313 tasks): answer in the last `localization_finish`
  call, time = sum of `metrics.response_latencies` (their hardware, not ours)
That recorded model time is reported as `gpu_s`. Tasks missing from the source get no spans.

Run:  uv run python -m cvc.methods.codescout --locations <output.jsonl|rollouts.parquet> \\
        --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/codescout.ranked.jsonl
Test: uv run pytest tests/methods/test_codescout.py
"""

from __future__ import annotations

import argparse
import ast
import json
import posixpath
from pathlib import Path

from cvc.bundle import Span
from cvc.methods._cli import run_method
from cvc.tasks import IssueInput

Locations = dict[str, dict]  # SWE-bench id -> {"locations": [...], "model_s": float}


def _definitions(source: str) -> dict[str, tuple[int, int]]:
    """Qualified name ("f", "C", "C.m", "C.Inner.m") -> (first line incl. decorators, last line)."""
    found: dict[str, tuple[int, int]] = {}

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                found.setdefault(name, (start, node.end_lineno or node.lineno))
                if isinstance(node, ast.ClassDef):
                    visit(node.body, name + ".")

    visit(ast.parse(source).body, "")
    return found


def locations_to_spans(locs: list[dict], repo_dir: Path, strict: bool = False) -> list[Span]:
    """CodeScout's ordered locations -> repo-relative spans, same order; unresolvable ones skipped.

    A function name without its class (real output says "_convert_data_to_col" for
    Table._convert_data_to_col) resolves to the method of that name if exactly one exists in
    the file; ambiguous names are skipped. `strict=True` turns this off (sensitivity check,
    decision 0009).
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
        elif not strict and not class_name and "." not in name:
            methods = [q for q in defs if q.endswith("." + name)]
            if len(methods) == 1:
                spans.append(Span(file, *defs[methods[0]]))
    return spans


def _from_rollout(row: dict) -> dict:
    calls = [call["function"] for m in row["chat_messages"]["messages"] for call in (m.get("tool_calls") or [])]
    answers = [c["arguments"] for c in calls if c["name"] == "localization_finish"]
    latencies = (row.get("metrics") or {}).get("response_latencies") or []
    return {"locations": json.loads(answers[-1]).get("locations", []) if answers else [],
            "model_s": float(sum(x["latency"] for x in latencies))}


def _from_fork_output(row: dict) -> dict:
    result = row.get("test_result") or {}
    raw = result.get("raw_prediction") or ""
    return {"locations": json.loads(raw) if raw else [],
            "model_s": float(result.get("wall_time_seconds") or 0.0)}


def load_locations(path: Path) -> Locations:
    """Read CodeScout answers from the fork's output.jsonl or the published rollouts .parquet."""
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq

        return {row["instance_id"]: _from_rollout(row) for row in pq.read_table(path).to_pylist()}
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return {row["instance_id"]: _from_fork_output(row) for row in rows}


def make_retrieve(locations: Locations, strict: bool = False):
    """A `retrieve(issue, repo)` for the shared CLI that serves precomputed CodeScout answers."""

    def retrieve(issue: IssueInput, repo: Path) -> tuple[list[dict], float]:
        found = locations.get(issue.original_inst_id, {"locations": [], "model_s": 0.0})
        spans = locations_to_spans(found["locations"], repo, strict)
        return [{"file": s.file, "start_line": s.start_line, "end_line": s.end_line} for s in spans], found["model_s"]

    return retrieve


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--locations", type=Path, required=True)
    ap.add_argument("--strict-names", action="store_true", help="no class-less method lookup (decision 0009)")
    args, rest = ap.parse_known_args(argv)
    run_method(make_retrieve(load_locations(args.locations), args.strict_names), rest)


if __name__ == "__main__":
    main()
