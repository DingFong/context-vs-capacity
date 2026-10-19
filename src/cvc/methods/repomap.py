"""Structural retrieval with Aider RepoMap. Owner: Victor. Plan task T8, issue #9.

aider-chat pins versions that clash with this project's core dependencies, so RepoMap runs in
its own environment (envs/ is git-ignored). Tested recipe:

    uv venv envs/repomap --python 3.12
    uv pip install --python envs/repomap/bin/python "aider-chat==0.86.2" pytest
    uv pip install --python envs/repomap/bin/python --no-deps -e .

Run:  envs/repomap/bin/python -m cvc.methods.repomap --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/repomap.ranked.jsonl
Test: envs/repomap/bin/python -m pytest -p no:cacheprovider tests/methods/test_repomap.py

Where line numbers come from: do not parse the rendered map text (it has no ranges). Use
RepoMap(map_tokens=8192, root=..., main_model=aider.models.Model(...), io=aider.io.InputOutput(yes=True))
and its get_ranked_tags(chat_fnames, other_fnames, mentioned_fnames, mentioned_idents). It returns
ranked Tag(rel_fname, fname, line, name, kind) entries for definitions. `line` is 0-based: on the
fixture, parse_frobnicator (file line 4) comes back as line 3. Take the end line from the
definition's own extent, e.g. Python `ast` end_lineno. Your call, written here: how you pick
mentioned_idents/fnames from the issue text.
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
