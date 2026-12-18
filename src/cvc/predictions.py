"""Checks on SWE-bench prediction files before they go to the official harness."""

from __future__ import annotations

import json
from pathlib import Path

REQUIRED = ("instance_id", "model_name_or_path", "model_patch")


def validate_predictions(path: Path, expected_ids: set[str], require_all: bool = False) -> None:
    """Raise ValueError unless every line is a SWE-bench prediction for an expected task.

    `expected_ids` are SWE-bench ids (ContextBench's `original_inst_id`). An empty
    `model_patch` is valid for bookkeeping, but the official harness may skip it
    instead of classifying it as unresolved. It does not establish a G1 PASS.
    An empty file and duplicate ids are errors. With `require_all`, every expected id
    must be present, so runs the converter dropped cannot silently vanish.
    """
    seen: set[str] = set()
    with Path(path).open() as f:
        for n, raw in enumerate(f, 1):
            if not raw.strip():
                continue
            line = json.loads(raw)
            for key in REQUIRED:
                if not isinstance(line.get(key), str):
                    raise ValueError(f"line {n}: {key} missing or not a string")
            if line["instance_id"] not in expected_ids:
                raise ValueError(f"line {n}: instance_id {line['instance_id']!r} is not an expected SWE-bench id")
            if line["instance_id"] in seen:
                raise ValueError(f"line {n}: duplicate instance_id {line['instance_id']!r}")
            seen.add(line["instance_id"])
    if not seen:
        raise ValueError("no predictions in file")
    if require_all and seen != expected_ids:
        raise ValueError(f"missing predictions for: {sorted(expected_ids - seen)}")
