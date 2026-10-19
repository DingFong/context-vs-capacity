# Context vs. Capacity

**Scaling LLMs (Columbia, Fall 2026) — final project.** Survey + controlled experimental comparison, Theme 11 (agent systems and their cost).

## What we study

A coding agent that fixes a GitHub issue spends compute in two places: **finding** the relevant code and **fixing** it. We ask: *instead of paying for a bigger solver model, is it cheaper to have cheap methods find the relevant code first and hand it to a small model?* We measure **cost per resolved task**, not just resolve rate.

**Why it matters.** CodeScout (arXiv 2603.17829, Table 6) found that good context helps a small model far more than a large one (Qwen3-4B +3.8 points vs. Qwen3-Coder-30B-A3B +0.8 on SWE-bench Verified), but compared only resolve rates. Even with perfect locations the 4B stays far below the 30B (19.6% vs. 45.2%), so whether small-model-plus-context is worth it comes down to cost, which nobody has measured.

**How.** Four ways to build an ≤8K-token context bundle (BM25, semantic retrieval, Aider RepoMap, the CodeScout-4B explorer), plus a baseline where the solver explores on its own and an oracle ceiling. Two solvers: Qwen3-4B-Instruct-2507 and Qwen3-Coder-30B-A3B-Instruct.
- **Stage 1 — is the context right?** Precision/recall against human-annotated gold context (ContextBench, 313 SWE-bench Verified tasks). Cheap; carries the statistics.
- **Stage 2 — does it get fixed, and at what cost?** The agent edits the repo; the official SWE-bench harness scores it; we log GPU-seconds, tokens and steps (50-task subset).

**Data.** 313 SWE-bench Verified tasks that ContextBench annotated with gold context; Stage 2 uses 50 of them, picked in proportion to each repository. Stage 1 is cheap enough to run on all 313, while Stage 2 runs a GPU agent per task, so it gets a subset. The subset comes from inside the 313 so every Stage 2 result can be traced to its Stage 1 score (did it fail to *find* or fail to *fix*?). How it is built, why it is representative, and its limits: [`docs/data.md`](docs/data.md).

Full design: [`docs/specs/2026-10-17-context-vs-capacity-design.md`](docs/specs/2026-10-17-context-vs-capacity-design.md). Why we chose what we chose: [`docs/decisions/`](docs/decisions/).

## Status (Oct 19)

| Done | Next |
|---|---|
| Design and midpoint plan; shared core (`src/cvc/`, 45 tests); task pool + 50-task subset; one real task verified end to end | GPU access (GCP quota, Insomnia); context methods (T6–T9); gate G1 (OpenHands runs one task); paper reading split |

Tasks live on the **[project board](https://github.com/users/DingFong/projects/1)** (issues #1–#18 = plan tasks T0–T17). Milestones: **midpoint report Mon Nov 9**, final paper/code/talk **week of Dec 14**.

## Team

| Who | Owns (proposal) | Midpoint tasks |
|---|---|---|
| Ting-Feng Huang | Environment, common interface, CodeScout | T0 access, T1–T4 core (done), T5 G1, T9 CodeScout, T13–T14 G2/G3, T15 `oracle-loc` |
| Byeolah Kwon | Tool-driven baseline | T5 G1 (with Ting-Feng), T6 BM25*, T11 trajectory spans*, T12 cost*, T15 `tool` runs |
| Siri Du | Semantic retrieval, map of the field | T7 semantic retrieval, **T16 taxonomy + literature table (lead)** |
| ChunYi (Victor) Tsai | Structural retrieval (RepoMap) | T8 RepoMap, T10 Stage 1 runner + Insomnia job* |
| Everyone | Reading, analysis, writing | Paper reading split **by Oct 21**, T17 midpoint report |

\* suggested in the plan; confirm or swap on the board.

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12 (uv installs it if missing).

```bash
git clone https://github.com/DingFong/context-vs-capacity.git && cd context-vs-capacity
uv sync                        # creates .venv with pinned versions (uv.lock)
uv run pytest                  # offline tests, should all pass
uv run pytest -m network       # also downloads ContextBench + tokenizers from Hugging Face
```

`data/pool.jsonl` (313 tasks) and `data/subset50.jsonl` (Stage 2 subset) are committed; the dataset is pinned to a fixed Hugging Face revision, so everyone sees the same tasks. Methods only ever read these issue files; gold context is used by scoring alone.

## Pipeline

```mermaid
flowchart TD
  A["<b>Task pool</b> · tasks.py<br/>issue text + repo at the base commit<br/>(gold context kept separately)"] --> B["<b>Context method</b> · yours, cvc.methods.NAME<br/>ranked, unbounded line ranges, best first"]
  B --> C["<b>Contract check</b> · contract.py<br/>repo-relative paths, valid line numbers"]
  C --> D["<b>Pack to 8,192 tokens</b> · bundle.py<br/>each line once at its best rank, text re-read from source, cut to fit"]
  D --> E["<b>Stage 1 scoring</b> · stage1.py<br/>precision / recall / useful-per-token vs gold"]
  D --> F["<b>Stage 2</b> · bundle goes into the solver's prompt<br/>(wired in after gate G1)"]
  F --> G["<b>Prediction check</b> · predictions.py"]
  G --> H["<b>Official SWE-bench harness</b><br/>resolved or not"]
  P[("gold context")] -.-> E
```

Example (`psf__requests-1142`): a method ranks `requests/models.py` 386–398 first, the packer turns its ranking into an 8K-token bundle, and Stage 1 checks it against the gold lines 332–398 in the same file. Methods never see the gold: they receive only `IssueInput` (issue text and repo), so they cannot peek at the answer.

## Adding a context method (T6–T9)

Each method is a command-line module that reads the pool and writes **ranked, unbounded** line ranges, best first. The shared packer later cuts them to 8,192 tokens and re-reads the text from the source, so do not truncate or paste code yourself.

```python
# src/cvc/methods/<name>.py  →  uv run python -m cvc.methods.<name> --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/<name>.ranked.jsonl
import argparse, json, time
from pathlib import Path

from cvc.contract import validate_ranked_line
from cvc.tasks import IssueInput, load_issues, repo_at


def retrieve(issue: IssueInput, repo: Path) -> list[dict]:
    """Ranked spans, best first: [{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...]
    `file` is relative to the repo root; lines are 1-based and inclusive."""
    raise NotImplementedError


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--repos-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as f:
        for issue in load_issues(args.pool):
            with repo_at(issue.repo_url, issue.base_commit, args.repos_dir) as repo:
                start = time.perf_counter()
                spans = retrieve(issue, repo)
                line = {"instance_id": issue.instance_id, "spans": spans,
                        "latency_s": time.perf_counter() - start, "gpu_s": 0.0}
            validate_ranked_line(line)
            f.write(json.dumps(line) + "\n")


if __name__ == "__main__":
    main()
```

Rules: read only `IssueInput` and the checked-out repo (never gold or patches); report GPU time in `gpu_s` if you use a model; time index building separately in `runs/stage1/<name>.offline.json`. Test against the small fixture repo in `tests/fixtures/tinyrepo/` and call `validate_ranked_line` in a `test_output_matches_contract` test. A method with heavy or conflicting dependencies (aider, vLLM) can live in its own environment as long as it writes this format.

## Working agreements

- **Branches:** one branch per task (`t6-bm25`, …), open a PR, merge to `main` only with `uv run pytest` green. Commit with explicit `git add <paths>`.
- **Results:** raw outputs go in `runs/` (git-ignored, back them up); small summaries and gate reports go in `reports/`.
- **Decisions** that change the spec, models, data, compute or schedule get a file in `docs/decisions/` (copy `0000-template.md`) and a line in `CLAUDE.md`.
- **Progress:** when a task is done, add one line to `reports/PROGRESS.md` (task, commit, test command, result) and close its issue.
- **Compute:** all timed runs use one GPU type (GCP A100 80GB). Ask before spending cloud credit. On Insomnia, keep repos and environments in `/insomnia001/depts/edu/users/<UNI>` (150k-file quota, no backups).

## Layout

```
src/cvc/          bundle.py (8K packing)  tasks.py (pool, repo checkout)  stage1.py (scoring)
                  contract.py (method output check)  predictions.py (SWE-bench prediction check)
scripts/          build_pool.py
data/             pool.jsonl, subset50.jsonl
docs/             specs/  plans/  decisions/
infra/            RUNBOOK.md (G1 commands)
reports/          PROGRESS.md, gate reports, Stage 1 summaries
tests/            unit tests + fixtures/tinyrepo
```
