"""BM25 keyword retrieval, a Stage-1-only reference. Owner: Byeolah. Plan task T7, issue #7.

Rank chunks of the repo by BM25 against the issue text. The library is declared in the `bm25`
dependency group: `uv sync --group bm25`. Your call, and write it here when decided: chunk
granularity (file, function or fixed window) and tokenization.

Run:  uv run --group bm25 python -m cvc.methods.bm25 --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/bm25.ranked.jsonl
Test: uv run --group bm25 pytest tests/methods/test_bm25.py
"""

from pathlib import Path

from cvc.methods._cli import run_method
from cvc.tasks import IssueInput
import re
from pathlib import Path
from rank_bm25 import BM25Okapi

CHUNK_SIZE = 40

SKIP_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "build",
}

def tokenize(text: str) -> list[str]:
    """Rank repository code chunks using BM25Okapi.

    Chunking:
        Split each repository file into non-overlapping
        windows of up to 40 lines.

    Tokenization:
        Extract identifiers and numbers, lowercase them,
        and add split components for snake_case and
        camelCase identifiers.

    Query:
        Use issue.problem_statement as the BM25 query.

    Returns:
        Ranked spans containing relative file paths and
        1-based inclusive line ranges.
    """
    tokens = []

    for identifier in re.findall(r"[A-Za-z_][A-Za-z_0-9]*|\d+", text):
        tokens.append(identifier.lower())

        # Split camelCase identifiers.
        split_text = re.sub(
            r"([a-z0-9])([A-Z])", r"\1 \2", identifier
        )

        # Split underscores and separate numbers.
        parts = re.findall(r"[A-Za-z]+|\d+", split_text)

        if len(parts) > 1:
            tokens.extend(part.lower() for part in parts)

    return tokens


def build_chunks(repo: Path) -> list[dict]:
    """Divide readable repository files into fixed-size code chunks."""
    chunks = []

    for path in sorted(repo.rglob("*")):
        if not path.is_file():
            continue

        relative_path = path.relative_to(repo)

        if any(
            part in SKIP_DIRS or part.startswith(".")
            for part in relative_path.parts
        ):
            continue

        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            continue

        # Skip binary files.
        if "\x00" in content:
            continue

        lines = content.splitlines()

        for start in range(0, len(lines), CHUNK_SIZE):
            end = min(start + CHUNK_SIZE, len(lines))

            chunks.append({
                "file": relative_path.as_posix(),
                "start_line": start + 1,
                "end_line": end,
                "content": "\n".join(lines[start:end]),
            })

    return chunks

def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...].

    `file` is relative to the repo root; lines are 1-based and inclusive. Return
    (spans, gpu_seconds) instead if this method used a GPU.
    """
    chunks = build_chunks(repo)

    if not chunks:
        return []

    # Build the BM25 index.
    corpus = [tokenize(chunk["content"]) for chunk in chunks]
    bm25 = BM25Okapi(corpus)

    # Use the GitHub issue description as the query.
    query_tokens = tokenize(issue.problem_statement)

    # Score all code chunks.
    scores = bm25.get_scores(query_tokens)

    # Rank chunks by descending BM25 score.
    ranked_indices = sorted(
        range(len(chunks)),
        key=lambda i: (-float(scores[i]), i),
    )

    # Return spans in the shared contract format.
    return [
        {
            "file": chunks[i]["file"],
            "start_line": chunks[i]["start_line"],
            "end_line": chunks[i]["end_line"],
        }
        for i in ranked_indices
    ]


if __name__ == "__main__":
    run_method(retrieve)
