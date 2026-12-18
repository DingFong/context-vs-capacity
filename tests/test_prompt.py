"""Tests for W2: fixed Stage 2 prompt template prepending a Stage 1 bundle before the issue."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cvc.bundle import Bundle, Span, bundle_to_json, render_bundle
from cvc.prompt import (
    BUNDLE_FOOTER,
    BUNDLE_HEADER,
    build_bundle_block,
    build_prompt_rows,
    format_solver_prompt,
    load_bundles_by_id,
    strip_bundle_block,
    write_prompt_dataset,
)
from cvc.tasks import IssueInput


def _issue(idx: int = 1) -> IssueInput:
    return IssueInput(
        instance_id=f"sympy__sympy-1587{idx}",
        original_inst_id=f"sympy__sympy-1587{idx}",
        repo="sympy/sympy",
        repo_url="https://github.com/sympy/sympy.git",
        base_commit="deadbeef",
        problem_statement=f"Bug description #{idx}.\nPlease fix edge case.",
    )


def _bundle(method: str, instance_id: str = "sympy__sympy-15871", spans: list[Span] | None = None) -> Bundle:
    if spans is None:
        spans = [Span("sympy/core/add.py", 10, 12, "def foo():\n    return 1\n")]
    return Bundle(
        instance_id=instance_id,
        method=method,
        spans=spans,
        n_tokens=42,
        latency_s=1.5,
        gpu_s=0.5,
    )


def test_tool_and_bundle_prompts_differ_only_in_bundle_block() -> None:
    issue = _issue(1)
    tool_prompt = format_solver_prompt(issue.problem_statement, None)
    assert tool_prompt == issue.problem_statement

    for method in ("semantic", "codescout", "oracle", "bm25"):
        bundle = _bundle(method, instance_id=issue.instance_id)
        prompt = format_solver_prompt(issue.problem_statement, bundle)
        assert prompt.startswith(BUNDLE_HEADER)
        assert BUNDLE_FOOTER in prompt
        assert strip_bundle_block(prompt) == tool_prompt


def test_bundle_block_precedes_issue_and_uses_render_bundle() -> None:
    issue = _issue(1)
    bundle = _bundle("semantic", instance_id=issue.instance_id)
    prompt = format_solver_prompt(issue.problem_statement, bundle)
    rendered = render_bundle(bundle)
    assert rendered in prompt
    assert prompt.index(rendered) < prompt.index(issue.problem_statement)
    assert build_bundle_block(bundle) + issue.problem_statement == prompt


def test_empty_bundle_matches_tool_prompt() -> None:
    issue = _issue(1)
    empty = _bundle("codescout", instance_id=issue.instance_id, spans=[])
    assert build_bundle_block(empty) == ""
    assert format_solver_prompt(issue.problem_statement, empty) == format_solver_prompt(
        issue.problem_statement, None
    )


def test_build_and_write_prompt_dataset_validates_coverage(tmp_path: Path) -> None:
    i1 = IssueInput(
        instance_id="cb__sympy__1",
        original_inst_id="sympy__sympy-15875",
        repo="sympy/sympy",
        repo_url="https://github.com/sympy/sympy.git",
        base_commit="abc",
        problem_statement="Fix complex zero.",
    )
    i2 = _issue(2)
    b1 = _bundle("codescout", instance_id=i1.instance_id)
    b2 = _bundle("codescout", instance_id=i2.instance_id, spans=[])

    bundles_path = tmp_path / "codescout.bundles.jsonl"
    bundles_path.write_text(
        "\n".join(json.dumps(bundle_to_json(b)) for b in (b1, b2)) + "\n"
    )
    loaded = load_bundles_by_id(bundles_path)
    assert set(loaded) == {i1.instance_id, i2.instance_id}

    out_path = tmp_path / "codescout.prompts.jsonl"
    count = write_prompt_dataset([i1, i2], out_path, bundles_by_id=loaded, condition="codescout")
    assert count == 2

    rows = [json.loads(line) for line in out_path.read_text().splitlines() if line.strip()]
    assert rows[0]["instance_id"] == "sympy__sympy-15875"
    assert rows[0]["contextbench_id"] == "cb__sympy__1"
    assert rows[0]["bundle_method"] == "codescout"
    assert rows[0]["bundle_tokens"] == 42
    assert rows[0]["n_spans"] == 1
    assert rows[0]["problem_statement"].endswith("Fix complex zero.")
    assert rows[1]["problem_statement"] == i2.problem_statement
    assert rows[1]["n_spans"] == 0

    with pytest.raises(ValueError, match="missing bundles"):
        build_prompt_rows([i1, i2], bundles_by_id={i1.instance_id: b1}, condition="codescout")


def test_load_bundles_by_id_rejects_duplicates(tmp_path: Path) -> None:
    b = _bundle("codescout", instance_id="sympy__sympy-15871")
    dup_path = tmp_path / "dup.bundles.jsonl"
    line = json.dumps(bundle_to_json(b))
    dup_path.write_text(f"{line}\n{line}\n")
    with pytest.raises(ValueError, match="duplicate instance_id"):
        load_bundles_by_id(dup_path)


@pytest.mark.parametrize("bundle", [_bundle("bm25"), _bundle("oracle", spans=[])])
def test_oracle_requires_a_nonempty_gold_bundle(bundle):
    issue = _issue(1)
    with pytest.raises(ValueError, match="oracle"):
        build_prompt_rows([issue], {issue.instance_id: bundle}, condition="oracle")


def test_non_tool_condition_requires_bundles_and_respects_budget() -> None:
    issue = _issue(1)
    with pytest.raises(ValueError, match="requires bundles_by_id"):
        build_prompt_rows([issue], None, condition="semantic")

    over_budget = Bundle(
        instance_id=issue.instance_id,
        method="semantic",
        spans=[Span("sympy/core/add.py", 1, 2, "x = 1\n")],
        n_tokens=8193,
        latency_s=1.0,
        gpu_s=0.1,
    )
    with pytest.raises(ValueError, match="max 8192"):
        build_prompt_rows([issue], {issue.instance_id: over_budget}, condition="semantic")
