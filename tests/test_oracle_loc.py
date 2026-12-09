"""Tests for W3: oracle-loc prompt builder (gold files, modules, and functions)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cvc.oracle_loc import (
    ORACLE_LOC_FOOTER,
    ORACLE_LOC_HEADER,
    build_oracle_loc_rows,
    format_oracle_loc_block,
    format_oracle_loc_prompt,
    load_gold_locations,
    strip_oracle_loc_block,
    write_oracle_loc_dataset,
)
from cvc.prompt import format_solver_prompt
from cvc.tasks import IssueInput


def _issue(inst_id: str = "sympy__sympy-15875") -> IssueInput:
    return IssueInput(
        instance_id=inst_id,
        original_inst_id=inst_id,
        repo="sympy/sympy",
        repo_url="https://github.com/sympy/sympy.git",
        base_commit="deadbeef",
        problem_statement="Add.is_zero returns wrong result for complex expression.",
    )


def test_oracle_loc_prompt_differs_from_tool_only_in_location_block() -> None:
    issue = _issue()
    locs = [
        {"file": "sympy/core/add.py", "class_name": "Add", "function_name": "_eval_is_zero"},
        {"file": "sympy/core/add.py", "class_name": "", "function_name": "helper_fn"},
    ]
    tool_prompt = format_solver_prompt(issue.problem_statement, None)
    loc_prompt = format_oracle_loc_prompt(issue.problem_statement, locs)

    assert loc_prompt.startswith(ORACLE_LOC_HEADER)
    assert ORACLE_LOC_FOOTER in loc_prompt
    assert "sympy/core/add.py" in loc_prompt
    assert "Add._eval_is_zero" in loc_prompt
    assert "helper_fn" in loc_prompt
    assert strip_oracle_loc_block(loc_prompt) == tool_prompt
    assert format_oracle_loc_block(locs) + tool_prompt == loc_prompt


def test_load_gold_locations_supports_locagent_and_codescout_formats(tmp_path: Path) -> None:
    path = tmp_path / "gt_locations.jsonl"
    rows = [
        {
            "instance_id": "sympy__sympy-15875",
            "locations": [
                {"file": "./sympy/core/add.py", "class_name": "Add", "function_name": "_eval_is_zero"}
            ],
        },
        {
            "instance_id": "django__django-10097",
            "edited_files": ["django/core/validators.py"],
            "edited_functions": ["django/core/validators.py:URLValidator.__call__"],
        },
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    loaded = load_gold_locations(path)
    assert loaded["sympy__sympy-15875"] == [
        {"file": "sympy/core/add.py", "class_name": "Add", "function_name": "_eval_is_zero"}
    ]
    assert loaded["django__django-10097"] == [
        {"file": "django/core/validators.py", "class_name": "URLValidator", "function_name": "__call__"}
    ]

    dup_path = tmp_path / "dup.jsonl"
    dup_path.write_text(json.dumps(rows[0]) + "\n" + json.dumps(rows[0]) + "\n")
    with pytest.raises(ValueError, match="duplicate instance_id"):
        load_gold_locations(dup_path)


def test_build_and_write_oracle_loc_dataset_checks_coverage(tmp_path: Path) -> None:
    i1 = _issue("sympy__sympy-15875")
    i2 = _issue("django__django-10097")
    locs_by_id = {
        "sympy__sympy-15875": [{"file": "sympy/core/add.py", "class_name": "Add", "function_name": "_eval_is_zero"}],
    }
    with pytest.raises(ValueError, match="missing gold locations"):
        build_oracle_loc_rows([i1, i2], locs_by_id)

    locs_by_id["django__django-10097"] = [{"file": "django/core/validators.py", "class_name": "", "function_name": ""}]
    out = tmp_path / "oracle_loc.jsonl"
    n = write_oracle_loc_dataset([i1, i2], locs_by_id, out)
    assert n == 2
    written = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    assert written[0]["condition"] == "oracle-loc"
    assert written[0]["n_locations"] == 1
    assert written[0]["problem_statement"].endswith(i1.problem_statement)
    assert written[1]["instance_id"] == "django__django-10097"


def test_load_gold_locations_parses_real_locagent_file_changes_schema(tmp_path: Path) -> None:
    path = tmp_path / "locagent.jsonl"
    rows = [
        {
            "instance_id": "django__django-12419",
            "file_changes": [
                {
                    "file": "django/conf/global_settings.py",
                    "changes": {
                        "added_entities": None,
                        "added_modules": None,
                        "edited_entities": None,
                        "edited_modules": None,
                    },
                }
            ],
        },
        {
            "instance_id": "pytest-dev__pytest-7432",
            "file_changes": [
                {
                    "file": "src/_pytest/skipping.py",
                    "changes": {
                        "edited_entities": ["src/_pytest/skipping.py:pytest_runtest_makereport"],
                        "edited_modules": ["src/_pytest/skipping.py:pytest_runtest_makereport"],
                    },
                }
            ],
        },
        {
            "instance_id": "sympy__sympy-15875",
            "file_changes": [
                {
                    "file": "sympy/core/add.py",
                    "changes": {
                        "edited_entities": ["sympy/core/add.py:Add._eval_is_zero"],
                        "edited_modules": ["sympy/core/add.py:Add"],
                    },
                }
            ],
        },
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    loaded = load_gold_locations(path)
    assert loaded["django__django-12419"] == [
        {"file": "django/conf/global_settings.py", "class_name": "", "function_name": ""}
    ]
    assert loaded["pytest-dev__pytest-7432"] == [
        {"file": "src/_pytest/skipping.py", "class_name": "", "function_name": "pytest_runtest_makereport"}
    ]
    assert loaded["sympy__sympy-15875"] == [
        {"file": "sympy/core/add.py", "class_name": "Add", "function_name": "_eval_is_zero"}
    ]


def test_build_oracle_loc_rows_rejects_empty_locations() -> None:
    issue = _issue("sympy__sympy-15875")
    with pytest.raises(ValueError, match="oracle-loc requires"):
        build_oracle_loc_rows([issue], {"sympy__sympy-15875": []})
