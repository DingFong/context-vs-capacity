"""CodeScout-4B explorer turned into a bundle. Owner: Ting-Feng. Plan task T10, issue #10.

Run the CodeScout fork (adityasoni9998/benchmarks@agentic_code_search, benchmarks/agentic_code_search)
with OpenHands/CodeScout-4B served by vLLM, then turn its predicted files/modules/functions into
spans: a function becomes its whole body (via ast). Keep CodeScout's own order when its output
has one; otherwise functions, then classes, then files, and say so in the paper. Needs a real
output sample from the fork first (tests/fixtures/codescout_out.json, after gate G1).

Run:  uv run python -m cvc.methods.codescout --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/codescout.ranked.jsonl
Test: uv run pytest tests/methods/test_codescout.py
"""

from pathlib import Path

from cvc.methods._cli import run_method
from cvc.tasks import IssueInput


def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...].

    `file` is relative to the repo root; lines are 1-based and inclusive. Return
    (spans, gpu_seconds) instead if this method used a GPU.
    """
    raise NotImplementedError("T10: implement retrieve()")


if __name__ == "__main__":
    run_method(retrieve)
