"""Decision 0012's must-have metrics 5 to 7 for a finished Stage 2 run tree.

  5  patch location: file-level and function-level F1 of the model's patch against the gold locations
  6  partial test pass: share of FAIL_TO_PASS tests that pass; PASS_TO_PASS tests broken
  7  failure type of every unresolved run

Reads the accepted attempts under --runs (the same ones `scripts/summarize_stage2.py` counts):
`predictions.jsonl` for the patch and the scorer's `report.json` for the tests. Functions are located
in the source at each task's base commit, read from the bare clones under --repos-dir. A record whose
`resolved` differs from its `report.json`, and a patch that does not fit the source, stop the script.

    .venv/bin/python scripts/stage2_post_metrics.py --runs runs/stage2 --solver 4b \\
        --repos-dir runs/repos --out reports/stage2/post-metrics.4b.jsonl
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from cvc.oracle_loc import load_gold_locations
from cvc.stage2_metrics import (
    classify_failure_type,
    edited_entities,
    partial_test_pass,
    patch_location_f1,
)
from cvc.stage2_summary import accepted_attempts
from cvc.tasks import source_at

FAILURE_COLUMNS = (
    (None, "Resolved"),
    ("no_patch", "No patch"),
    ("patch_not_applied", "Patch does not apply"),
    ("step_or_context_limit", "Step or context limit"),
    ("wrong_file", "Wrong file"),
    ("right_file_wrong_fix", "Right file, wrong fix"),
    ("location_unknown", "No gold location"),
)


def _one_json_line(path: Path) -> dict[str, Any]:
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    if len(lines) != 1:
        raise ValueError(f"{path} has {len(lines)} rows, expected 1")
    return json.loads(lines[0])


def run_row(
    folder: Path, rec: Any, gold_locations: Sequence[Mapping[str, Any]], task: Mapping[str, Any], repos_dir: Path
) -> dict[str, Any]:
    """Metrics 5 to 7 of one accepted attempt."""
    prediction = _one_json_line(folder / "predictions.jsonl")
    if prediction["instance_id"] != rec.instance_id:
        raise ValueError(f"{folder / 'predictions.jsonl'} is for {prediction['instance_id']}, not {rec.instance_id}")
    patch = prediction.get("model_patch") or ""
    reports = sorted(folder.glob(f"logs/run_evaluation/*/*/{rec.instance_id}/report.json"))
    if len(reports) > 1 or (patch.strip() and not reports):
        raise ValueError(f"{folder}: {len(reports)} report.json files for a {'non-empty' if patch.strip() else 'empty'} patch")
    report = json.loads(reports[0].read_text())[rec.instance_id] if reports else None
    if report is None and rec.resolved:
        raise ValueError(f"{folder}: the record says resolved=True and the folder has no report.json")
    if report is not None and report["resolved"] is not rec.resolved:
        raise ValueError(f"{folder}: the record says resolved={rec.resolved}, the scorer's report says {report['resolved']}")

    file_f1 = function_f1 = None
    breaks_syntax = False
    if gold_locations:
        if patch.strip():
            read = source_at(task["repo_url"], task["base_commit"], repos_dir)
            try:
                scores = patch_location_f1(patch, gold_locations, read_source=read)
                _, unparsed, broken = edited_entities(patch, read)
            except ValueError as exc:
                raise ValueError(f"{folder}: {exc} (base commit {task['base_commit']})") from exc
            if unparsed:
                raise ValueError(f"{folder}: the source of {sorted(unparsed)} does not parse at {task['base_commit']}")
            breaks_syntax = bool(broken)
        else:
            scores = patch_location_f1(patch, gold_locations)
        file_f1 = scores["file_f1"]
        if any(loc.get("function_name") for loc in gold_locations):
            function_f1 = scores["function_f1"]
    tests = partial_test_pass(report)
    return {
        "condition": rec.condition,
        "instance_id": rec.instance_id,
        "resolved": rec.resolved,
        "status": rec.status,
        "file_f1": file_f1,
        "function_f1": function_f1,
        "f2p_passed": tests["f2p_passed"],
        "f2p_total": tests["f2p_total"],
        "f2p_pass_rate": tests["f2p_pass_rate"],
        "p2p_broken": tests["p2p_broken"],
        "failure_type": classify_failure_type(
            resolved=rec.resolved,
            patch=patch,
            patch_applied=bool(report and report.get("patch_successfully_applied")),
            file_f1=file_f1,
            status=rec.status,
        ),
        "patch_breaks_syntax": breaks_syntax,
    }


def render(rows: Sequence[Mapping[str, Any]], n_tasks: int, skipped: Sequence[tuple[str, str]] = ()) -> str:
    by_condition: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        by_condition[row["condition"]].append(row)

    def mean(values: list[float]) -> str:
        return f"{sum(values) / len(values):.3f} ({len(values)})" if values else "—"

    head = ["Condition", "Runs", "File F1", "Function F1", "FAIL_TO_PASS passed"]
    head += ["Runs breaking PASS_TO_PASS", "PASS_TO_PASS tests broken"]
    head += [label for _, label in FAILURE_COLUMNS]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for condition in sorted(by_condition):
        group = by_condition[condition]
        kinds = Counter(r["failure_type"] for r in group)
        if unknown := set(kinds) - {key for key, _ in FAILURE_COLUMNS}:
            raise ValueError(f"failure types with no column: {sorted(unknown)}")
        cells = [
            f"`{condition}`",
            f"{len(group)} of {n_tasks}",
            mean([r["file_f1"] for r in group if r["file_f1"] is not None]),
            mean([r["function_f1"] for r in group if r["function_f1"] is not None]),
            f"{sum(r['f2p_pass_rate'] for r in group) / len(group):.3f}",
            str(sum(r["p2p_broken"] > 0 for r in group)),
            str(sum(r["p2p_broken"] for r in group)),
        ]
        cells += [str(kinds[key]) for key, _ in FAILURE_COLUMNS]
        lines.append("| " + " | ".join(cells) + " |")
    notes = [
        "File F1 and Function F1 are means over runs, with the number of runs in brackets; a run with no patch scores 0. "
        "FAIL_TO_PASS passed is the mean share of a task's FAIL_TO_PASS tests that pass, over all runs; no patch or a "
        "patch that does not apply scores 0. PASS_TO_PASS tests broken is the total over the condition's runs. "
        "Functions are located in the source at the base commit and compared as `file:Class.method`, as the LocAgent "
        "gold file names them. Patch does not apply counts the unresolved runs whose scorer report has "
        "`patch_successfully_applied: false`. The seven columns from Resolved on add up to Runs."
    ]
    no_gold = sorted({r["instance_id"] for r in rows if r["file_f1"] is None})
    if no_gold:
        notes.append(f"Left out of File F1 and Function F1 (the gold file has no location for them): {', '.join(no_gold)}.")
    no_function = sorted({r["instance_id"] for r in rows if r["function_f1"] is None and r["file_f1"] is not None})
    if no_function:
        notes.append(f"Left out of Function F1 (the gold location names a file but no function): {', '.join(no_function)}.")
    broken = sorted({f"`{r['condition']}` {r['instance_id']}" for r in rows if r["patch_breaks_syntax"]})
    if broken:
        notes.append(
            f"Patches that leave a file with a syntax error, their added lines placed by the source line before them: {', '.join(broken)}."
        )
    if skipped:
        notes.append("Not counted (infrastructure error): " + ", ".join(f"`{c}` {i}" for c, i in sorted(skipped)) + ".")
    return "\n".join(lines) + "\n\n" + "\n\n".join(notes) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--solver", required=True, choices=["4b", "30b"])
    ap.add_argument("--subset", type=Path, default=Path("data/subset50.jsonl"))
    ap.add_argument("--gold", type=Path, default=Path("runs/stage1/gt_locations.jsonl"))
    ap.add_argument("--repos-dir", type=Path, default=Path("runs/repos"))
    ap.add_argument("--out", type=Path, help="write one JSON row per run here")
    args = ap.parse_args(argv)

    tasks = {t["original_inst_id"]: t for t in map(json.loads, args.subset.read_text().splitlines())}
    gold = load_gold_locations(args.gold)
    attempts = accepted_attempts(args.runs, args.solver)
    if extra := sorted({rec.instance_id for _, rec in attempts} - set(tasks)):
        raise ValueError(f"runs for tasks outside {args.subset}: {extra}")
    skipped = [(rec.condition, rec.instance_id) for _, rec in attempts if rec.is_infra_failure]
    rows = [
        run_row(folder, rec, gold[rec.instance_id], tasks[rec.instance_id], args.repos_dir)
        for folder, rec in attempts
        if not rec.is_infra_failure
    ]
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text("".join(json.dumps(row) + "\n" for row in rows))
    print(render(rows, len(tasks), skipped), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
