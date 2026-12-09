"""Semantic retrieval with Qwen3-Embedding + FAISS. Owner: Siri. Plan task T8, issue #8.

Embed code chunks and the issue text; rank chunks by similarity. Libraries are declared in the
`semantic` dependency group: `uv sync --group semantic`. Default model Qwen/Qwen3-Embedding-0.6B;
your call, written here: model size and chunking. The tiny fixture runs fine on a laptop CPU;
for the 313-task pool, run Stage 1 on an Insomnia GPU node (plan T11). Build the index per
(repo, base_commit) offline and record its time and disk size in runs/stage1/semantic.offline.json.
Return (spans, gpu_seconds) if you embed on a GPU.
GPU time: when the model is on CUDA, gpu_seconds is the wall time of this call's encode() calls
(chunk embeddings when the index is built in this call, plus the issue embedding). encode()
returns NumPy arrays, so the GPU work has finished when the timer stops. On CPU or Apple MPS,
retrieve() returns only the spans (gpu_s = 0, latency_s still recorded).

Run:  uv run --group semantic python -m cvc.methods.semantic --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/semantic.ranked.jsonl
Test: uv run --group semantic pytest -m "model or not model" tests/methods/test_semantic.py
      (the paraphrase test is marked `model` because it loads the embedding model)
"""

import ast
import time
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
        # Stage 1 was run with this cap (Insomnia A6000 jobs 13844739-41). Without it the model
        # uses its much longer default, so timings, memory and rankings would not match Stage 1.
        _model.max_seq_length = 512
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

def _encode(model, texts: list[str]) -> tuple[np.ndarray, float]:
    """Embeddings and the seconds spent computing them."""
    start = time.perf_counter()
    embeddings = model.encode(texts, normalize_embeddings=True)
    return embeddings, time.perf_counter() - start


def _get_index(issue: IssueInput, repo: Path):
    """Build (or reuse) the chunk embeddings for this (repo, base_commit).

    Returns (chunks, embeddings, seconds spent encoding in this call; 0 on a cache hit).
    """
    key = (issue.repo, issue.base_commit)
    if key in _index_cache:
        return (*_index_cache[key], 0.0)
    model = _get_model()
    chunks = list(_iter_chunks(repo))
    embeddings, seconds = _encode(model, [c[3] for c in chunks]) if chunks else (np.zeros((0, 1)), 0.0)
    # All 313 pool tasks have distinct (repo, base_commit); keep only the latest entry to bound RAM.
    _index_cache.clear()
    _index_cache[key] = (chunks, embeddings)
    return chunks, embeddings, seconds

def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...].

    `file` is relative to the repo root; lines are 1-based and inclusive. Return
    (spans, gpu_seconds) instead if this method used a GPU.
    """
    model = _get_model()
    on_gpu = str(getattr(model, "device", "cpu")).startswith("cuda")
    chunks, chunk_embeddings, index_s = _get_index(issue, repo)
    if not chunks:
        return ([], index_s) if on_gpu else []

    issue_embeddings, query_s = _encode(model, [issue.problem_statement])
    scores = chunk_embeddings @ issue_embeddings[0]
    order = np.argsort(-scores)

    spans = [
        {"file": chunks[i][0], "start_line": chunks[i][1], "end_line": chunks[i][2]}
        for i in order
    ]
    return (spans, index_s + query_s) if on_gpu else spans

if __name__ == "__main__":
    import sys

    # Decision 0017: time model loading once separately so it is not charged to task #1's latency_s.
    t0 = time.perf_counter()
    _get_model()
    print(f"semantic model_load_s={time.perf_counter() - t0:.2f}", file=sys.stderr, flush=True)
    run_method(retrieve)
