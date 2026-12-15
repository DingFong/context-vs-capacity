"""Task pool from ContextBench, stratified subsets, and ephemeral repo checkouts."""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import tempfile
from collections import defaultdict
from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from cvc.bundle import Span, norm_path

DATASET = "Contextbench/ContextBench"
# Pinned so every machine sees the same tasks and gold (HF commit of 2026-01-23).
DATASET_REVISION = "c2855792b006af41c67202d33883fb9d46362853"


@dataclass(frozen=True)
class IssueInput:
    """Everything a context method may see. Deliberately has no gold fields."""

    instance_id: str
    original_inst_id: str
    repo: str
    repo_url: str
    base_commit: str
    problem_statement: str


@dataclass
class Task:
    issue: IssueInput
    gold: list[Span]
    patch: str


def tasks_from_rows(rows: Iterable[dict]) -> list[Task]:
    """Parse dataset rows; rows with an empty gold context are dropped."""
    tasks = []
    for r in rows:
        gold = [
            # Ignore ContextBench's noisy `content` field (spec §4.2 / docs/data.md); ranges only.
            Span(norm_path(g["file"]), g["start_line"], g["end_line"])
            for g in json.loads(r["gold_context"])
        ]
        if not gold:
            continue
        issue = IssueInput(
            r["instance_id"], r["original_inst_id"], r["repo"], r["repo_url"],
            r["base_commit"], r["problem_statement"] or "",
        )
        tasks.append(Task(issue, gold, r["patch"]))
    return tasks


def load_rows(config: str = "default") -> list[dict]:
    from datasets import load_dataset

    return list(load_dataset(DATASET, config, split="train", revision=DATASET_REVISION))


def load_pool(config: str = "default", source: str = "Verified") -> list[Task]:
    """Tasks drawn from `source`. The `contextbench_verified` config mixes sources, so filter."""
    return tasks_from_rows(r for r in load_rows(config) if r["source"] == source)


def select_subset(pool: list[Task], n: int, seed: int = 0) -> list[Task]:
    """Repo-stratified sample: largest-remainder quotas, seeded draw within each repo."""
    by_repo: dict[str, list[Task]] = defaultdict(list)
    for t in sorted(pool, key=lambda t: t.issue.instance_id):
        by_repo[t.issue.repo].append(t)
    exact = {r: n * len(ts) / len(pool) for r, ts in by_repo.items()}
    quota = {r: int(q) for r, q in exact.items()}
    by_remainder = sorted(exact, key=lambda r: (-(exact[r] - quota[r]), r))
    for r in by_remainder[: n - sum(quota.values())]:
        quota[r] += 1
    rng = random.Random(seed)
    chosen = [t for r in sorted(by_repo) for t in rng.sample(by_repo[r], quota[r])]
    return sorted(chosen, key=lambda t: t.issue.instance_id)


def write_issues(path: Path, issues: Iterable[IssueInput]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for issue in issues:
            f.write(json.dumps(asdict(issue)) + "\n")


def load_issues(path: Path) -> list[IssueInput]:
    with path.open() as f:
        return [IssueInput(**json.loads(line)) for line in f if line.strip()]


def _git(*args: str, cwd: Path | None = None) -> None:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")


def _ensure_bare_clone(repo_url: str, bare: Path) -> None:
    """Clone into a temp dir, then rename into place: concurrent first use is safe and a
    killed clone never leaves a half-written cache behind."""
    if bare.exists():
        return
    tmp = Path(tempfile.mkdtemp(prefix=".clone-", dir=bare.parent))
    try:
        _git("clone", "--bare", "--quiet", repo_url, str(tmp / "repo.git"))
        try:
            os.rename(tmp / "repo.git", bare)
        except OSError:
            if not bare.exists():
                raise  # lost no race; a real failure
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _bare_clone(repo_url: str, repos_dir: Path) -> Path:
    repos_dir.mkdir(parents=True, exist_ok=True)
    name = repo_url.rstrip("/").removesuffix(".git").replace("/", "_").replace(":", "_")
    bare = repos_dir / f"{name}.git"
    _ensure_bare_clone(repo_url, bare)
    return bare


def source_at(repo_url: str, base_commit: str, repos_dir: Path) -> Callable[[str], str | None]:
    """Reader of repo-relative files as they are at `base_commit`, straight from the cached bare
    clone (no checkout). The reader returns None for a path the commit does not have."""
    bare = _bare_clone(repo_url, repos_dir)
    _git("cat-file", "-e", f"{base_commit}^{{commit}}", cwd=bare)

    def read(path: str) -> str | None:
        r = subprocess.run(["git", "show", f"{base_commit}:{path}"], cwd=bare, capture_output=True)
        return r.stdout.decode("utf-8") if r.returncode == 0 else None

    return read


@contextmanager
def repo_at(repo_url: str, base_commit: str, repos_dir: Path) -> Generator[Path]:
    """Check out `base_commit` in a temporary worktree of a cached bare clone.

    The worktree is removed on exit, so checkouts never pile up against file quotas.
    """
    bare = _bare_clone(repo_url, repos_dir)
    work = Path(tempfile.mkdtemp(prefix="wt-", dir=repos_dir))
    _git("worktree", "add", "--detach", "--force", str(work), base_commit, cwd=bare)
    try:
        yield work
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(work)], cwd=bare, capture_output=True
        )
        shutil.rmtree(work, ignore_errors=True)


def make_read_lines(repo_dir: Path) -> Callable[[str], list[str]]:
    """Reader for repo-relative paths; paths escaping the repo raise FileNotFoundError."""
    root = repo_dir.resolve()

    def read(path: str) -> list[str]:
        target = (root / norm_path(path)).resolve()
        if not target.is_relative_to(root):
            raise FileNotFoundError(path)
        return target.read_text(errors="replace").splitlines()

    return read
