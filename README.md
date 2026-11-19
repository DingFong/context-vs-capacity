# Context vs. Capacity

**Scaling LLMs (Columbia, Fall 2026) — final project.** Survey + controlled experimental comparison, Theme 11 (agent systems and their cost).

## This week (Oct 19–25): start here

1. **Read this README and [`docs/decisions/`](docs/decisions/)** (15 min). Our Oct 9 proposal has changed: new solvers (Qwen3-4B + Qwen3-Coder-30B), one GCP A100 80GB instead of the 40GB cluster, a 313-task pool, the OpenHands harness, and BM25 replacing the ripgrep retriever. **If you disagree, comment on [#19](https://github.com/DingFong/context-vs-capacity/issues/19) by Wed Oct 21**; after that these count as team decisions. Confirm or swap the suggested owners (\*) in the Team table there too.
2. **Check your access** and reply on [#1](https://github.com/DingFong/context-vs-capacity/issues/1): can you log in to Insomnia (course email), and did you receive GCP course credit? Whoever has credit requests the GPU quota. Claim your papers on [#17](https://github.com/DingFong/context-vs-capacity/issues/17) by Oct 21.
3. **Start your method** (table under *Adding a context method*). That is your only coding task this week; your other tasks in the Team table come later and have their own issues.
4. **Post your free times for the joint G1 session on [#6](https://github.com/DingFong/context-vs-capacity/issues/6).** The date is fixed once [#1](https://github.com/DingFong/context-vs-capacity/issues/1) shows who has GCP credit and that person has created the shared VM (G1 needs an x86 Linux machine with Docker, so a Mac will not do).

`DingFong` is Ting-Feng's GitHub account.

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
| Design and midpoint plan; shared core (`src/cvc/`, tests green); task pool + 50-task subset; one real task run through the Stage 1 pipeline (the end-to-end G1 run has not happened yet) | GPU access (GCP quota, Insomnia); context methods (T7–T10); gate G1 (OpenHands runs one task); paper reading split |

Tasks live on the **[project board](https://github.com/users/DingFong/projects/1)** (issues #1–#18 = plan tasks T1–T18). Milestones: **midpoint report Mon Nov 9**, final paper/code/talk **week of Dec 14**.

## Team

| Who | Owns (proposal) | Midpoint tasks |
|---|---|---|
| Ting-Feng Huang | Environment, common interface, CodeScout | T2–T5 core (done), T10 CodeScout, T14–T15 G2/G3, T16 `oracle-loc` |
| Byeolah Kwon | Tool-driven baseline, which now means the `tool` condition: the solver explores with its own tools (decision 0003). BM25 replaces the proposal's ripgrep retriever as the Stage 1 keyword reference | **T6 G1 joint session (drives)**, T7 BM25*, T12 trajectory spans*, T16 `tool` runs |
| Siri Du | Semantic retrieval, map of the field | T8 semantic retrieval, **T17 taxonomy + literature table (lead)**: this is the proposal's "Map of the Field" and references |
| ChunYi (Victor) Tsai | Structural retrieval (RepoMap) | T9 RepoMap, T11 Stage 1 runner + Insomnia job*, T13 cost (decision 0008) |
| Everyone | Reading, analysis, writing | **T1 own access** (Insomnia login, GCP course credit?), **T6 G1 joint session this week**, paper reading split **by Oct 21**, T18 midpoint report |

\* suggested in the plan; confirm or swap on [#19](https://github.com/DingFong/context-vs-capacity/issues/19) by Oct 21.

## What to read

| Read | Why | Time |
|---|---|---|
| **This README** | goal, data, team, how to start | 10 min |
| **[`docs/decisions/`](docs/decisions/)** | why we differ from the proposal (new solvers, task pool, shared setup). **Decided by Ting-Feng; please review and push back if you disagree** | 5 min |
| [`docs/data.md`](docs/data.md) | how the 313/50 tasks were built, representativeness, limitations (feeds the paper's method section) | 5 min |
| Your board issue + your method file | exactly what to build | — |
| [`docs/specs/`](docs/specs/) design | full experiment design; the source for the paper's setup section | when you need detail |
| [`docs/plans/`](docs/plans/) plan | step-by-step tasks; read only your own (same text as your issue) | as needed |
| [`infra/RUNBOOK.md`](infra/RUNBOOK.md) | commands for the joint G1 session | at the session |
| `AGENTS.md` / `CLAUDE.md` | rules for AI assistants (Claude Code, Codex, ...). Any tool, or none, works | skip |

The decision records and `reports/PROGRESS.md` also document which steps were AI-assisted, which helps with the paper's required AI-tool-use statement.

## Glossary

| Term | Meaning |
|---|---|
| **Stage 1 / Stage 2** | Stage 1 checks if a method's context matches the gold code (313 tasks, no solving). Stage 2 lets a solver fix the issue and runs the hidden tests (50 tasks) |
| **bundle** (= seed context) | the ≤8,192-token block of code a method's ranking is packed into and given to the solver |
| **gold context** | the code a human marked as needed to fix the issue (ContextBench) |
| **`tool`** | baseline condition: no bundle; the solver searches the repo with its own tools |
| **`oracle`** | ceiling condition: the bundle is the gold context itself |
| **`oracle-loc`** | CodeScout's ceiling: the prompt lists the gold file/function *names* (no code); used only to reproduce their paper |
| **E1 / E2** | E1 = reproduce CodeScout Table 6 (`tool` vs `oracle-loc`); E2 = our main experiment (all methods × both solvers) |
| **Insomnia** | Columbia's shared GPU cluster (Slurm jobs, no Docker, 150k-file quota). Course access comes by email; we use it for development and Stage 1 |
| **G1 / G2 / G3** | gates before scaling up. G1: one task runs end to end and gets an official score. G2: the 30B model serves long contexts on the A100 80GB. G3: a 5-task pilot shows the full run fits the budget |
| **T1–T18 / #1–#19** | T-numbers are plan tasks and match their issue numbers (T7 = issue #7). #19 is the proposal review |
| **pending / xfail / `XPASS(strict)`** | pre-written tests marked "expected to fail" until your `retrieve()` exists. When they start passing, pytest reports `XPASS(strict)`: delete the `pending` marker. They are not broken tests |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12 (uv installs it if missing).

```bash
# accept the GitHub invite first; the repo is private
gh repo clone DingFong/context-vs-capacity && cd context-vs-capacity   # or git clone over HTTPS with your GitHub login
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

## Adding a context method (T7–T10)

Your file already exists. Fill in **one function**, `retrieve(issue, repo)`, and make its tests pass. Edit only your method file and its test file. Your method's libraries are already declared: install them with `uv sync --group bm25` or `uv sync --group semantic`. RepoMap runs in its own environment, so follow the recipe in `repomap.py`. Need another library? Ask on your issue: one person updates `uv.lock`, so parallel branches don't conflict. The shared command line (`src/cvc/methods/_cli.py`) handles everything else: reading the pool, checking out each repo, timing, the contract check, and writing the output.

| Method | Owner | Edit this file | Its tests | Issue |
|---|---|---|---|---|
| BM25 (Stage 1 reference) | Byeolah | `src/cvc/methods/bm25.py` | `tests/methods/test_bm25.py` | #7 |
| Semantic (Qwen3-Embedding + FAISS) | Siri | `src/cvc/methods/semantic.py` | `tests/methods/test_semantic.py` | #8 |
| RepoMap (Aider) | Victor | `src/cvc/methods/repomap.py` | `tests/methods/test_repomap.py` | #9 |
| CodeScout-4B | Ting-Feng | `src/cvc/methods/codescout.py` | `tests/methods/test_codescout.py` | #10 |

**What `retrieve` returns:** ranked spans, best first, with no length limit, for example `[{"file": "pkg/mod.py", "start_line": 10, "end_line": 42}, ...]`. Paths are relative to the repo root; lines are 1-based and inclusive. The shared packer later cuts the list to 8,192 tokens and re-reads the text from the source, so do not truncate or paste code yourself. If your method uses a GPU, return `(spans, gpu_seconds)`.

**Workflow:**
1. `git switch -c t7-bm25` (your task number and method).
2. Read the docstring at the top of your file: what to build, which choices are yours, how to run it.
3. Implement `retrieve`. Its tests are already written and marked `pending`. While `retrieve` raises `NotImplementedError` they count as expected failures, so `main` stays green. Once your code works, pytest reports `XPASS(strict)`, which is your cue to delete the `pending` marker. You may add more tests.
4. Test on the tiny fixture repo (`uv run --group <name> pytest tests/methods/test_<name>.py`; semantic's model test also needs `-m "model or not model"`), then run on the real pool:
   `uv run python -m cvc.methods.<name> --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/<name>.ranked.jsonl`
5. Open a PR. Merge once `uv run pytest` is green.

**Rules:** read only the `IssueInput` and the checked-out repo, never gold context or patches. Time any index building separately, in `runs/stage1/<name>.offline.json`. A method with heavy or conflicting dependencies (aider, vLLM) may run in its own environment, as long as it writes the same output format.

## Working agreements

- **Branches:** one branch per task (`t7-bm25`, …), open a PR, merge to `main` only with `uv run pytest` green. Commit with explicit `git add <paths>`.
- **Other tasks** (T11–T13) add new modules rather than filling in `retrieve()`; their issues name the files.
- **AI tools** are welcome. Note significant AI help in your PR description, because the paper needs an AI-tool-use statement.
- **Results:** raw outputs go in `runs/` (git-ignored, back them up); small summaries and gate reports go in `reports/`.
- **Decisions** that change the spec, models, data, compute or schedule get a file in `docs/decisions/` (copy `0000-template.md`) and a line in `AGENTS.md`.
- **Progress:** when a task is done, add one line to `reports/PROGRESS.md` (task, commit, test command, result) and close its issue.
- **Compute:** all timed runs use one GPU type (GCP A100 80GB). Ask before spending cloud credit. On Insomnia, keep repos and environments in `/insomnia001/depts/edu/users/<UNI>` (150k-file quota, no backups).

## Layout

```
src/cvc/          bundle.py (8K packing)  tasks.py (pool, repo checkout)  stage1.py (scoring)
                  contract.py (method output check)  predictions.py (SWE-bench prediction check)
src/cvc/methods/  _cli.py (shared command line)  bm25.py  semantic.py  repomap.py  codescout.py
scripts/          build_pool.py
data/             pool.jsonl, subset50.jsonl
docs/             specs/  plans/  decisions/
infra/            RUNBOOK.md (G1 commands)
reports/          PROGRESS.md, gate reports, Stage 1 summaries
tests/            unit tests, fixtures/tinyrepo, methods/ (one test file per method)
```
