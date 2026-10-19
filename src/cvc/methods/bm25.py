"""BM25 keyword retrieval, a Stage-1-only reference. Owner: Byeolah. Plan task T6, issue #7.

Rank chunks of the repo by BM25 against the issue text. The library is declared in the `bm25`
dependency group: `uv sync --group bm25`. Your call, and write it here when decided: chunk
granularity (file, function or fixed window) and tokenization.

Run:  uv run --group bm25 python -m cvc.methods.bm25 --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/bm25.ranked.jsonl
Test: uv run --group bm25 pytest tests/methods/test_bm25.py
"""

from pathlib import Path

from cvc.methods._cli import run_method
from cvc.tasks import IssueInput


def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...].

    `file` is relative to the repo root; lines are 1-based and inclusive. Return
    (spans, gpu_seconds) instead if this method used a GPU.
    """
    raise NotImplementedError("T6: implement retrieve()")


if __name__ == "__main__":
    run_method(retrieve)
