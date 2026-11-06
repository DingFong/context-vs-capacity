"""Structural retrieval with Aider RepoMap. Owner: Victor. Plan task T9, issue #9.

aider-chat pins versions that clash with this project's core dependencies, so RepoMap runs in
its own environment (envs/ is git-ignored). Tested recipe:

    uv venv envs/repomap --python 3.12 --managed-python
    uv pip install --python envs/repomap/bin/python "aider-chat==0.86.2" pytest
    uv pip install --python envs/repomap/bin/python --no-deps -e .

Local macOS compatibility: if importing scipy.sparse.linalg fails with the
Mach-O __thread_bss error, this laptop was verified using the following override
in this environment only (Aider itself stays at 0.86.2):

    uv pip install --python envs/repomap/bin/python --no-deps scipy==1.17.1

This overrides Aider's scipy==1.15.3 pin for local development; it does not change
uv.lock or establish the timed experimental environment. Revalidate the pinned
Linux environment before comparative runs. Upstream issue:
https://github.com/scipy/scipy/issues/25635

Run:  envs/repomap/bin/python -m cvc.methods.repomap --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/repomap.ranked.jsonl
Test: envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py

Where line numbers come from: do not parse the rendered map text (it has no ranges). Use
RepoMap(map_tokens=8192, root=..., main_model=None, io=aider.io.InputOutput(yes=True))
and its get_ranked_tags(chat_fnames, other_fnames, mentioned_fnames, mentioned_idents). It returns
ranked Tag(rel_fname, fname, line, name, kind) entries for definitions. `line` is 0-based: on the
fixture, parse_frobnicator (file line 4) comes back as line 3. Take the end line from the
definition's own extent, using Python `ast` end_lineno (including decorators).

Choices: scan Python source only (the pool is Python), excluding hidden, build,
environment and test directories/files; do not follow symlinks. Issue identifiers
are case-sensitive Python-style words. Issue paths match exact paths or path
suffixes, so a basename can mention several source files. All source files are
`other_fnames`; none are `chat_fnames`, which Aider excludes from its returned map.
Use ranked tags directly, without rendering or truncating the map. File-only
entries expand to whole files; definitions that AST cannot resolve fall back to
the single tag line. Invalid locations are skipped. Exact duplicate ranges are
removed; overlaps remain for the shared packer to deduplicate at their best rank.

No LLM, GPU or API key is used: get_ranked_tags does not require main_model.
An in-memory Aider tag cache avoids writing into the source checkout. There is
no persistent/offline index; each call includes source parsing and graph building
in its measured retrieval latency. T11 packs the unbounded ranking to 8192 tokens.
"""

import ast
from io import StringIO
from itertools import groupby
import os
from pathlib import Path
import re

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


def _rank_tags(repo: Path, files: list[Path], mentioned_fnames: set[str], mentioned_idents: set[str]):
    # Optional, conflicting Aider dependencies stay out of core imports.
    from aider.io import InputOutput
    from aider.repomap import RepoMap

    class MemoryRepoMap(RepoMap):
        def load_tags_cache(self):
            self.TAGS_CACHE = {}

    mapper = MemoryRepoMap(
        map_tokens=8192, root=str(repo), main_model=None,
        io=InputOutput(yes=True, pretty=False, fancy_input=False, output=StringIO()),
    )
    entries = mapper.get_ranked_tags(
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


if __name__ == "__main__":
    run_method(retrieve)
