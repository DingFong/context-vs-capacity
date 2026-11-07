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

import ast
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from cvc.methods._cli import run_method
from cvc.tasks import IssueInput

_MODEL_NAME = "Qwen/Qwen3-Embedding-0.6B"
_model = None
_index_cache: dict[tuple[str, str], tuple[list, np.ndarray]] = {}


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(_MODEL_NAME)
    return _model


def _iter_chunks(repo: Path):
    """Yield (file, start_line, end_line, text) for each function/class in every .py file."""
    for path in repo.rglob("*.py"):
        rel = path.relative_to(repo).as_posix()
        try:
            source = path.read_text(errors="replace")
            tree = ast.parse(source)
        except (SyntaxError, UnicodeDecodeError):
            continue
        lines = source.splitlines()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                start = node.lineno
                end = getattr(node, "end_lineno", start)
                text = "\n".join(lines[start - 1:end])
                if text.strip():
                    yield rel, start, end, text

def _get_index(issue: IssueInput, repo: Path):
    """Build (or reuse) the chunk embeddings for this (repo, base_commit)."""
    key = (issue.repo, issue.base_commit)
    if key not in _index_cache:
        model = _get_model()
        chunks = list(_iter_chunks(repo))
        embeddings = (
            model.encode([c[3] for c in chunks], normalize_embeddings=True)
            if chunks
            else np.zeros((0, 1))
        )
        _index_cache[key] = (chunks, embeddings)
    return _index_cache[key]

def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...].

    `file` is relative to the repo root; lines are 1-based and inclusive. Return
    (spans, gpu_seconds) instead if this method used a GPU.
    """
    chunks, chunk_embeddings = _get_index(issue, repo)
    if not chunks:
        return []

    model = _get_model()
    issue_embedding = model.encode([issue.problem_statement], normalize_embeddings=True)[0]
    scores = chunk_embeddings @ issue_embedding
    order = np.argsort(-scores)

    return [
        {"file": chunks[i][0], "start_line": chunks[i][1], "end_line": chunks[i][2]}
        for i in order
    ]

if __name__ == "__main__":
    run_method(retrieve)
