"""Tests for W5: Decision 0012 P0 post-run metrics (patch location F1, partial tests, failure type)."""

from __future__ import annotations

import pytest

from cvc.stage2_metrics import (
    classify_failure_type,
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
