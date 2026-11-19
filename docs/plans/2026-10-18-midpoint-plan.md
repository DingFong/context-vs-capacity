# Context vs. Capacity — Midpoint Implementation Plan (Oct 19 – Nov 9)

> *Humans: lines addressed to "agentic workers" are instructions for AI tools; skip them.*
>
> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Narrowed on 2026-11-13 by [decision 0011](../decisions/0011-midpoint-stage1-only.md):** the midpoint covers the taxonomy, Stage 1 for the four bundle methods, and G1. G2, G3, E1 (T14–T16), the `tool` Stage 1 row (T12) and T13 move after the midpoint.

**Goal:** By Nov 9 we must have:
- the three feasibility gates passed, or their fallbacks chosen
- Stage 1 results for every bundle method
- a reproduction pilot (sanity check) of the 4B rows of CodeScout Table 6 on 50 tasks
- the taxonomy draft

**Architecture:** Each context method is a standalone CLI. It reads the task pool and writes *ranked, unbounded line ranges* to JSONL, so methods with conflicting dependencies (aider, CodeScout's vLLM) can live in separate environments. The shared package `cvc` holds everything common to all methods:
- removing duplicate lines
- filling span text from the source file at `base_commit`, which is the only source of truth
- packing spans into the 8192-token bundle
- Stage 1 scoring
- loading the task pool
- cost accounting

Agent runs use the OpenHands benchmarks fork that CodeScout used: `swebench-infer` runs the agent, and `swebench-eval` converts the output and runs the official harness.

**Tech Stack:** Python 3.12, uv, pytest, `datasets`, `transformers` (tokenizers), `rank-bm25`, `faiss-cpu`, aider-chat (RepoMap), vLLM 0.10.2, the OpenHands benchmarks fork, `swebench`.

**Spec:** `docs/specs/2026-10-17-context-vs-capacity-design.md`

**After the midpoint:** a second plan will be written once G2 and G3 have settled N, the concurrency and the platform.

## Global Constraints

- **Seed-context budget:** 8192 tokens, counted with the solver tokenizer.
- **Solvers:** `Qwen/Qwen3-4B-Instruct-2507` and `Qwen/Qwen3-Coder-30B-A3B-Instruct`, both in BF16.
- **Harness:** OpenHands, with 128K context and at most 100 steps. The timebox is 3 working days from GPU availability; the fallback is mini-swe-agent.
- **Serving fairness:** any context cap or FP8 KV cache adopted in G2 applies to **both** solvers. FP8 weights for the 30B are reported as a quantized-deployment deviation. Every run logs its full serving configuration.
- **Hardware:** every timed measurement runs on one GPU type, GCP `a2-ultragpu-1g` (1× A100 80GB).
- **No gold leakage:** gold patches and gold context are used only by evaluation and by the oracle conditions. Methods never see them; `IssueInput` in Task 3 enforces this.
- **Runs:** each task–configuration pair runs once, with model-recommended decoding and a fixed seed (`seed=0`).
- **Data:** the pool is `Contextbench/ContextBench`, config `default`, filtered to `source == "Verified"` (313 Python tasks; `contextbench_verified` mixes sources and is not used). Stage 2 uses N ≥ 50 tasks. Tasks are identified to SWE-bench by `original_inst_id`.
- **Pinned stack:** everyone uses one stack: `uv.lock` for `cvc`, plus the fork's pinned `vllm==0.10.2`. Python only.
- **Where results live:**
  - Raw outputs go in `runs/`. It is git-ignored, and after every job it is synced with `gsutil -m rsync -r runs gs://<bucket>/runs`.
  - Small results that are version-controlled go in `reports/`.
  - Insomnia has a 150k-file quota and no backups, and its maintenance falls in the 2nd week of December.
- **Git:** commit with an explicit `git add <paths>`. Never use `git commit -am`, because it skips new files. Each member works on a personal branch and merges to `main` only when tests pass. Course PDFs stay out of git.
- **Progress ledger:** when a task finishes, add one line to `reports/PROGRESS.md` with the task id, commit SHA, test command and result.
- **Gates need evidence:** a gate counts as PASS only when its report links the log or output file that shows the pass criterion was met. An agent saying "done" is not evidence.

## Review Focus

1. **A task whose `gold_context` is an empty list (`"[]"`)** is excluded from the pool when it loads. Scoring never divides by zero. (Task 3)
2. **A single ranked span bigger than the remaining budget** is cut to the lines that fit, using text re-read from the source file. A bundle never exceeds 8192 tokens. (Task 2)
3. **A method returns overlapping or duplicate ranges.** Each line is kept once, at its highest rank, so tokens and precision are never double-counted. (Tasks 2 and 4)
4. **Equivalent paths with different prefixes** (`./astropy/x.py` vs. `astropy/x.py`) compare as the same file. (Task 4)
5. **An agent run that crashes, times out, or hits 100 steps without a patch** counts as *unresolved*. Its cost is still recorded, both in GPU-seconds and in billed time. (Task 13)

## Who does what, week by week

Roles follow the proposal, rebalanced so that Ting-Feng is not the only person on the critical path. Assigning BM25 and trajectories to Byeolah, and the runner and cost to Victor (decision 0008), is **a suggestion**; the team confirms it.

| Week | Ting-Feng | Byeolah | Siri | Victor |
|---|---|---|---|---|
| Oct 19–25 | T2–T5 shared core (done). T1 own access. T6 G1 joint session (joins if possible) | T1 own access. **T6 G1 joint session (drives)**. T7 BM25 | T1 own access. T6 G1 session. T8 semantic. T17 reading split | T1 own access. T6 G1 session. T9 RepoMap |
| Oct 26–Nov 1 | T10 CodeScout. **T14 G2** | T12 trajectory spans (after G1) | T8 finish. T17 taxonomy | T9 finish. **T11 runner and Insomnia job**. T13 cost |
| Nov 2–8 | **T15 G3**. T16 (`oracle-loc`) | T16 (`tool`) | T17 literature table. T18 report | T18 report |
| **Nov 9** | Midpoint report (T18), all members | | | |

---

### Task 1: Access and accounts — everyone (own accounts; quota by whoever has GCP credit, decision 0005), Oct 19–25

- [ ] **Step 1:** Request GCP quotas: `GPUS_ALL_REGIONS` = 1, `NVIDIA_A100_80GB_GPUS` = 1 in `us-central1` and `us-east5`, and one L4. The project must be on the course-credit billing account. Create a GCS bucket for `runs/`.
  Verify: `gcloud compute regions describe us-central1 --format=json | grep -A2 A100_80GB` shows `"limit": 1.0`.
- [ ] **Step 2:** Find the Insomnia account email. Run `ssh <UNI>@insomnia.rcs.columbia.edu`, then `sinfo -o "%P %G" | sort -u`. The output goes into `infra/insomnia/NOTES.md`.
- [ ] **Step 3:** Create a shared GCP dev VM with an L4 and Docker installed (`docker run hello-world` succeeds) and add teammates via IAM. Creating the GitHub repo is Ting-Feng's call; T2 only initializes it locally.
- [ ] **Step 4 (before T14):** Create a 200GB `pd-balanced` persistent disk in the A100 zone. On a cheap CPU VM, pull the SWE-bench images for the 50 subset tasks onto it, then attach it to the A100 VM.
  Verify: `docker images | grep -c sweb.eval` prints `50`.

### Task 2: Repo skeleton and bundle core — Ting-Feng

**Files:**
- Create: `pyproject.toml`, `.gitignore` (`*.pdf`, `data/`, `runs/`, `.venv/`), `reports/PROGRESS.md`, `src/cvc/__init__.py`, `src/cvc/bundle.py`
- Test: `tests/test_bundle.py`, fixture `tests/fixtures/tinyrepo/`

**Interfaces:**
- Produces:
  - `Span(file: str, start_line: int, end_line: int, content: str = "")`: a frozen dataclass with 1-based, inclusive line numbers.
  - `dedupe_ranked(spans: list[Span]) -> list[Span]`: walks the spans in rank order and subtracts lines already covered. Each remaining piece keeps its position, so a line is kept only at its highest rank.
  - `fill_content(spans, read_lines: Callable[[str], list[str]]) -> list[Span]`: content always comes from the source file. Any content a method supplied is ignored.
  - `render_span(s) -> str`: returns exactly `f"### {s.file}:{s.start_line}-{s.end_line}\n{s.content}\n"`.
  - `pack_bundle(instance_id, method, ranked, read_lines, count_tokens: Callable[[str], int], budget: int = 8192, latency_s=0.0, gpu_s=0.0) -> Bundle`
  - `Bundle(instance_id, method, spans, n_tokens, latency_s, gpu_s, offline_cost_ref: str | None = None)`
  - `render_bundle(b) -> str`
  - `bundle_to_json` and `bundle_from_json`

- [ ] **Step 1:** Run `git init`, then `uv init --package --name cvc --python 3.12`, then `uv add datasets transformers` and `uv add --dev pytest`.
- [ ] **Step 2: Write the failing tests.** Use a whitespace tokenizer, `ws = lambda t: len(t.split())`. `read_lines` reads from `tinyrepo`.
  - `test_dedupe_preserves_rank` (Review Focus 3): `[a 5–10, a 1–20]` becomes `[a 5–10, a 1–4, a 11–20]`.
  - `test_duplicate_costs_once`: the same range twice packs to the same bundle as once.
  - `test_content_comes_from_source`: a span with wrong `content` ends up with the file's real lines once packed.
  - `test_pack_respects_budget`: `ws(render_bundle(b)) <= budget` and `b.n_tokens == ws(render_bundle(b))`.
  - `test_pack_truncates_oversize_span` (Review Focus 2): with budget 50 and a 1,000-line first span, the bundle holds one span. It has the same `start_line`, an `end_line` smaller than the original's, and it fits the budget.
  - `test_pack_keeps_rank_order`.
  - `test_json_roundtrip`.
- [ ] **Step 3:** Run `uv run pytest tests/test_bundle.py -v`. Expected: FAIL (import error).
- [ ] **Step 4:** Implement `bundle.py`. `pack_bundle` runs dedupe, then fill, then appends spans whole in rank order while they fit. The first span that does not fit is cut to the longest line-prefix that fits, and packing stops there. That cut fills the budget, so no later span could have fit anyway, and the method's ranking is respected.
- [ ] **Step 5:** Run `uv run pytest tests/test_bundle.py -v`. Expected: PASS.
- [ ] **Step 6:** Add `tests/test_tokenizer.py::test_solver_tokenizers_match`, marked `@pytest.mark.network`. It asserts that both solvers' `AutoTokenizer` give identical ids on a 2KB Python snippet. If they match, one bundle serves both solvers. If they differ, pack separately per solver and record that in spec §4.4.
- [ ] **Step 7:** Commit:
  ```bash
  git add pyproject.toml uv.lock .gitignore src tests reports docs
  git commit -m "feat: bundle core with rank-preserving dedupe and 8192-token packing"
  ```
  Then append a line to `reports/PROGRESS.md`.

### Task 3: Task pool, subset and repo access — Ting-Feng

**Files:** Create `src/cvc/tasks.py`, `scripts/build_pool.py`. Test: `tests/test_tasks.py`.

**Interfaces:**
- Produces:
  - `IssueInput(instance_id, original_inst_id, repo, repo_url, base_commit, problem_statement)`: the **only** type methods receive. It has no gold fields.
  - `Task(issue: IssueInput, gold: list[Span], patch: str)`
  - `load_pool(config="contextbench_verified") -> list[Task]`
  - `select_subset(pool, n: int, seed: int = 0) -> list[Task]`: stratified by repo.
  - `repo_at(repo_url, base_commit, repos_dir: Path) -> ContextManager[Path]`: keeps one bare clone per repo, adds a worktree on entry and removes it on exit.
  - `make_read_lines(repo_dir: Path) -> Callable[[str], list[str]]`
  - Output files: `data/pool.jsonl` and `data/subset50.jsonl`, each holding `IssueInput` rows.

- [ ] **Step 1: Write the failing tests.**
  - `test_issueinput_has_no_gold`: `{"gold", "patch", "gold_context"}` is disjoint from the field names of `IssueInput`.
  - `test_select_subset_deterministic`: the same seed gives the same ids. `len == n`, and each repo's count is within ±1 of its proportional share.
  - `test_empty_gold_excluded` (Review Focus 1).
  - `test_repo_at_cleans_up`: uses a local git fixture.
  - `@pytest.mark.network test_pool_shape`: every row has `source == "Verified"` and `language == "python"`. Print `len(pool)`.
- [ ] **Step 2:** Run `uv run pytest tests/test_tasks.py -v`. Expected: FAIL. Implement. Run `uv run pytest tests/test_tasks.py -v && uv run pytest -m network tests/test_tasks.py -v`. Expected: PASS.
- [ ] **Step 3:** Run `uv run python scripts/build_pool.py`. Then commit:
  ```bash
  git add src/cvc/tasks.py scripts/build_pool.py tests/test_tasks.py
  git commit -m "feat: task pool, stratified subset, ephemeral worktrees"
  ```
  Update PROGRESS.

### Task 4: Stage 1 scoring — Ting-Feng

**Files:** Create `src/cvc/stage1.py`. Test: `tests/test_stage1.py`.

**Interfaces:**
- Consumes: `Span`.
- Produces:
  - `PRF(precision, recall, f1)`
  - `file_scores(pred, gold) -> PRF`
  - `line_scores(pred, gold) -> PRF`: computed over sets of `(file, line)` pairs
  - `useful_per_token(pred, gold, count_tokens) -> float`
- If `pred` is empty, every value is 0.0. Paths are normalized with `posixpath.normpath` and a leading `./` is stripped.

- [ ] **Step 1: Write the failing tests.**
  - `test_line_scores_partial`: pred `a.py 1–10`, gold `a.py 6–15` gives P = R = F1 = 0.5.
  - `test_file_scores_path_normalized` (Review Focus 4).
  - `test_duplicates_not_double_counted`.
  - `test_empty_pred_zero`.
  - `test_useful_per_token`: pred lines "x y" (gold) and "z" (not gold) give 2/3.
- [ ] **Step 2:** FAIL, then implement, then run `uv run pytest tests/test_stage1.py -v`. Expected: PASS. Commit with `git add src/cvc/stage1.py tests/test_stage1.py` and update PROGRESS.

Symbol-level (block) scoring is deferred to the post-midpoint plan.

### Task 5: Method contract and validator — Ting-Feng (applies to Tasks 7–10)

Each method is `python -m cvc.methods.<name> --pool data/pool.jsonl --repos-dir <dir> --out runs/stage1/<name>.ranked.jsonl`. It writes one line per task: `{"instance_id", "spans": [{file, start_line, end_line}, ...] (ranked, unbounded; content optional and ignored), "latency_s", "gpu_s"}`. Offline indexing is timed separately and written to `runs/stage1/<name>.offline.json`. Methods read only `IssueInput` and the repo, through `repo_at`. A method may live in its own uv environment.

**Files:** Create `src/cvc/contract.py`. Test: `tests/test_contract.py`.
**Produces:** `validate_ranked_line(d: dict) -> None`, which raises `ValueError` and names the bad key.

- [ ] Write the tests first. Each of these raises: a missing `spans`; `start_line > end_line`; `start_line < 1`; negative `latency_s`. A line without `content` passes.
- [ ] Implement it and run `uv run pytest tests/test_contract.py -v` (expected: PASS). Commit with explicit `git add`, update PROGRESS, and tell the team the shared interface is ready.

### Task 6: Gate G1, harness spike — joint session, Byeolah drives (decision 0005), timebox 3 working days

**Files:**
- Create: `infra/RUNBOOK.md` (exact commands, as they were run), `src/cvc/predictions.py`, `reports/g1.md`
- Test: `tests/test_predictions.py`
- Raw outputs go in `runs/g1/`.

**Interfaces:**
- Produces: `validate_predictions(path: Path, expected_ids: set[str]) -> None`. It raises unless every line has `instance_id`, `model_name_or_path` and `model_patch`, and every `instance_id` is in `expected_ids` (SWE-bench ids, i.e. `original_inst_id`).

- [ ] **Step 1:** Write the tests first:
  - `test_missing_model_patch_raises`
  - `test_contextbench_id_rejected`: `SWE-Bench-Verified__python__...` is not a SWE-bench id.
  - `test_valid_line_passes`: uses `astropy__astropy-12907`.

  Implement, then run `uv run pytest tests/test_predictions.py -v`. Expected: PASS.
- [ ] **Step 2:** On the dev VM:
  - Clone `adityasoni9998/benchmarks`, branch `agentic_code_search`, and record its SHA in the RUNBOOK.
  - Run `git submodule update --init --recursive && make build`.
  - Run `vllm serve Qwen/Qwen3-4B-Instruct-2507 --max-model-len 131072 --seed 0`.
  - Write `.llm_config/qwen3-4b.json` with `model`, `base_url` (`http://localhost:8000/v1`) and `api_key`.

  Verify: `uv run validate-cfg .llm_config/qwen3-4b.json` passes.
- [ ] **Step 3:** Write the first `original_inst_id` from `data/subset50.jsonl` to `runs/g1/instances.txt`. Then run:
  `uv run swebench-infer .llm_config/qwen3-4b.json --dataset princeton-nlp/SWE-bench_Verified --split test --max-iterations 100 --workspace docker --select runs/g1/instances.txt`
- [ ] **Step 4:** Convert the output and score it with the official harness:
  `uv run swebench-eval <infer output.jsonl> --output-file runs/g1/results.swebench.jsonl`
  Verify:
  - `validate_predictions` passes on the converted predictions.
  - The official report lists the id under either resolved or unresolved. An unresolved result still counts as a PASS for G1.
- [ ] **Step 5:** Copy one full trajectory to `tests/fixtures/openhands_traj.json` for Task 12. Write `reports/g1.md` with PASS or FAIL, the wall time, and the paths of the infer output and the report.
- [ ] **Step 6:** If it is not PASS by the end of day 3, switch to mini-swe-agent with Docker, repeat Steps 3–5, and record the switch in spec §7. Commit with `git add infra/RUNBOOK.md src/cvc/predictions.py tests/test_predictions.py tests/fixtures/openhands_traj.json reports/g1.md` and update PROGRESS.

### Task 7: BM25 (Stage-1-only reference) — Byeolah

**Files:** Create `src/cvc/methods/bm25.py`. Test: `tests/methods/test_bm25.py`, using `tinyrepo`.

- [ ] Run `uv sync --group bm25`. The tests below are pre-written in `tests/methods/test_bm25.py` and marked `pending`:
  - `test_distinctive_identifier_ranks_first`: an issue that mentions `parse_frobnicator` ranks its defining chunk first.
  - `test_output_matches_contract`: calls `validate_ranked_line`.
- [ ] Implement BM25Okapi over code chunks, with the issue text as the query; the chunking and the tokenizer are the builder's call, recorded in the docstring. Watch them PASS. Commit with explicit `git add`.

### Task 8: Semantic retrieval — Siri

Files: `src/cvc/methods/semantic.py` and `tests/methods/test_semantic.py`.
- [ ] Run `uv sync --group semantic`. The default model is `Qwen/Qwen3-Embedding-0.6B`; the size is the builder's call, recorded in the docstring.
- [ ] The tests are pre-written in `tests/methods/test_semantic.py` and marked `pending`:
  - `@pytest.mark.model test_paraphrased_issue_hits_top3`: an issue that describes the behavior without naming the identifier has the defining chunk in its top 3.
  - `test_output_matches_contract`.
- [ ] Build the index offline per (repo, base_commit) and record its time and disk size in `semantic.offline.json`. Commit with explicit `git add`.

### Task 9: RepoMap — Victor

Files: `src/cvc/methods/repomap.py` and `tests/methods/test_repomap.py`. RepoMap runs in its own environment (`aider-chat==0.86.2`); see the recipe in `repomap.py`.
- [ ] Use `aider.repomap.RepoMap` with `map_tokens=8192`, passing the identifiers and file names mentioned in the issue as `mentioned_idents` and `mentioned_fnames`. Output each map entry as a line range in the source file.
- [ ] The tests are pre-written in `tests/methods/test_repomap.py` and marked `pending`:
  - `test_mentioned_file_in_map`
  - `test_ranges_valid`: every range satisfies `1 <= start_line <= end_line <= len(file_lines)`.
  - `test_output_matches_contract`

  Commit with explicit `git add`.

### Task 10: CodeScout adapter — Ting-Feng

**Files:** Create `src/cvc/methods/codescout.py`. Test: `tests/methods/test_codescout.py`, with fixture `tests/fixtures/codescout_out.json`.

- [ ] **Step 1:** Using the G1 environment, serve `OpenHands/CodeScout-4B` and run the fork's `benchmarks/agentic_code_search` on 3 pool instances. Save one raw output as the fixture, and record its location and format in the RUNBOOK. **Note whether the output is ordered or carries confidence scores.**
- [ ] **Step 2:** Write the tests first (`tinyrepo` plus a hand-made output in the fixture's format):
  - `test_function_location_expands_to_body`: the range comes from `ast`.
  - `test_preserves_codescout_order_when_present`
  - `test_fallback_order_functions_classes_files`: used only if the output has no order. This is an adapter design choice; disclose it in the docstring and in the paper.
  - `test_unknown_symbol_skipped_not_crash`
  - `test_output_matches_contract`
- [ ] **Step 3:** Implement `locations_to_spans(locs: dict, repo_dir: Path) -> list[Span]` and the CLI. Run `uv run pytest tests/methods/test_codescout.py -v`. Expected: PASS.
- [ ] **Step 4:** Compute the file-level F1 against the files in each gold patch (the `diff --git a/<path>` lines) and compare it with the reported **68.52**. Record the result in `reports/codescout_vs_paper.md`. Commit with explicit `git add`.

### Task 11: Stage 1 runner and Insomnia job — Victor (Ting-Feng reviews)

**Files:** Create `scripts/pack_and_score.py`, `infra/insomnia/stage1.sbatch`. Test: `tests/test_pack_and_score.py`.

**Interfaces:**
- Consumes: `pack_bundle`, `make_read_lines`, `repo_at`, `file_scores`, `line_scores`, `useful_per_token` and `validate_ranked_line`.

- [ ] **Step 1:** Write the test first. `test_runner_end_to_end`: a fake `ranked.jsonl` plus a 2-task fake pool gives `runs/stage1/<name>.scores.jsonl`, with keys `instance_id`, `file`, `line`, `useful_per_token`, `n_tokens`, `latency_s` and `gpu_s`, and every `n_tokens <= 8192`.
- [ ] **Step 2:** Implement the runner. It writes `reports/stage1_summary.csv` with the mean and 95% bootstrap CI per method and metric (1,000 resamples, `seed=0`).
- [ ] **Step 3:** Write `stage1.sbatch` with the settings Siri verified in `infra/insomnia/NOTES.md` (`--partition=burst --account=edu --gres=gpu:1 --time=04:00:00`; the course template's `--partition=gpu` does not exist for our account, `module load cuda`). Keep everything under `/insomnia001/depts/edu/users/<UNI>`, and sync `runs/` to GCS at the end.
  Verify: the job completes on 5 pool tasks.
- [ ] **Step 4:** Run all methods on the full pool.
  Verify: the summary has rows for `bm25`, `semantic`, `repomap` and `codescout`.
  Commit with `git add scripts/pack_and_score.py infra/insomnia tests/test_pack_and_score.py reports/stage1_summary.csv`.

### Task 12: Viewed spans from trajectories (Stage 1 for `tool`) — Byeolah

Files: `src/cvc/trajectories.py` and `tests/test_trajectories.py`, using the fixture from Task 6.
- [ ] Write the tests first:
  - `test_extracts_file_views`: viewing a whole file counts as all of its lines.
  - `test_ignores_failed_commands`
- [ ] Implement `viewed_spans(traj_path: Path) -> list[Span]`, covering file-read actions and `cat`, `sed -n`, `head` and `rg -n`. Watch the tests PASS. Commit with explicit `git add`.
- [ ] In `scripts/pack_and_score.py` (created by T11), report the `tool` rows per solver, **unbudgeted** and labeled as such (spec §4.3).

### Task 13: Cost accounting and budget extrapolation — Victor (decision 0008)

**Files:** Create `src/cvc/cost.py`, `scripts/estimate_budget.py`. Test: `tests/test_cost.py`.

**Interfaces:**
- Produces:
  - `RunRecord(instance_id, solver, condition, resolved: bool | None, status: str, gpu_s: float, wall_s: float, setup_s: float, in_tokens: int, out_tokens: int, steps: int, peak_mem_gb: float)`
  - `gpu_seconds_per_task(batch_start: float, batch_end: float, n_tasks: int, n_gpus: int = 1) -> float`
  - `billed_usd(vm_wall_s: float, price_per_h: float) -> float`: counts all VM time, including setup and idle time.
  - `aggregate(records) -> dict`: resolve rate with Wilson 95% CI, mean GPU-s per task, GPU-s per resolved task, and mean wall-clock time.
  - `extrapolate(vm_h_per_run: dict[str, float], n_tasks: int, n_conditions: dict[str, int], price_per_h: float) -> tuple[float, float]`: returns (VM-hours, USD). It uses **billed VM time**, not GPU-s.

- [ ] **Step 1: Write the failing tests.**
  - `test_failed_runs_count_as_unresolved` (Review Focus 5): runs with status `crash`, `timeout` or `max_steps` and `resolved=None` count in the denominator, and their costs are included.
  - `test_setup_excluded_from_gpu_s_but_billed`
  - `test_extrapolate`: `{"4b": 0.05, "30b": 0.15}` VM-hours per run, N=50, 6 conditions per solver, at $5/h, gives (60.0, 300.0).
- [ ] **Step 2:** FAIL, then implement, then run `uv run pytest tests/test_cost.py -v`. Expected: PASS. Commit with explicit `git add`.

### Task 14: Gate G2, 30B serving — Ting-Feng (needs the A100 80GB)

- [ ] **Step 1:** Run `vllm serve Qwen/Qwen3-Coder-30B-A3B-Instruct --max-model-len 131072 --gpu-memory-utilization 0.92 --seed 0`. Record the log line `Maximum concurrency for 131072 tokens per request: X`.
- [ ] **Step 2: Stress test.** Send one request with a prompt of at least 120,000 tokens (concatenated repo files) and `max_tokens=512`.
  Verify: the response's `usage.prompt_tokens >= 120000`, with no OOM.
- [ ] **Step 3:** Run 5 subset tasks under `tool` through the G1 harness. Record peak memory (`nvidia-smi --query-gpu=memory.used --format=csv -l 5`), tokens/s, and any OOM.
- [ ] **Step 4:** PASS means X ≥ 1.0, the stress test succeeds, and 5/5 runs finish without OOM.
  - If it fails, retry in this order: `--kv-cache-dtype fp8`, then `--max-model-len 65536`, then the model `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8`.
  - A context cap or FP8 KV cache is then **applied to the 4B as well**.
  - FP8 weights are recorded as a quantized-deployment deviation.
  - Update spec §4.7 accordingly.
- [ ] **Step 5:** Write `reports/g2.md` with the serving configurations, the log excerpts and the evidence paths. Commit it.

### Task 15: Gate G3, budget pilot — Ting-Feng

- [ ] **Step 1:** Run 5 subset tasks × 2 solvers × {`tool`, `oracle`}, at the configuration and concurrency from G2. `oracle` is the gold-context bundle, so this step does not depend on any Stage 1 method. Log each run as a `RunRecord`, and log the VM's total wall time.
- [ ] **Step 2:** Run `uv run python scripts/estimate_budget.py --records runs/g3/records.jsonl --n-tasks 50 --price 5.0`. PASS means projected USD ≤ 0.8 × the remaining credit, read from the GCP billing page. Write `reports/g3.md` with the projection, the chosen N and the evidence. If it fails, apply spec §4.8's fallbacks in order. Commit.

### Task 16: E1 reproduction pilot for the 4B — Byeolah (`tool`) + Ting-Feng (`oracle-loc`)

- [ ] **Step 1:** Run the 4B on all 50 subset tasks under `tool` and under `oracle-loc`. Gold locations come from `OpenHands/SWE-bench_Verified-locagent` or the fork's `gt_location.jsonl`, and go into the prompt through the fork's CodeScout §6.1 path.
- [ ] **Step 2:** Score both with `swebench-eval`, check them with `validate_predictions`, then build `RunRecord`s and run `aggregate`.
- [ ] **Step 3:** Write `reports/e1_4b.md`. Present it as a **sanity check of trends at N=50**, not a full reproduction. It covers:
  - our resolve rate with 95% CI, against CodeScout's 13.40% (`tool`) and 19.60% (`oracle-loc`)
  - average steps, against 16.09 and 16.41
  - McNemar between the two conditions

  Commit.

### Task 17: Taxonomy and literature table — Siri leads, everyone reads

- [ ] Split the core papers by Oct 21: ReAct, SWE-agent, SWE-bench (BM25 baseline), Agent Retrieval Bench, ContextBench, Aider RepoMap, RepoGraph, CodeScout and FastContext. FastContext was withdrawn from arXiv on Jun 30, 2026 ("product IP issues"); Siri, as lead, decides on #17 whether to drop it or keep it marked as withdrawn.
- [ ] Write `paper/taxonomy.md`: categories, core papers placed in each, and how the categories relate.
- [ ] Write `paper/lit_table.md`, with columns: design choices, assumptions, reported results, limitations. Commit by Nov 6.

### Task 18: Midpoint report — everyone, due Nov 9

- [ ] Write `paper/midpoint.md`, covering:
  - the taxonomy (T17)
  - `reports/stage1_summary.csv` with CIs (T11, T12)
  - the E1 4B sanity check (T16)
  - the gate outcomes (T6, T14, T15)
  - the plan to Dec 14

  Each member reviews it before submission.

---

## After the midpoint (outline; it will get its own plan)

| Dates | Work |
|---|---|
| Nov 10–23 | E1 for the 30B. The full E2 matrix at the N set by G3. Symbol-level Stage 1 scoring. `tool` Stage 1 for both solvers. Re-time the Stage 1 methods on the A100 80GB (spec §4.6). |
| Nov 24–Dec 1 | Cost and Pareto plots (GPU-s *and* billed USD), the gap-closed metric (Q2), failure modes, and the correlation between Stage 1 and Stage 2. |
| Dec 2–14 | IEEE paper (8–10 pages), README with pinned versions and GPU-hours, and the talk. Everything must be off Insomnia before the 2nd week of December. |
