"""The ranked-output contract every context method's CLI writes, one JSON line per task.

    python -m cvc.methods.<name> --pool data/pool.jsonl --repos-dir <dir> \\
        --out runs/stage1/<name>.ranked.jsonl

Each line: {"instance_id", "spans": [{file, start_line, end_line}, ...], "latency_s", "gpu_s"}.
Spans are ranked best-first and unbounded, with `file` relative to the repo root. Any
"content" is ignored, because the shared packer re-reads text from the source file.
Offline indexing cost goes to runs/stage1/<name>.offline.json.
"""

from __future__ import annotations

import posixpath


def _require(cond: bool, key: str, why: str) -> None:
    if not cond:
        raise ValueError(f"{key}: {why}")


def _is_int(x: object) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def validate_ranked_line(d: dict) -> None:
    """Raise ValueError naming the offending key if `d` breaks the contract."""
    _require(isinstance(d.get("instance_id"), str), "instance_id", "missing or not a string")
    _require(isinstance(d.get("spans"), list), "spans", "missing or not a list")
    for key in ("latency_s", "gpu_s"):
        v = d.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0
        _require(ok, key, "missing, not a number, or negative")
    for i, s in enumerate(d["spans"]):
        f = s.get("file")
        _require(isinstance(f, str) and f != "", f"spans[{i}].file", "missing")
        rel = posixpath.normpath(f)
        _require(
            not rel.startswith("/") and rel != ".." and not rel.startswith("../"),
            f"spans[{i}].file", "must be relative to the repo root",
        )
        start, end = s.get("start_line"), s.get("end_line")
        _require(_is_int(start) and start >= 1, f"spans[{i}].start_line", "must be an int >= 1")
        _require(_is_int(end), f"spans[{i}].end_line", "must be an int")
        _require(start <= end, f"spans[{i}].start_line", "greater than end_line")
