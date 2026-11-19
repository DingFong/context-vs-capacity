"""Aider RepoMap structural retrieval. Owner: Victor. T9 / issue #9.

Setup (isolated environment):
    uv venv envs/repomap --python 3.12 --managed-python
    uv pip install --python envs/repomap/bin/python "aider-chat==0.86.2" pytest
    uv pip install --python envs/repomap/bin/python --no-deps -e .

For the macOS SciPy __thread_bss error, override Aider's SciPy pin locally:
    uv pip install --python envs/repomap/bin/python --no-deps scipy==1.17.1
Revalidate the pinned Linux environment before comparative runs.

Run: envs/repomap/bin/python -m cvc.methods.repomap --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/repomap.ranked.jsonl
Test: envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py

Rank Python source with get_ranked_tags; exclude tests, hidden/build/environment
paths and symlinks. Issue hints use case-sensitive identifier tokens and filename
suffix matches. AST supplies full definition ranges, including decorators;
unresolved definitions use the tag line, file-only entries use the whole file.
Return unbounded, 1-based inclusive spans in Aider order; skip invalid locations
and exact duplicates. The shared packer handles overlaps and the 8192-token cap.
No LLM/GPU is used. In-memory caching leaves the checkout unchanged; parsing and
graph construction are included in retrieval latency, with no offline index.
Output is deterministic: tags are deduplicated and sorted, and the CLI re-executes
itself with PYTHONHASHSEED=0.
"""

import ast
from io import StringIO
from itertools import groupby
import os
from pathlib import Path
import re
import sys

from cvc.methods._cli import run_method
from cvc.tasks import IssueInput


_SKIP_DIRS = {
    "envs", "venv", "__pycache__", "node_modules", "build", "dist",
    "test", "tests", "testing",
}


def _source_files(repo: Path) -> list[Path]:
    files = []
    for root, dirs, names in os.walk(repo, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in _SKIP_DIRS)
        for name in sorted(names):
            if (
                not name.endswith(".py") or name.startswith((".", "test_"))
                or name.endswith("_test.py") or name in {"conftest.py", "test.py"}
            ):
                continue
            path = Path(root) / name
            if not path.is_symlink() and path.is_file():
                files.append(path)
    return sorted(files)


def _mapper(repo: Path):
    # Optional, conflicting Aider dependencies stay out of core imports.
    from aider.io import InputOutput
    from aider.repomap import RepoMap

    class MemoryRepoMap(RepoMap):
        def load_tags_cache(self):
            self.TAGS_CACHE = {}

        def get_tags_raw(self, fname, rel_fname):
            # Aider 0.86.2 appends the last capture of each tag kind twice, and tree-sitter's
            # capture order varies between processes, so which reference was double-counted
            # (and with it the PageRank weights) changed from run to run.
            return sorted(set(super().get_tags_raw(fname, rel_fname)))

    return MemoryRepoMap(
        map_tokens=8192, root=str(repo), main_model=None,
        io=InputOutput(yes=True, pretty=False, fancy_input=False, output=StringIO()),
    )


def _rank_tags(repo: Path, files: list[Path], mentioned_fnames: set[str], mentioned_idents: set[str]):
    entries = _mapper(repo).get_ranked_tags(
        [], [str(p) for p in files], mentioned_fnames, mentioned_idents,
    )
    # Aider stores multiple definitions of the same symbol in a set. Stabilize
    # ties inside each contiguous (file, symbol) group without changing its rank.
    def key(entry):
        return (entry.rel_fname, entry.name) if hasattr(entry, "name") else (entry[0], None)

    return [
        entry
        for _, group in groupby(entries, key=key)
        for entry in sorted(group, key=lambda e: getattr(e, "line", -1))
    ]


def _definitions(text: str) -> dict[tuple[int, str], tuple[int, int]]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return {}
    definitions = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = min([node.lineno] + [d.lineno for d in node.decorator_list])
            definitions[node.lineno, node.name] = (start, node.end_lineno)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    definitions[target.lineno, target.id] = (node.lineno, node.end_lineno)
    return definitions


def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...].

    `file` is relative to the repo root; lines are 1-based and inclusive. Return
    (spans, gpu_seconds) instead if this method used a GPU.
    """
    repo = repo.resolve()
    files = _source_files(repo)
    if not files:
        return []

    paths = {p.relative_to(repo).as_posix(): p for p in files}
    text = issue.problem_statement.replace("\\", "/")
    mentioned_idents = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", text))
    candidates = set(re.findall(r"(?:[A-Za-z_0-9.-]+/)*[A-Za-z_0-9.-]+\.py\b", text))
    mentioned_fnames = {
        path for path in paths
        if any(path == c or path.endswith("/" + c) or c.endswith("/" + path) for c in candidates)
    }

    ranked = _rank_tags(repo, files, mentioned_fnames, mentioned_idents)
    sources = {}
    spans = []
    seen = set()
    for entry in ranked:
        file = entry.rel_fname if hasattr(entry, "rel_fname") else entry[0]
        if file not in paths:
            continue
        if file not in sources:
            try:
                content = paths[file].read_text(errors="replace")
            except OSError:
                continue
            sources[file] = (len(content.splitlines()), _definitions(content))
        n_lines, definitions = sources[file]
        if hasattr(entry, "line"):
            if entry.kind != "def":
                continue
            line = entry.line + 1
            start, end = definitions.get((line, entry.name), (line, line))
        else:
            start, end = 1, n_lines
        if not 1 <= start <= end <= n_lines:
            continue
        key = file, start, end
        if key not in seen:
            seen.add(key)
            spans.append({"file": file, "start_line": start, "end_line": end})
    return spans


def main() -> None:
    # Aider walks sets of identifiers while building its graph, so the order of near-tied
    # definitions depends on str hashing; one fixed seed makes every run rank identically.
    if os.environ.get("PYTHONHASHSEED") != "0":
        argv = [sys.executable, "-m", "cvc.methods.repomap", *sys.argv[1:]]
        os.execve(sys.executable, argv, {**os.environ, "PYTHONHASHSEED": "0"})
    run_method(retrieve)


if __name__ == "__main__":
    main()
