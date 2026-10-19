"""Semantic retrieval with Qwen3-Embedding + FAISS. Owner: Siri. Plan task T8, issue #8.

Embed code chunks and the issue text; rank chunks by similarity. Libraries are declared in the
`semantic` dependency group: `uv sync --group semantic`. Default model Qwen/Qwen3-Embedding-0.6B;
your call, written here: model size and chunking. The tiny fixture runs fine on a laptop CPU;
for the 313-task pool, run Stage 1 on an Insomnia GPU node (plan T11). Build the index per
(repo, base_commit) offline and record its time and disk size in runs/stage1/semantic.offline.json.
Return (spans, gpu_seconds) if you embed on a GPU.

Run:  uv run --group semantic python -m cvc.methods.semantic --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/semantic.ranked.jsonl
Test: uv run --group semantic pytest -m "model or not model" tests/methods/test_semantic.py
      (the paraphrase test is marked `model` because it loads the embedding model)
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
