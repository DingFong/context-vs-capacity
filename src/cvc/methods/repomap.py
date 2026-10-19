"""Structural retrieval with Aider RepoMap. Owner: Victor. Plan task T8, issue #9.

Use aider.repomap.RepoMap with map_tokens=8192, passing identifiers and file names mentioned in
the issue as mentioned_idents / mentioned_fnames. Turn each map entry into a span with real line
numbers from the source file. If aider-chat conflicts with this environment, run this module in
its own uv environment; it only has to write the same output format.

Run:  uv run python -m cvc.methods.repomap --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/repomap.ranked.jsonl
Test: uv run pytest tests/methods/test_repomap.py
"""

from pathlib import Path

from cvc.methods._cli import run_method
from cvc.tasks import IssueInput


def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...].

    `file` is relative to the repo root; lines are 1-based and inclusive. Return
    (spans, gpu_seconds) instead if this method used a GPU.
    """
    raise NotImplementedError("T8: implement retrieve()")


if __name__ == "__main__":
    run_method(retrieve)
