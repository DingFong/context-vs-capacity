# Context vs. Capacity — Experiment Design

**Status:** Draft for team review · 2026-10-17 · Ting-Feng Huang (with Claude)
**Scope:** Where this document differs from the Oct 9 proposal, it replaces the proposal. Changes are marked **[changed]**.

---

## 1. Why this project

The course final project (Scaling LLMs, Fall 2026, 40% of the grade) is a survey plus a controlled experimental comparison. We work on Theme 11 (agent systems and their cost), extended to how agents find code and how big the solver is. Midpoint check-in: **Mon Nov 9**. Final paper, code and talk: **week of Dec 14**.

A coding agent spends compute in two places. It spends some finding the relevant code (*context acquisition*) and some on the model that writes the fix (the *solver*).

**Research question.** On one fixed hardware setup, is it more cost-effective to spend inference resources on a stronger solver or on better context acquisition?

**Hypothesis (not a conclusion).** Good context lets a small solver recover part of its gap to a large solver at a lower cost per resolved task. If the result goes the other way, that is still a valid finding as long as it is documented.

**Prior evidence.** CodeScout, Table 6: OpenHands on SWE-bench Verified, 128K context, 100 steps. The numbers are resolve rates.

| Solver | No localization | CodeScout-14B | Oracle locations |
|---|---|---|---|
| Qwen3-4B-Instruct-2507 | 13.4% | 17.2% | 19.6% |
| Qwen3-Coder-30B-A3B-Instruct | 45.2% | 46.0% | 52.0% |

Even with perfect locations, the 4B model stays far below the 30B model on resolve rate. The paper does not measure cost, though. Its context is also only a list of locations, not code. Our contribution is a cost-normalized comparison that uses richer context bundles.

## 2. Questions

- **Q1 — Allocation.** For each (context method × solver) pair, we measure resolve rate, tokens, latency and GPU-seconds. Which configurations sit on the cost-vs-success Pareto frontier?
- **Q2 — Compensation [changed].** How much of the 4B→30B gap does each context method close, and at what cost? We define
  `gap_closed(m) = (R(4B, m) − R(4B, tool)) / (R(30B, tool) − R(4B, tool))`.
  The proposal asked whether a small solver can "match or outperform" a large one. The CodeScout evidence suggests matching is unlikely, so we measure the fraction of the gap that context closes instead.
- **Secondary analysis.** Does Stage 1 context quality predict Stage 2 success on the same task? ContextBench reports a positive correlation between recall and success.

## 3. Goals, non-goals, anti-goals

**Goals**
1. Run both stages on both datasets with both solvers (the full matrix in §4.3).
2. Reproduce the CodeScout Table 6 rows for *no localization* and *oracle*, for both solvers. At N = 50 this is a **sanity check of trends**, not a full reproduction of the benchmark numbers. Reproducing the CodeScout-14B row is optional.
3. Run every timed measurement on one GPU type and one pinned software stack.
4. Deliver an IEEE two-column paper (8–10 pages plus references), a reproducible repo (README, pinned versions, fixed seeds, GPU-hours reported) and a 15-minute talk.

**Non-goals.** We will not train or fine-tune models, invent a new retrieval method, chase state-of-the-art resolve rates, run the full 500-task Verified set, or cover languages other than Python.

**Anti-goals.** The project fails even if everything else is done when:
- **The environment never runs end to end**, so one of the datasets or one of the solvers is never measured. This is the top risk.
- Timed numbers come from mixed GPU types or software versions. The course guidelines say such comparisons are invalid.
- A gold patch or gold context leaks into the agent's input outside the explicit oracle condition.

## 4. Setup (decided)

### 4.1 Models [changed]

- **Solvers:** Qwen3-4B-Instruct-2507 (small) and Qwen3-Coder-30B-A3B-Instruct (large), both in BF16.
  - *Measurable:* Qwen2.5-Coder-7B resolves only 1.8% of Verified zero-shot (SWE-Gym). Qwen3-4B resolves 13.4% and Qwen3-Coder-30B-A3B resolves 45.2%.
  - *Reproducible:* this is the same pair as CodeScout Table 6. We reproduce it first to check our setup.
  - *Consistent:* CodeScout-4B is built on Qwen3-4B, and both solvers are Qwen3-family.
  - *Fits (weights only):* both models' weights fit in BF16 on one A100 80GB. For the 30B model, our estimate is about 96KB of KV cache per token and only about 12–14GB of memory left after the weights. That holds roughly one 128K-token trajectory, so long contexts and concurrency still have to be verified (gate G2).
  - *Limitation:* the two solvers differ in specialization (general vs. coder) and architecture (dense vs. MoE with 3.3B active parameters). We compare them as two deployment options, not as a clean model-size experiment.
- **Context methods:** CodeScout-4B (agentic), Qwen3-Embedding + FAISS (semantic), and Aider RepoMap / tree-sitter (structural).

### 4.2 Data

- **Task pool [corrected 2026-10-18]:** the Hugging Face dataset `Contextbench/ContextBench`, config `default`, filtered to `source == "Verified"`, pinned to dataset revision `c2855792b006af41c67202d33883fb9d46362853`: **313 Python tasks**. `data/pool.jsonl` and `data/subset50.jsonl` are committed so every machine uses the same tasks. The `contextbench_verified` config is *not* Verified-only (it mixes 174 Verified with Multi/Poly/Pro tasks in 8 languages), so it is not used. Every pool task has human-annotated gold context (`gold_context`: a list of `{file, start_line, end_line, content}`) and an official SWE-bench test harness.
- **Data card:** construction steps, why the subset sits inside the pool, representativeness checks, and limitations are in `docs/data.md`.
- **Gold = line ranges.** Gold is defined by `start_line`/`end_line` re-read from the file at `base_commit`; the `content` field is ignored. This matches ContextBench's own evaluator (`contextbench/parsers/gold.py` @ `cd5f62e` uses only the ranges). In the pool, `content` disagrees with its range for 630 of 1,813 gold spans (262 of 313 tasks), so using `content` would change the gold.
- **Stage 1:** every task in the pool, up to about 500. Stage 1 is cheap, so it carries most of the statistical weight.
- **Stage 2:** one fixed subset of N tasks from the pool, with N ≥ 50. Gate G3 sets N, and it grows if the budget allows. Every configuration runs on the same tasks.
- Gold patches and gold spans are used **only** for evaluation and for the oracle condition.

### 4.3 Two evaluations [changed]

The reproduction and the main experiment give the solver different inputs, so we report them as **separate evaluations**. Only the `tool` runs have identical inputs in both, so they are shared.

**E1 — Reproduction of CodeScout Table 6.** Purpose: check our harness against the published numbers.

| Condition | Input added to the solver's prompt |
|---|---|
| `tool` | Nothing (same runs as in E2) |
| `oracle-loc` | Names of the gold files, modules and functions, parsed from the gold patch, in CodeScout's format |
| `codescout14b-loc` *(optional)* | CodeScout-14B's predicted locations, in CodeScout's format |

**E2 — Main experiment.** Purpose: answer Q1 and Q2.

| Condition | Seed context given to the solver |
|---|---|
| `tool` | **Tool-driven exploration (the baseline).** No seed bundle. The solver explores with its own search and read tools (ripgrep, file reads), and that exploration counts toward the solver's own cost. This equals CodeScout's "no localization" row. Its Stage 1 quality is measured from the code the agent actually viewed. |
| `semantic` | A bundle of up to 8K tokens from Qwen3-Embedding + FAISS |
| `repomap` | A bundle of up to 8K tokens from RepoMap |
| `codescout` | A bundle of up to 8K tokens built from CodeScout-4B's predicted locations |
| `oracle` | The ceiling: the ContextBench gold context, capped at 8K. *(Claude's call)* |

**Stage 1 rows.** `semantic`, `repomap` and `codescout` all produce budget-matched bundles, so they are compared with each other directly. Two more rows are reported, each with a label:
- `tool`: the context the solver actually viewed, measured from its Stage 2 runs. It is reported **per solver, without the 8K cap**. It is not budget-matched, so it cannot be compared directly with the bundle methods.
- `bm25` (Stage 1 only, no Stage 2 runs): an independent lexical retriever. It runs BM25 over the issue text and packs the results into the same 8K bundle. It is the classic baseline from the SWE-bench paper, and it gives us a non-agentic, budget-matched reference. *(Claude's call, delegated by Ting-Feng, 2026-10-18)*

> **Changed by [decision 0012](../decisions/0012-stage2-focused-4b-cost-study.md) (accepted 2026-11-19), with decisions 0013 and 0014:** Stage 2 runs the 4B only on `tool`, `semantic`, `codescout` and `oracle` (plus `bm25` if time allows; no `repomap`), all on `data/subset50.jsonl`. E1 keeps the 4B `tool` + `oracle-loc` rows; there is no 30B `oracle-loc`. The 30B runs in its official FP8 checkpoint on `tool`, plus the best 4B bundle if the budget pilot allows (0013). The 4B total is 250–300 runs, the 30B 50–100. The run counts below are the original design.

**Run counts (Stage 2).**
- E2 is 2 solvers × 5 conditions × N tasks.
- E1 adds `oracle-loc` runs (2 × N).
- With N = 50, that is 500 + 100 = **600 agent runs**, plus the optional CodeScout-14B row.

Each task–configuration pair runs once, using the model-recommended decoding settings and a fixed seed *(Claude's call, for budget)*.

### 4.4 Common context interface (owner: Ting-Feng)

- **Input:** the issue text, the repo checked out at the base commit, a token budget of 8192, and the solver's tokenizer.
- **Output (JSON):** an ordered list of `{file, start_line, end_line, content}`, using the same field names as ContextBench's gold context, plus `{method, n_tokens, latency_s, gpu_s, offline_cost_ref}`.
- **Rule:** span text is always re-read from the source file at `base_commit`, and a duplicated line is kept once, at its highest rank. Each method ranks its snippets. The interface keeps snippets in rank order until the budget is reached, counting tokens with the solver's tokenizer. The bundle goes into the solver's first message using one fixed template for all conditions.

### 4.5 Metrics

> **Changed by [decision 0012](../decisions/0012-stage2-focused-4b-cost-study.md):** the Stage 2 metrics are now split into must-have (P0) and nice-to-have (P1); the full definitions are in that decision. P0 adds, to the list below: memory footprint × solver GPU-seconds and × wall time (GB·s), the patch's file- and function-level location F1 against the gold patch, the fraction of FAIL_TO_PASS tests passed, and an automatic failure type. Primary comparisons are fixed before the runs: each bundle against `tool` on the 4B, for resolve rate and cost per resolved task, with a Holm correction; everything else is descriptive.

- **Stage 1:** precision, recall and F1 at file, block and line level, using ContextBench's definitions. Also *useful context per token* (gold-overlapping tokens ÷ bundle tokens), plus acquisition latency and GPU-seconds.
- **Stage 2:**
  - resolve rate, scored by the official SWE-bench harness
  - input and output tokens
  - number of steps
  - wall-clock time
  - **GPU-seconds per task and per resolved task**
  - peak GPU memory
- Online cost (per task) and offline cost (index building, storage) are reported separately.
- **Statistics:** report 95% confidence intervals, and use paired comparisons on the same tasks (e.g., McNemar). We claim significance only where those intervals and tests support it. Stage 1, with hundreds of tasks, carries most of the statistical weight. Stage 2 is reported mainly as a cost profile, with intervals.
- **Published claims to compare against:**
  - CodeScout Table 6
  - CodeScout-4B localization F1 on Verified: 68.52 at file level, 36.78 at function level
  - ContextBench's correlation between recall and success

### 4.6 Cost accounting

> **Changed by [decision 0012](../decisions/0012-stage2-focused-4b-cost-study.md) and the [Stage 2 hardware plan](../plans/2026-11-18-stage2-hardware.md#measurement-rules-for-any-setup-decision-0016-will-fix-them):** concurrency is 1 (one agent per GPU). Solver GPU-seconds = the sum of vLLM server-side processing time over a task's requests, which replaces the batch rule below. CPU retrieval counts 0 GPU-seconds with its latency reported; `oracle` counts 0.

- The primary cost axis is **GPU-seconds per task on the timed GPU**. The cost of acquiring context counts toward each task's total.
- Concurrency is fixed and identical for every configuration. GPU-seconds per task = the GPU wall time of a batch ÷ the number of tasks in that batch *(Claude's call)*.
- Stage 1 quality metrics can be computed on any machine. Stage 1 *timing* must be measured on the timed GPU.
- Besides GPU-seconds, report end-to-end wall-clock time and the **estimated billed cost**: VM wall-clock time × the hourly price, including setup and idle time. Budget projections (gate G3) use billed VM time.

### 4.7 Harness, hardware and environment

- **Harness [changed]:** OpenHands runs both the reproduction and the main experiments, with CodeScout's settings: 128K context and at most 100 steps. This replaces the proposal's 32K window, which was only needed for Qwen2.5-Coder.
  - **Timebox:** we have **3 working days**, counted from the day a GPU machine is available, to run one SWE-bench task end to end with OpenHands (4B solver, scored in Docker).
  - If that fails, switch to mini-swe-agent. The reproduction then compares trends (for example, how much oracle locations help the 4B model) instead of matching absolute numbers. *(Decided 2026-10-18, Ting-Feng)*
- **Platforms:**
  - **Insomnia** (free, course access): development, Stage 1, CodeScout-4B and embedding runs, pilots.
    - GPUs (RCS technical page): A6000 48GB, L40/L40S 48GB, 6× H100 80GB.
    - No Docker, only Apptainer.
    - Home is 50GB with a **150k-file quota**. Keep models and environments in scratch (`/insomnia001/depts/edu/users/<UNI>`) or inside Apptainer images.
    - Nothing is backed up, so sync results to GitHub or Drive.
    - Maintenance falls in the **2nd week of December**, so experiments must finish by the end of November.
  - **GCP** (about $400 of course credit: 4 members × $100 on separate education billing accounts; the shared project switches billing accounts as each runs out): Stage 2 timed runs on `a2-ultragpu-1g` (1× A100 80GB, BF16), plus SWE-bench scoring with Docker. Development on an L4.
    - The A100 80GB costs about $5/hr on demand (about 80 hours of budget) or about $2.2–2.5/hr as a spot instance.
- **[Changed by decision 0014 and 0012]** The A100 80GB was never obtained. Stage 2 is designed for one 48 GB GPU type (4B BF16, 30B FP8, 65,536-token context for both); the card and provider are being chosen with the hardware tests in `docs/plans/2026-11-18-stage2-hardware.md` and will be fixed in decision 0016.
- **Same-hardware rule:** every timed measurement (Stage 1 timing and all of Stage 2) uses one GPU type.
- **Budget rule:** see gate G3 (§4.8). The last-resort fallback moves Stage 2 to Insomnia: mini-swe-agent + Apptainer, with the 30B model in its official FP8 checkpoint on an L40S, stated as a limitation. *(Decision 0014 made the FP8 30B on a 48 GB card the main design, not a last resort.)* Scoring stays on a cheap GCP CPU VM.
- **Docker practicalities:**
  - A 150–200GB persistent disk holds the per-task images. Build the images on a cheap CPU VM, then attach the disk to the GPU VM.
  - Log GPU-seconds from the vLLM side, and log environment setup time separately.
  - The team develops on a shared GCP dev VM, not on laptops, because the SWE-bench images are x86.
- **Software:** versions are pinned and recorded in the repo. Every team member uses the same environment.

### 4.8 Feasibility gates: all must pass before scaling up [new]

| Gate | Pass criterion | If it fails |
|---|---|---|
| **G1 Harness** | OpenHands, with the 4B served by vLLM, completes one SWE-bench Verified task, and the official harness returns a resolved or unresolved result. This can be tested on an L4. | After 3 working days, switch to mini-swe-agent (§4.7). |
| **G2 30B serving** | Qwen3-Coder-30B-A3B in BF16 on one A100 80GB passes a stress test with one prompt of at least 120K tokens and completes 5 full agent runs without running out of memory. Record peak memory, tokens/s and the concurrency that fits. | In order: FP8 KV cache → cap the context at 64K → official FP8 weights. A context cap or FP8 KV cache **applies to both solvers**. FP8 weights are reported as a quantized-deployment deviation. State each fallback as a limitation. |
| **G3 Budget** | Pilot 5 tasks × 2 solvers (`tool` plus one bundle condition). The extrapolated GPU-hours for E1 + E2 must be ≤ 80% of the remaining credit. | In order: set N to the largest affordable value (minimum 50) → drop the optional CodeScout-14B row → use spot VMs → move Stage 2 to Insomnia (§4.7). |

Stage 1 does not depend on these gates and can start on Insomnia immediately.

## 5. Schedule (proposed) [changed: the proposal's Oct 16 milestone has passed]

| Week | Must be done |
|---|---|
| Oct 19–25 | GPU quota requested (A100 80GB in 2 regions, plus an L4). Insomnia account email checked. Environment pinned. OpenHands 3-day timebox, then the fallback decision. **Gate G1** (one SWE-bench task end to end with the 4B, scored in Docker), plus one ContextBench task producing a recall number. Task pool filtered. Taxonomy reading split among members. |
| Oct 26–Nov 1 | Stage 1 for `semantic`, `repomap`, `codescout` and `bm25` on the pool. **Gates G2 and G3**, which need the A100 80GB. |
| Nov 2–8 | E1 for the 4B: `tool` + `oracle-loc` on 50 tasks. Midpoint report written. |
| **Nov 9** | **Midpoint:** taxonomy and literature-table draft, Stage 1 results, 4B reproduction. Narrowed by decision 0011 (2026-11-13): taxonomy, Stage 1 for the four bundle methods and G1; the A100 work follows the midpoint. |
| Nov 10–23 | 30B reproduction. Full Stage 2 matrix. *(Replaced by the Stage 2 plan, `docs/plans/2026-11-19-stage2-plan.md`, after decision 0012.)* |
| Nov 24–Dec 1 | Cost, Pareto-frontier and failure-mode analysis. |
| Dec 2–14 | Paper and talk. |

**Gate:** no scaling up until the single-task end-to-end run works on each dataset.

## 6. Roles (unchanged from the proposal)

- Ting-Feng Huang: environment, common interface, CodeScout
- Byeolah Kwon: tool-driven baseline
- Siri Du: semantic retrieval, map of the field, references
- ChunYi (Victor) Tsai: RepoMap
- Everyone: literature review, analysis, writing

## 7. Decisions made after the first draft

1. ~~Which agent harness runs Stage 2 and the reproduction?~~ **Decided 2026-10-18 (Ting-Feng):** OpenHands with a 3-day timebox, falling back to mini-swe-agent. See §4.7.
2. ~~What is the tool-search baseline?~~ **Decided 2026-10-17 (Ting-Feng):** the baseline is tool-driven exploration, which is the `tool` condition in §4.3.
3. **Review concerns (2026-10-18), addressed without changing the research question:**
   - The `tool` baseline is not an independent Stage 1 retriever. It is now labeled separately, and `bm25` was added as a Stage-1-only reference (§4.3).
   - It was unverified that the 30B serves long contexts in BF16 on an A100 80GB. This is now gate G2.
   - The 600-run matrix might exceed the budget. This is now gate G3.
   - The reproduction and the 8K-bundle experiment have different inputs. They are now separate evaluations, E1 and E2.
   - 50 tasks is a small sample. N ≥ 50 is now set by G3, with paired tests and intervals, and no overclaiming.

G1 development deviation (2026-11-05, decision 0006): on the L4, the 128K
BF16-KV startup required 18.00 GiB of KV cache versus 10.85 GiB available.
The connectivity/harness pilot uses a 65,536-token cap and one sequence. This
is not a comparative measurement or a validation of 128K; the A100 and G2
requirements remain unchanged.

T12 measurement policy (2026-11-05, revised 2026-11-19, decision 0007): tool
context counts the code lines the model saw in successful file-editor views and
supported terminal reads, deduplicated without a token cap. Search hits are
metadata and do not count. For long terminal output, only the head and tail the
model was shown count; output truncated by tmux is skipped. The tail of a
clipped file-editor view is mapped to its real line numbers. Reporting re-reads
base-commit text and keeps solvers separate, explicitly labeled unbudgeted.
Unsupported and clipped plain commands are conservatively omitted; see the
decision for limitations.

## 8. Left to the builder

- Qwen3-Embedding size and the chunking strategy for semantic retrieval
- BM25 details: chunk granularity (file or function), tokenization and library
- RepoMap parameters within the 8K budget
- How CodeScout locations become code snippets (whole function vs. a window of lines)
- The exact N-task sampling (stratified by repo, fixed seed)
- The wording of the fixed prompt template
- Caching and storage of Docker images

## References

- CodeScout — https://arxiv.org/abs/2603.17829 (Table 6, §6.1)
- ContextBench — https://arxiv.org/abs/2602.05892
- SWE-Gym (zero-shot Qwen2.5-Coder results) — https://arxiv.org/abs/2412.21139
- SWE-bench — https://www.swebench.com/
- mini-swe-agent (Apptainer support, fallback) — https://github.com/SWE-agent/mini-swe-agent
- Course: *SLLM Final Project Guidelines* (Fall 2026); our proposal (Oct 9)
