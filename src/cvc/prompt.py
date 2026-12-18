"""Fixed Stage 2 prompt builder (W2): prepend Stage 1 bundles before the issue."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping, Sequence

from cvc.bundle import Bundle, bundle_from_json, render_bundle
from cvc.tasks import IssueInput

# Single fixed wrapper template for all Stage 2 bundle conditions (spec §4.4).
BUNDLE_HEADER = (
    "<seed_context>\n"
    "The following code snippets were retrieved as potentially relevant context. "
    "You may inspect other files in the repository as needed.\n\n"
)
BUNDLE_FOOTER = "</seed_context>\n\n"


def build_bundle_block(bundle: Bundle) -> str:
    """Format a non-empty Stage 1 `Bundle` into the fixed seed-context block."""
    if not bundle.spans:
        return ""
    body = render_bundle(bundle)
    if not body.endswith("\n"):
        body += "\n"
    return f"{BUNDLE_HEADER}{body}{BUNDLE_FOOTER}"


def format_solver_prompt(problem_statement: str, bundle: Bundle | None = None) -> str:
    """Return the solver input prompt, prepending `bundle` before `problem_statement`."""
    if bundle is None or not bundle.spans:
        return problem_statement
    return f"{build_bundle_block(bundle)}{problem_statement}"


def strip_bundle_block(prompt: str) -> str:
    """Remove the leading seed-context block if present, returning the original issue text."""
    if not prompt.startswith(BUNDLE_HEADER):
        return prompt
    end = prompt.find(BUNDLE_FOOTER, len(BUNDLE_HEADER))
    if end == -1:
        return prompt
    return prompt[end + len(BUNDLE_FOOTER) :]


def load_bundles_by_id(path: Path) -> dict[str, Bundle]:
    """Load a Stage 1 `*.bundles.jsonl` file keyed by `instance_id`."""
    bundles: dict[str, Bundle] = {}
    with Path(path).open() as f:
        for raw in f:
            if not raw.strip():
                continue
            b = bundle_from_json(json.loads(raw))
            if b.instance_id in bundles:
                raise ValueError(f"duplicate instance_id {b.instance_id!r} in {path}")
            bundles[b.instance_id] = b
    return bundles


def build_prompt_rows(
    issues: Sequence[IssueInput],
    bundles_by_id: Mapping[str, Bundle] | None = None,
    condition: str = "tool",
    max_budget: int = 8192,
) -> list[dict[str, object]]:
    """Build OpenHands/SWE-bench JSONL rows for `tool` or a Stage 1 bundle condition."""
    if condition != "tool" and bundles_by_id is None:
        raise ValueError(f"condition={condition!r} requires bundles_by_id")
    if bundles_by_id is not None:
        missing = [i.instance_id for i in issues if i.instance_id not in bundles_by_id]
        if missing:
            raise ValueError(f"missing bundles for {len(missing)} tasks: {missing[:5]}")

    rows: list[dict[str, object]] = []
    for issue in issues:
        bundle = bundles_by_id[issue.instance_id] if bundles_by_id is not None else None
        if bundle is not None and bundle.method != condition:
            raise ValueError(f"{issue.instance_id}: expected {condition} bundle, got {bundle.method}")
        if bundle is not None and bundle.n_tokens > max_budget:
            raise ValueError(
                f"{issue.instance_id}: {condition} bundle has {bundle.n_tokens} tokens (max {max_budget})"
            )
        if condition == "oracle" and (bundle is None or not bundle.spans):
            raise ValueError(f"{issue.instance_id}: oracle requires gold context")
        rows.append(
            {
                "instance_id": issue.original_inst_id,
                "contextbench_id": issue.instance_id,
                "repo": issue.repo,
                "base_commit": issue.base_commit,
                "condition": condition,
                "bundle_method": bundle.method if bundle is not None else None,
                "bundle_tokens": bundle.n_tokens if bundle is not None else 0,
                "n_spans": len(bundle.spans) if bundle is not None else 0,
                "problem_statement": format_solver_prompt(issue.problem_statement, bundle),
            }
        )
    return rows


def write_prompt_dataset(
    issues: Sequence[IssueInput],
    out_path: Path,
    bundles_by_id: Mapping[str, Bundle] | None = None,
    condition: str = "tool",
) -> int:
    """Write Stage 2 prompt rows to `out_path` as JSONL and return the row count."""
    rows = build_prompt_rows(issues, bundles_by_id=bundles_by_id, condition=condition)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    return len(rows)
