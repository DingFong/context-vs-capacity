"""Semantic retrieval with Qwen3-Embedding + FAISS. Owner: Siri. Plan task T7, issue #8.

Embed code chunks and the issue text; rank chunks by similarity (`uv add faiss-cpu
sentence-transformers`). Default model Qwen/Qwen3-Embedding-0.6B; your call, written here: model
size and chunking. Build the index per (repo, base_commit) offline and record its time and disk
size in runs/stage1/semantic.offline.json. Return (spans, gpu_seconds) if you embed on a GPU.

Run:  uv run python -m cvc.methods.semantic --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/semantic.ranked.jsonl
Test: uv run pytest tests/methods/test_semantic.py -m "model or not model"
"""

from pathlib import Path

from cvc.methods._cli import run_method
from cvc.tasks import IssueInput


def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...].

    `file` is relative to the repo root; lines are 1-based and inclusive. Return
    (spans, gpu_seconds) instead if this method used a GPU.
    """
    raise NotImplementedError("T7: implement retrieve()")


if __name__ == "__main__":
    run_method(retrieve)
