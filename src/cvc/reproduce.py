"""Recompute T03's eight matched repair rows from the published archives, offline."""

from __future__ import annotations

import json
import math
import tarfile
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from cvc.cost import RunRecord, aggregate


def valid_time(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def archived_runs(path: Path) -> tuple[dict[tuple[str, str], dict[str, RunRecord]], int]:
    """Read only the final attempt folders in memory. Ignore nested batch backups."""
    folders = defaultdict(dict)
    with tarfile.open(path, "r:gz") as archive:
        for entry in archive:
            if not entry.isfile():
                continue
            parts = entry.name.split("/")
            if len(parts) < 5 or parts[:2] != ["runs", "stage2"]:
                continue
            name = parts[-1]
            if parts[4:] not in (["record.jsonl"], ["exit-code"]) and not (
                parts[4:6] == ["logs", "run_evaluation"] and name == "report.json"
            ):
                continue
            files = folders["/".join(parts[:4])]
            if name in files:
                raise ValueError(f"duplicate file: {entry.name}")
            if name == "report.json":
                files["report_identity"] = tuple(parts[-3:-1])
            files[name] = archive.extractfile(entry).read()

    groups = defaultdict(dict)
    missing = 0
    for folder, files in folders.items():
        if files["exit-code"].strip() != b"0":
            raise ValueError(f"failed exit: {folder}")
        run = RunRecord(**json.loads(files["record.jsonl"]))
        key = run.solver, run.condition
        issue = run.instance_id
        if not folder.startswith(f"runs/stage2/{run.condition}/{issue}."):
            raise ValueError(f"inconsistent record identity: {folder}")
        # The complete 30B archive uses ISSUE.ATTEMPT instead of ISSUE.SOLVER.ATTEMPT.
        tag = folder.split("/")[-1][len(issue) + 1:].split(".")
        if len(tag) > 1 and tag[0] != run.solver:
            raise ValueError(f"solver mismatch: {folder}")
        if issue in groups[key]:
            raise ValueError(f"duplicate attempt: {key} {issue}")
        if run.is_infra_failure or not isinstance(run.resolved, bool):
            raise ValueError(f"invalid scored attempt: {folder}")
        if run.serving_config.get("gpu") != "L40S":
            raise ValueError(f"unexpected GPU: {folder}")
        if not valid_time(run.gpu_s):
            raise ValueError(f"invalid solver time: {folder}")
        if "report.json" in files:
            if files["report_identity"] != (run.solver, issue):
                raise ValueError(f"report identity mismatch: {folder}")
            report = json.loads(files["report.json"])
            if report[issue]["resolved"] is not run.resolved:
                raise ValueError(f"score mismatch: {folder}")
        elif run.resolved or run.solver != "4b":
            raise ValueError(f"missing report: {folder}")
        else:
            missing += 1  # Retain unscored 4B attempts as misses, including their costs.
        groups[key][issue] = run
    return dict(groups), missing


def retrieval_times(path: Path, ids: dict[str, str]) -> dict[str, float]:
    timings = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        if row["method"] != path.name.removesuffix(".scores.jsonl"):
            raise ValueError(f"unexpected timing method: {path} {row['method']}")
        issue = ids[row["instance_id"]]
        seconds = row["gpu_s"]
        if issue in timings or not valid_time(seconds):
            raise ValueError(f"invalid or duplicate timing: {path} {issue}")
        timings[issue] = seconds
    if timings.keys() != set(ids.values()):
        raise ValueError(f"incomplete timing file: {path}")
    return timings


def reproduce(root: Path) -> str:
    manifest = [json.loads(line) for line in (root / "data/subset50.jsonl").read_text().splitlines()]
    ids = {row["instance_id"]: row["original_inst_id"] for row in manifest}
    expected = set(ids.values())
    if not len(manifest) == len(ids) == len(expected) == 50:
        raise ValueError("expected 50 unique task pairs")
    retime = root / "reports/stage1/retime-l40s-50"
    costs = {m: retrieval_times(retime / f"{m}50.l40s.scores.jsonl", ids)
             for m in ("codescout", "semantic")}

    archives = root / "reports/stage2/small"
    cpu1, missing1 = archived_runs(archives / "stage2-small.cvc-dev-cpu.tgz")
    cpu2, missing2 = archived_runs(archives / "stage2-small.cvc-dev-cpu-2.tgz")
    full, _ = archived_runs(archives / "stage2-30b-codescout.cvc-dev-cpu.tgz")
    cs = ("30b", "codescout")
    repeat = cpu2.pop(cs)
    conditions = [("4b", m) for m in ("tool", "bm25", "codescout", "semantic", "oracle-loc", "oracle")]
    conditions += [("30b", "tool"), cs]
    groups = {**cpu1, **cpu2, **full}
    if (set(full) != {cs} or set(groups) != set(conditions)
            or len(groups) != len(cpu1) + len(cpu2) + len(full)):
        raise ValueError("unexpected or overlapping archive groups")

    lines = ["| Solver | Context | Fixed | Rate (95% Wilson CI) | GPU-s/attempt | GPU-s/fix |",
             "|---|---|---:|---:|---:|---:|"]
    solver_s = retrieval_s = attempts = 0
    for solver, method in conditions:
        runs = groups[solver, method]
        if runs.keys() != expected:
            raise ValueError(f"unmatched issues: {solver} {method}")
        # CPU-only, tool and diagnostic rows have no retrieval GPU charge.
        records = [replace(r, retrieval_gpu_s=costs[method][i] if method in costs else 0.0)
                   for i, r in runs.items()]
        stats = aggregate(records)
        attempts += stats["n_tasks"]
        solver_s += sum(r.gpu_s for r in records)
        retrieval_s += sum(r.retrieval_gpu_s for r in records)
        lo, hi = stats["resolve_rate_ci"]
        lines.append(f"| {solver.upper()} | {method} | {stats['n_resolved']}/{len(runs)} | "
                     f"{stats['resolve_rate']:.0%} ({lo:.1%}–{hi:.1%}) | "
                     f"{stats['mean_gpu_s_per_task']:.1f} | {stats['gpu_s_per_resolved_task']:,.1f} |")

    if len(repeat) != 48 or not repeat.keys() < expected:
        raise ValueError("expected the separate 48-task replication")
    changed = sum(r.resolved != full[cs][i].resolved for i, r in repeat.items())
    fixes = sum(r.resolved for r in repeat.values())
    lines.extend(["", f"{attempts} attempts, {missing1 + missing2} without scorer reports.",
                  f"{(solver_s + retrieval_s) / 3600:.1f} GPU-hours "
                  f"({solver_s / 3600:.3f} solver + {retrieval_s / 3600:.3f} retrieval).",
                  f"Separate 30B CodeScout replication: {fixes}/{len(repeat)} fixed, "
                  f"{changed} changed outcomes on shared issues."])
    return "\n".join(lines)


if __name__ == "__main__":
    print(reproduce(Path.cwd()))
