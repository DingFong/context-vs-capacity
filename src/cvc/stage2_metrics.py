"""W5: Decision 0012 P0 post-run metrics (patch location F1, partial test pass, failure type)."""

from __future__ import annotations

import ast
import re
import warnings
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from cvc.bundle import norm_path

_DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@\s*(.*)$")
_HUNK_RANGE_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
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


def _patch_sections(patch: str) -> list[tuple[str | None, str | None, list[tuple[int, int, list[str]]]]]:
    """Each file of a unified diff as (old path, new path, hunks); a hunk is (old start, new start, lines)."""
    sections: list[tuple[str | None, str | None, list[tuple[int, int, list[str]]]]] = []
    old = new = None
    hunks: list[tuple[int, int, list[str]]] = []
    left_old = left_new = 0
    started = False

    def side(text: str) -> str | None:
        path = text.split("\t", 1)[0].strip()
        return None if path == "/dev/null" else norm_path(path[2:] if path[:2] in ("a/", "b/") else path)

    for raw in patch.split("\n"):  # not splitlines(): a form feed inside a source line is not a line end
        if left_old or left_new:
            if raw.startswith("\\"):
                continue
            tag = raw[:1] or " "
            if tag not in " +-":
                raise ValueError(f"unexpected line inside a hunk of {new or old}: {raw!r}")
            left_old -= tag in " -"
            left_new -= tag in " +"
            hunks[-1][2].append(tag + raw[1:])
            continue
        m_file = _DIFF_FILE_RE.match(raw)
        if m_file:
            if started:
                sections.append((old, new, hunks))
            old, new, hunks, started = norm_path(m_file.group(1)), norm_path(m_file.group(2)), [], True
        elif raw.startswith("--- ") and started and not hunks:
            old = side(raw[4:])
        elif raw.startswith("+++ ") and started and not hunks:
            new = side(raw[4:])
        elif started and (m := _HUNK_RANGE_RE.match(raw)):
            left_old = int(m.group(2) or 1)
            left_new = int(m.group(4) or 1)
            hunks.append((int(m.group(1)), int(m.group(3)), []))
    if started:
        sections.append((old, new, hunks))
    return sections


def _definitions(body: Sequence[ast.stmt]) -> list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
    """Functions and classes of one level, including those under an `if`, `try`, `with` or loop."""
    found: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef] = []
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.append(node)
            continue
        for part in ("body", "orelse", "finalbody"):
            found += _definitions(getattr(node, part, None) or [])
        for handler in getattr(node, "handlers", None) or []:
            found += _definitions(handler.body)
    return found


def _name_lookup(source: str) -> Callable[[int], tuple[str | None, str | None]]:
    """Line number -> (function or `Class.method`, top-level class or function), as LocAgent names them."""
    lines = source.split("\n")
    spans: list[tuple[int, int, str | None, str]] = []

    def span(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> tuple[int, int]:
        # The syntax tree ends a body at its last statement; comments indented into the body follow it.
        last = n = node.end_lineno or node.lineno
        while n < len(lines):
            text = lines[n].strip()
            if text and not (text.startswith("#") and len(lines[n]) - len(lines[n].lstrip()) > node.col_offset):
                break
            n += 1
            if text:
                last = n
        return min([node.lineno, *(d.lineno for d in node.decorator_list)]), last

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)  # old sources use escapes such as "\*"
        tree = ast.parse(source)
    for node in _definitions(tree.body):
        if isinstance(node, ast.ClassDef):
            spans.append((*span(node), None, node.name))
            for sub in _definitions(node.body):
                if not isinstance(sub, ast.ClassDef):
                    spans.append((*span(sub), f"{node.name}.{sub.name}", node.name))
        else:
            spans.append((*span(node), node.name, node.name))

    def lookup(line: int) -> tuple[str | None, str | None]:
        inside = [(fn, top) for lo, hi, fn, top in spans if lo <= line <= hi]
        return next((fn for fn, _ in inside if fn), None), next((top for _, top in inside), None)

    return lookup


def edited_entities(
    patch: str, read_source: Callable[[str], str | None]
) -> tuple[set[str], set[str], set[str]]:
    """Functions a patch edits, located in the source files and not in the diff text.

    `read_source(path)` returns the file at the commit the patch applies to, or None when it does
    not exist there. Removed lines are placed in that file and added lines in the patched file,
    which is rebuilt here; a hunk that does not fit the source raises ValueError.

    Returns `(entities, unparsed_sources, broken_by_patch)`. Entities are `file:Class.method` or
    `file:function`, one level deep as in the LocAgent gold file. A file whose edits touch no
    function gives `file:Class` for each top-level class it edits, which is the fallback
    `cvc.oracle_loc` applies to the gold file. The second set holds files whose source does not
    parse (no entities for them). The third holds files that no longer parse once patched; their
    added lines are placed by the source line before them.
    """
    entities: set[str] = set()
    unparsed: set[str] = set()
    broken: set[str] = set()
    for old_path, new_path, hunks in _patch_sections(patch):
        name = new_path or old_path
        if name is None or not name.endswith(".py"):
            continue
        source = read_source(old_path) if old_path is not None else None
        if source is None and old_path is not None:
            raise ValueError(f"the patch edits {old_path}, which the source does not have")
        pre = (source or "").split("\n")
        if pre[-1] == "":
            pre.pop()
        post: list[str] = []
        removed: list[int] = []
        added: list[tuple[int, int]] = []  # (line in the patched file, source line before it)
        pos = 0
        for old_start, _new_start, lines in hunks:
            start = old_start - 1 if any(line[0] != "+" for line in lines) else old_start
            post += pre[pos:start]
            pos = start
            for line in lines:
                if line[0] == "+":
                    post.append(line[1:])
                    added.append((len(post), pos))
                    continue
                if pos >= len(pre) or pre[pos].rstrip() != line[1:].rstrip():
                    raise ValueError(f"the patch does not match {old_path} at line {pos + 1}")
                if line[0] == "-":
                    removed.append(pos + 1)
                else:
                    post.append(pre[pos])
                pos += 1
        post += pre[pos:]
        try:
            pre_names = _name_lookup("\n".join(pre) + "\n")
        except SyntaxError:
            unparsed.add(name)
            continue
        found = [pre_names(n) for n in removed]
        try:
            post_names = _name_lookup("\n".join(post) + "\n")
            found += [post_names(n) for n, _ in added]
        except SyntaxError:
            broken.add(name)
            found += [pre_names(before) for _, before in added]
        functions = {fn for fn, _ in found if fn}
        entities |= {f"{name}:{e}" for e in (functions or {top for _, top in found if top})}
    return entities, unparsed, broken


def patch_location_f1(
    patch: str,
    gold_locations: Sequence[Mapping[str, Any]],
    read_source: Callable[[str], str | None] | None = None,
) -> dict[str, float]:
    """Compute file-level and function-level F1 between `patch` and gold locations.

    Pass `read_source` (see `edited_entities`) for the function level: the functions are then
    located in the source and compared with the gold ones as `file:Class.method`, so an edit to a
    method of the same name in another class of the file does not count. Without it the functions
    come from the diff text alone, which misses a method whose `def` line is outside the hunk and
    carries no class, so that path compares the last name only.
    """
    if not patch or not patch.strip():
        return {"file_f1": 0.0, "function_f1": 0.0}

    pred_files, pred_funcs = extract_patch_locations(patch)
    if read_source is not None:
        pred_funcs = edited_entities(patch, read_source)[0]
    gold_files: set[str] = set()
    gold_funcs: set[str] = set()
    for loc in gold_locations:
        f = norm_path(str(loc.get("file") or ""))
        if not f or f == ".":
            continue
        gold_files.add(f)
        fn = str(loc.get("function_name") or "").strip()
        cls = str(loc.get("class_name") or "").strip()
        if fn and read_source is not None:
            gold_funcs.add(f"{f}:{cls}.{fn}" if cls else f"{f}:{fn}")
        elif fn:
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
    file_f1: float | None,
    status: str = "ok",
) -> str | None:
    """Assign one Decision 0012 P0-7 failure label per unresolved task, or `None` if resolved.

    `file_f1` is None for a task with no gold location; an applied patch that does not resolve such
    a task is `location_unknown`, since wrong file and right file cannot be told apart.
    """
    if resolved:
        return None
    if status in {"max_steps", "timeout", "context_limit"}:
        return "step_or_context_limit"
    if not patch or not patch.strip():
        return "no_patch"
    if not patch_applied:
        return "patch_not_applied"
    if file_f1 is None:
        return "location_unknown"
    if file_f1 <= 0.0:
        return "wrong_file"
    return "right_file_wrong_fix"
