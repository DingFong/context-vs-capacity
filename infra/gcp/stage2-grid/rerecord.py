"""Rebuild `record.jsonl` for every accepted attempt in a copy of a Stage 2 run tree.

The grid wrote each record on the VM with the record step as it was at that time. After a fix to
that step (`scripts/run_stage2.py record`), this rebuilds each record from the raw files its attempt
folder keeps (OpenHands output, the two `/metrics` snapshots, the scorer's summary), with the
arguments `one.sh` gave, and prints every field that changes. Without `--write` nothing is changed;
with it the old file stays next to the new one as `record.jsonl.before-rerecord`.

    PYTHONPATH=src .venv/bin/python infra/gcp/stage2-grid/rerecord.py <copy of runs/stage2> --solver 4b \
        --stage1 runs/stage1 [--write]
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HAS_BUNDLE = ("oracle", "semantic", "codescout", "bm25")  # as in one.sh


def _one(paths: list[Path], what: str, folder: Path) -> Path:
    if len(paths) != 1:
        raise ValueError(f"{folder}: expected one {what}, found {len(paths)}")
    return paths[0]


def rebuild(folder: Path, solver: str, stage1: Path, subset: Path, out: Path) -> None:
    condition = folder.parent.name
    old = json.loads(_one((folder / "record.jsonl").read_text().splitlines(), "record line", folder))
    run_id = f"stage2-{folder.name.rsplit('.', 1)[1]}"
    cmd = [
        sys.executable, str(REPO / "scripts" / "run_stage2.py"), "record",
        "--output", str(_one(sorted(folder.glob("infer/**/output.jsonl")), "output.jsonl", folder)),
        "--solver", solver, "--condition", condition,
        "--wall-s", repr(old["wall_s"]), "--setup-s", repr(old["setup_s"]),
        "--prompts", str(folder.parent / f"{condition}.prompts.jsonl"),
        "--metrics-before", str(folder / "before.prom"), "--metrics-after", str(folder / "after.prom"),
        "--report", str(folder / f"{solver}.{run_id}.json"), "--subset", str(subset),
        "--out", str(out),
    ]  # fmt: skip
    if condition in HAS_BUNDLE:
        cmd += ["--bundles", str(stage1 / f"{condition}.bundles.jsonl")]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode:
        raise ValueError(f"{folder}: the record step failed:\n{done.stderr.strip()}")


def _same(a: object, b: object) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("root", type=Path, help="copy of runs/stage2 (one folder per condition)")
    ap.add_argument("--solver", required=True, choices=["4b", "30b"])
    ap.add_argument("--stage1", type=Path, default=Path("runs/stage1"), help="folder with <condition>.bundles.jsonl")
    ap.add_argument("--subset", type=Path, default=Path("data/subset50.jsonl"))
    ap.add_argument("--write", action="store_true", help="replace record.jsonl (the old one is kept)")
    args = ap.parse_args(argv)

    folders = sorted(
        code.parent
        for code in args.root.glob(f"*/*.{args.solver}.*/exit-code")
        if code.read_text().strip() == "0"
    )
    if not folders:
        raise ValueError(f"no accepted {args.solver} attempt under {args.root}")
    changed_fields: Counter[str] = Counter()
    n_changed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for folder in folders:
            new_path = Path(tmp) / "record.jsonl"
            rebuild(folder, args.solver, args.stage1, args.subset, new_path)
            old = json.loads((folder / "record.jsonl").read_text().splitlines()[0])
            new = json.loads(new_path.read_text().splitlines()[0])
            diff = [k for k in sorted(set(old) | set(new)) if not _same(old.get(k), new.get(k))]
            if diff:
                n_changed += 1
                changed_fields.update(diff)
                print(f"{folder.parent.name}/{folder.name}: " + "; ".join(f"{k} {old.get(k)!r} -> {new.get(k)!r}" for k in diff))
                if args.write:
                    (folder / "record.jsonl").rename(folder / "record.jsonl.before-rerecord")
                    (folder / "record.jsonl").write_text(new_path.read_text())
    fields = ", ".join(f"{k} ({n})" for k, n in sorted(changed_fields.items())) or "none"
    print(f"{len(folders)} accepted {args.solver} records rebuilt, {n_changed} differ; fields: {fields}"
          + ("" if args.write or not n_changed else "; nothing written (pass --write)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
