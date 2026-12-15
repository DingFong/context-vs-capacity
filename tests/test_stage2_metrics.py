"""Tests for W5: Decision 0012 P0 post-run metrics (patch location F1, partial tests, failure type)."""

from __future__ import annotations

import difflib
import warnings

import pytest

from cvc.stage2_metrics import (
    classify_failure_type,
    edited_entities,
    extract_patch_locations,
    partial_test_pass,
    patch_location_f1,
)

SAMPLE_PATCH = """diff --git a/sympy/core/add.py b/sympy/core/add.py
--- a/sympy/core/add.py
+++ b/sympy/core/add.py
@@ -560,6 +560,7 @@ class Add(Expr, AssocOp):
     def _eval_is_zero(self):
-        if b.is_zero is False:
+        if b.is_zero is False and im_or_z is False:
             return False
diff --git a/sympy/core/helper.py b/sympy/core/helper.py
--- a/sympy/core/helper.py
+++ b/sympy/core/helper.py
@@ -10,3 +10,4 @@ def helper_fn(x):
+    return x + 1
"""


def test_extract_patch_locations_and_f1() -> None:
    files, funcs = extract_patch_locations(SAMPLE_PATCH)
    assert files == {"sympy/core/add.py", "sympy/core/helper.py"}
    assert "sympy/core/add.py:_eval_is_zero" in funcs
    assert "sympy/core/helper.py:helper_fn" in funcs

    gold = [
        {"file": "sympy/core/add.py", "class_name": "Add", "function_name": "_eval_is_zero"},
    ]
    scores = patch_location_f1(SAMPLE_PATCH, gold)
    # File: 1 TP, 1 FP, 0 FN -> P=0.5, R=1.0, F1=2/3
    assert scores["file_f1"] == pytest.approx(2 / 3)
    # Function (matched by file + function tail): 1 TP, 1 FP, 0 FN -> F1=2/3
    assert scores["function_f1"] == pytest.approx(2 / 3)

    # Empty patch scores 0 on both.
    assert patch_location_f1("", gold) == {"file_f1": 0.0, "function_f1": 0.0}


def test_partial_test_pass_from_swebench_report() -> None:
    report = {
        "sympy__sympy-15875": {
            "patch_exists": True,
            "patch_successfully_applied": True,
            "resolved": False,
            "tests_status": {
                "FAIL_TO_PASS": {"success": ["test_a", "test_b"], "failure": ["test_c", "test_d"]},
                "PASS_TO_PASS": {"success": ["test_p1", "test_p2"], "failure": ["test_p3"]},
            },
        }
    }
    res = partial_test_pass(report["sympy__sympy-15875"])
    assert res["f2p_pass_rate"] == pytest.approx(0.5)
    assert res["f2p_passed"] == 2
    assert res["f2p_total"] == 4
    assert res["p2p_broken"] == 1

    # Unapplied patch scores 0 passed.
    unapplied = {"patch_exists": True, "patch_successfully_applied": False, "resolved": False}
    res2 = partial_test_pass(unapplied)
    assert res2["f2p_pass_rate"] == 0.0
    assert res2["p2p_broken"] == 0


def test_classify_failure_type_all_five_categories() -> None:
    assert classify_failure_type(resolved=True, patch="", patch_applied=True, file_f1=1.0) is None
    assert classify_failure_type(resolved=False, patch="", patch_applied=False, file_f1=0.0) == "no_patch"
    assert (
        classify_failure_type(resolved=False, patch="diff --git a/x b/x\n", patch_applied=False, file_f1=1.0)
        == "patch_not_applied"
    )
    assert (
        classify_failure_type(
            resolved=False,
            patch="diff --git a/x b/x\n",
            patch_applied=True,
            file_f1=1.0,
            status="max_steps",
        )
        == "step_or_context_limit"
    )
    assert (
        classify_failure_type(resolved=False, patch="diff --git a/x b/x\n", patch_applied=True, file_f1=0.0)
        == "wrong_file"
    )
    assert (
        classify_failure_type(resolved=False, patch="diff --git a/x b/x\n", patch_applied=True, file_f1=0.5)
        == "right_file_wrong_fix"
    )
    # Hitting step/context limit before writing a patch should still report step_or_context_limit.
    assert (
        classify_failure_type(
            resolved=False, patch="", patch_applied=False, file_f1=0.0, status="context_limit"
        )
        == "step_or_context_limit"
    )


def test_extract_patch_locations_ignores_unmodified_trailing_function_def() -> None:
    # Real Dec 8 4B oracle patch on sympy__sympy-15875: `_eval_is_odd` is trailing context only.
    patch = """diff --git a/sympy/core/add.py b/sympy/core/add.py
--- a/sympy/core/add.py
+++ b/sympy/core/add.py
@@ -563,7 +563,7 @@ def _eval_is_zero(self):
             if im and not im_or_z:
                 return False
         if b.is_zero is False:
-            return False
+            return None

     def _eval_is_odd(self):
         l = [f for f in self.args if not (f.is_even is True)]
"""
    files, funcs = extract_patch_locations(patch)
    assert files == {"sympy/core/add.py"}
    assert funcs == {"sympy/core/add.py:_eval_is_zero"}
    scores = patch_location_f1(
        patch, [{"file": "sympy/core/add.py", "class_name": "Add", "function_name": "_eval_is_zero"}]
    )
    assert scores == {"file_f1": 1.0, "function_f1": 1.0}


# --- function-level location from the source at the base commit (decision 0012, P0 item 5) ---

MOD = "pkg/deletion.py"
SRC = """import os


class Collector:
    limit = 3

    def collect(self, objs):
        return list(objs)

    def delete(self):
        a = 1
        b = 2
        c = 3
        d = 4
        e = 5
        f = 6
        g = 7
        return a + b + c + d + e + f + g


def helper(x):
    return x
"""


def _diff(old: str, new: str, path: str = MOD) -> str:
    body = difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{path}", f"b/{path}")
    return f"diff --git a/{path} b/{path}\n" + "".join(body)


def _src(path: str) -> str | None:
    return {MOD: SRC}.get(path)


def test_a_method_is_found_when_the_hunk_shows_only_its_class() -> None:
    # Seen on 2026-12-14: codescout django__django-11179 edits Collector.delete, the hunk header reads
    # `class Collector:` and no `def` line is in the hunk, so the diff text alone names no function.
    patch = _diff(SRC, SRC.replace("e = 5", "e = 50"))
    assert "def " not in patch
    assert edited_entities(patch, _src) == ({f"{MOD}:Collector.delete"}, set(), set())
    gold = [{"file": MOD, "class_name": "Collector", "function_name": "delete"}]
    assert patch_location_f1(patch, gold, read_source=_src) == {"file_f1": 1.0, "function_f1": 1.0}
    assert patch_location_f1(patch, gold)["function_f1"] == 0.0  # the diff text alone


def test_an_added_method_is_named_and_not_charged_to_the_method_before_it() -> None:
    last = "        return a + b + c + d + e + f + g\n"
    patch = _diff(SRC, SRC.replace(last, last + "\n    def undo(self):\n        return None\n"))
    assert edited_entities(patch, _src)[0] == {f"{MOD}:Collector.undo"}


def test_a_class_level_edit_names_the_class_as_the_gold_file_does() -> None:
    patch = _diff(SRC, SRC.replace("limit = 3", "limit = 4"))
    assert edited_entities(patch, _src)[0] == {f"{MOD}:Collector"}
    gold = [{"file": MOD, "class_name": "", "function_name": "Collector"}]
    assert patch_location_f1(patch, gold, read_source=_src)["function_f1"] == 1.0


def test_a_method_edit_does_not_also_name_its_class() -> None:
    patch = _diff(SRC, SRC.replace("limit = 3", "limit = 4").replace("e = 5", "e = 50"))
    assert edited_entities(patch, _src)[0] == {f"{MOD}:Collector.delete"}


def test_top_level_function_and_module_level_edits() -> None:
    assert edited_entities(_diff(SRC, SRC.replace("return x", "return x + 1")), _src)[0] == {f"{MOD}:helper"}
    assert edited_entities(_diff(SRC, SRC.replace("import os", "import sys")), _src)[0] == set()


def test_a_new_file_names_the_functions_it_adds() -> None:
    patch = (
        "diff --git a/pkg/new.py b/pkg/new.py\nnew file mode 100644\n--- /dev/null\n+++ b/pkg/new.py\n"
        "@@ -0,0 +1,2 @@\n+def made(x):\n+    return x\n"
    )
    assert edited_entities(patch, _src) == ({"pkg/new.py:made"}, set(), set())


def test_a_patch_that_breaks_the_syntax_is_placed_by_the_source_and_reported() -> None:
    patch = _diff(SRC, SRC.replace("e = 5", "e = (5"))
    assert edited_entities(patch, _src) == ({f"{MOD}:Collector.delete"}, set(), {MOD})


def test_a_patch_that_does_not_fit_the_source_is_refused() -> None:
    patch = _diff(SRC.replace("d = 4", "d = 44"), SRC.replace("d = 4", "d = 44").replace("e = 5", "e = 50"))
    with pytest.raises(ValueError, match="does not match"):
        edited_entities(patch, _src)


def test_files_that_are_not_python_have_no_entities() -> None:
    patch = _diff("a\nb\n", "a\nc\n", path="docs/notes.txt")
    assert edited_entities(patch, lambda path: "a\nb\n") == (set(), set(), set())


def test_a_comment_added_at_the_end_of_a_function_body_belongs_to_that_function() -> None:
    # Seen on 2026-12-14: oracle pytest-dev__pytest-7432 adds only an indented comment after the last
    # statement of the gold function; the syntax tree ends the function at that statement.
    last = "        return a + b + c + d + e + f + g\n"
    patch = _diff(SRC, SRC.replace(last, last + "\n        # note\n"))
    assert edited_entities(patch, _src)[0] == {f"{MOD}:Collector.delete"}
    patch = _diff(SRC, SRC.replace(last, last + "\n# module-level note\n"))
    assert edited_entities(patch, _src)[0] == set()


def test_a_function_defined_under_a_module_level_if_is_found() -> None:
    src = "import sys\n\nif sys.platform == 'win32':\n    def name():\n        return 'w'\nelse:\n    def name():\n        return 'p'\n"
    patch = _diff(src, src.replace("return 'p'", "return 'posix'"))
    assert edited_entities(patch, lambda path: src)[0] == {f"{MOD}:name"}


def test_old_sources_with_invalid_escapes_parse_without_warnings() -> None:
    src = 'def pattern():\n    return "\\*"\n'
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        patch = _diff(src, src.replace("return", "return  "))
        assert edited_entities(patch, lambda path: src)[0] == {f"{MOD}:pattern"}


def test_failure_type_says_so_when_the_task_has_no_gold_location() -> None:
    # astropy__astropy-13398 has no row content in the LocAgent gold file, so its file F1 is not defined.
    common = {"resolved": False, "patch": "diff --git a/x.py b/x.py\n", "patch_applied": True}
    assert classify_failure_type(**common, file_f1=None) == "location_unknown"
    assert classify_failure_type(**common, file_f1=None, status="max_steps") == "step_or_context_limit"
    assert classify_failure_type(resolved=True, patch="", patch_applied=False, file_f1=None) is None


TWO = """class A:
    def save(self):
        return 1


class B:
    def save(self):
        return 2


def save():
    return 3
"""


def test_the_function_level_compares_class_and_method_and_not_the_method_name_alone() -> None:
    # Seen on 2026-12-14: the 4B edits OrderBy.get_group_by_cols for django__django-13012, whose gold
    # function is ExpressionWrapper.get_group_by_cols in the same file; the runs are unresolved.
    def read(path: str) -> str:
        return TWO

    patch = _diff(TWO, TWO.replace("return 1", "return 10"))
    assert edited_entities(patch, read)[0] == {f"{MOD}:A.save"}
    for cls, expected in (("A", 1.0), ("B", 0.0), ("", 0.0)):
        gold = [{"file": MOD, "class_name": cls, "function_name": "save"}]
        assert patch_location_f1(patch, gold, read_source=read) == {"file_f1": 1.0, "function_f1": expected}, cls
    top = _diff(TWO, TWO.replace("return 3", "return 30"))
    gold = [{"file": MOD, "class_name": "B", "function_name": "save"}]
    assert patch_location_f1(top, gold, read_source=read)["function_f1"] == 0.0
    # The diff text alone carries no class, so that path still compares the last name.
    assert patch_location_f1(SAMPLE_PATCH, [{"file": "sympy/core/add.py", "class_name": "Other", "function_name": "_eval_is_zero"}])[
        "function_f1"
    ] == pytest.approx(2 / 3)


def test_a_patch_that_only_removes_lines_is_placed_by_the_lines_it_removes() -> None:
    patch = _diff(SRC, SRC.replace("        d = 4\n", ""))
    assert edited_entities(patch, _src) == ({f"{MOD}:Collector.delete"}, set(), set())
    # The first line of a function that follows another one directly: one line off names the wrong function.
    src = "def a():\n    return 1\ndef b():\n    return 2\n"
    patch = _diff(src, src.replace("def b():\n", ""))
    assert edited_entities(patch, lambda path: src)[0] == {f"{MOD}:b"}


def test_an_edit_to_a_decorator_line_belongs_to_the_decorated_function() -> None:
    src = "import functools\n\n\nclass C:\n    limit = 3\n\n    @property\n    def x(self):\n        return 1\n"
    patch = _diff(src, src.replace("@property", "@functools.cached_property"))
    assert edited_entities(patch, lambda path: src) == ({f"{MOD}:C.x"}, set(), set())


def test_a_hunk_with_no_context_that_only_adds_lines_is_placed_after_the_line_it_names() -> None:
    # `git diff -U0` writes a pure insertion as `@@ -N,0 +M,k @@`, where N is the line before the new ones.
    new = SRC.replace("    def delete(self):\n", "    def delete(self):\n        z = 0\n")
    body = difflib.unified_diff(SRC.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{MOD}", f"b/{MOD}", n=0)
    patch = f"diff --git a/{MOD} b/{MOD}\n" + "".join(body)
    assert ",0 +" in patch
    assert edited_entities(patch, _src) == ({f"{MOD}:Collector.delete"}, set(), set())
