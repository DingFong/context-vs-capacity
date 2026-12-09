"""W5: Decision 0012 P0 post-run metrics (patch location F1, partial test pass, failure type)."""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from cvc.bundle import norm_path

_DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@\s*(.*)$")
_DEF_RE = re.compile(r"(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")


def _set_f1(pred: set[str], gold: set[str]) -> float:
    if not pred and not gold:
        return 1.0
    if not pred or not gold:
        return 0.0
    tp = len(pred & gold)
    if tp == 0:
        return 0.0
    p = tp / len(pred)
    r = tp / len(gold)
    return 2.0 * p * r / (p + r)


def extract_patch_locations(patch: str) -> tuple[set[str], set[str]]:
    """Extract edited repo-relative files and `file:func_name` identifiers from a unified diff."""
    files: set[str] = set()
    funcs: set[str] = set()
    if not patch or not patch.strip():
        return files, funcs

    cur_file: str | None = None
    cur_func: str | None = None
    for raw in patch.splitlines():
        m_file = _DIFF_FILE_RE.match(raw)
        if m_file:
            cur_file = norm_path(m_file.group(2))
            if cur_file != "/dev/null":
                files.add(cur_file)
            else:
                cur_file = norm_path(m_file.group(1))
                files.add(cur_file)
            cur_func = None
            continue
        if cur_file is None:
            continue
        m_hunk = _HUNK_HEADER_RE.match(raw)
        if m_hunk:
            m_def = _DEF_RE.search(m_hunk.group(1))
            cur_func = m_def.group(1) if m_def else None
            continue
        if raw.startswith(" "):
            # Track enclosing function through context lines, but only record it when a +/- edit occurs.
            m_def = _DEF_RE.search(raw[1:])
            if m_def:
                cur_func = m_def.group(1)
            continue
        if raw.startswith(("+", "-")) and not raw.startswith(("+++", "---")):
            m_def = _DEF_RE.search(raw[1:])
            if m_def:
                cur_func = m_def.group(1)
            if cur_func:
                funcs.add(f"{cur_file}:{cur_func}")
    return files, funcs


def patch_location_f1(
    patch: str,
    gold_locations: Sequence[Mapping[str, Any]],
) -> dict[str, float]:
    """Compute file-level and function-level F1 between `patch` and gold locations."""
    if not patch or not patch.strip():
        return {"file_f1": 0.0, "function_f1": 0.0}

    pred_files, pred_funcs = extract_patch_locations(patch)
    gold_files: set[str] = set()
    gold_funcs: set[str] = set()
    for loc in gold_locations:
        f = norm_path(str(loc.get("file") or ""))
        if not f or f == ".":
            continue
        gold_files.add(f)
        fn = str(loc.get("function_name") or "").strip()
        if fn:
            gold_funcs.add(f"{f}:{fn.rsplit('.', 1)[-1]}")

    return {
        "file_f1": _set_f1(pred_files, gold_files),
        "function_f1": _set_f1(pred_funcs, gold_funcs),
    }


def partial_test_pass(instance_report: Mapping[str, Any] | None) -> dict[str, float | int]:
    """Compute FAIL_TO_PASS fraction passed and PASS_TO_PASS count broken from SWE-bench report."""
    if not instance_report or not instance_report.get("patch_successfully_applied"):
        return {"f2p_pass_rate": 0.0, "f2p_passed": 0, "f2p_total": 0, "p2p_broken": 0}

    tests = instance_report.get("tests_status") or {}
    f2p = tests.get("FAIL_TO_PASS") or {}
    p2p = tests.get("PASS_TO_PASS") or {}
    f2p_ok = len(f2p.get("success") or ())
    f2p_fail = len(f2p.get("failure") or ())
    f2p_total = f2p_ok + f2p_fail
    p2p_broken = len(p2p.get("failure") or ())
    return {
        "f2p_pass_rate": f2p_ok / f2p_total if f2p_total else 0.0,
        "f2p_passed": f2p_ok,
        "f2p_total": f2p_total,
        "p2p_broken": p2p_broken,
    }


def classify_failure_type(
    *,
    resolved: bool,
    patch: str,
    patch_applied: bool,
    file_f1: float,
    status: str = "ok",
) -> str | None:
    """Assign one Decision 0012 P0-7 failure label per unresolved task, or `None` if resolved."""
    if resolved:
        return None
    if status in {"max_steps", "timeout", "context_limit"}:
        return "step_or_context_limit"
    if not patch or not patch.strip():
        return "no_patch"
    if not patch_applied:
        return "patch_not_applied"
    if file_f1 <= 0.0:
        return "wrong_file"
    return "right_file_wrong_fix"
