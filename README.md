# Context vs. Capacity

**Where should a coding agent spend its GPU time?**

Team T03 · Theme 11, Agent systems and their cost · Columbia University · COMS E6998 Scaling LLMs · Fall 2026

On the same 50 software issues, **Qwen3-4B fixed 7 and Qwen3-Coder-30B fixed 20** when both agents started with the issue alone. The 30B agent used 3.48 times as much GPU time per attempt, but only 1.22 times as much per verified fix. Giving the 4B agent retrieved code yielded 5–6 fixes. We found no measurable improvement from retrieval in this sample.

[Recompute the table](#recompute-the-table) · [Repeat the experiments](docs/reproduction.md) · [Run records](reports/stage2/small/) · [Team](#team-and-contributions) · [GitHub](https://github.com/DingFong/context-vs-capacity)

## Recompute the table

From the root of this checkout, run the following command with Python 3.12. It uses only the standard library. It reads the archived measurements locally and makes no model, network, Docker or GPU calls.

```bash
PYTHONPATH=src python3 -m cvc.reproduce
```

Expect **400 attempts, 109 without scorer reports, 12.7 GPU-hours** and a separate 48-issue replication. [The reader](src/cvc/reproduce.py) matches each group to [the same 50 issues](data/subset50.jsonl), checks available SWE-bench reports and joins L40S retrieval timings by issue ID. [The cost functions](src/cvc/cost.py) calculate totals and 95% Wilson intervals. To run new inference, start with [the full experiment instructions](docs/reproduction.md).

## Repair results

Each agent can search the repository, edit files and run tests. The **tool** baseline starts with just the issue. Other conditions add initial context. A fix counts when the patch passes the official SWE-bench evaluation. All attempts contribute to cost, including failures.

| Solver | Context | Fixed | Rate (95% Wilson CI) | GPU-s/attempt | GPU-s/fix |
|---|---|---:|---:|---:|---:|
| 4B | tool | 7/50 | 14% (7.0%–26.2%) | 64.2 | 458.3 |
| 4B | bm25 | 6/50 | 12% (5.6%–23.8%) | 62.7 | 522.6 |
| 4B | codescout | 5/50 | 10% (4.3%–21.4%) | 59.6 | 595.9 |
| 4B | semantic | 5/50 | 10% (4.3%–21.4%) | 122.5 | 1,224.9 |
| 4B | oracle-loc | 7/50 | 14% (7.0%–26.2%) | 93.2 | 666.1 |
| 4B | oracle | 8/50 | 16% (8.3%–28.5%) | 60.8 | 380.2 |
| 30B | tool | 20/50 | 40% (27.6%–53.8%) | 223.3 | 558.1 |
| 30B | codescout | 20/50 | 40% (27.6%–53.8%) | 225.9 | 564.7 |

**Cost per fix** equals total solver and retrieval GPU-seconds for all 50 attempts divided by verified fixes. We use the unrounded measurements. For example, semantic retrieval adds 64.9 GPU-seconds per attempt to 57.6 seconds of solver time. With only five fixes, the total cost is about 1,225 GPU-seconds per fix. BM25 uses CPU retrieval. Its CPU time does not enter this GPU metric.

**Compute used.** The eight configurations account for 11.543 solver GPU-hours plus 1.125 retrieval GPU-hours, or **12.7 GPU-hours** rounded. We charge the same per-issue search time to both CodeScout conditions to estimate what each costs when run independently. This estimates the cost of the compared methods. It excludes pilots, replication, original Stage 1 searches, server startup, reserved idle time and CPU work. It is distinct from cluster allocation time or an invoice.

**Run selection and quality checks.** The [first VM](reports/stage2/small/stage2-small.cvc-dev-cpu.tgz) supplied 4B tool, BM25 and oracle-loc. The [second VM](reports/stage2/small/stage2-small.cvc-dev-cpu-2.tgz) supplied 4B CodeScout, semantic, oracle and 30B tool. We used the [complete 30B CodeScout run](reports/stage2/small/stage2-30b-codescout.cvc-dev-cpu.tgz) from the first VM. We excluded pilot folders, repeated copies and the second VM's earlier 48-task attempt.

- All 291 available per-issue test reports agree with the corresponding outcomes. We counted 109 additional 4B attempts as unresolved. In 53 cases we confirmed there was no scorable patch. The other 56 lack raw output to verify the cause (15 tool, 26 BM25 and 15 oracle-loc).
- The earlier 30B CodeScout run fixed 19 of 48 issues. The complete run fixed 20 of those 48. Nine outcomes changed, so similar totals can conceal different repairs. This repeat alone cannot quantify variability in all 4B conditions.

## Research questions and scope

An agent can spend GPU time searching a repository before it starts editing, or it can search with its own tools as it works. We measured both the code the agent received and the patches that passed the tests.

1. **Cost.** How much GPU time does each configuration spend per attempt and per verified fix, including failed attempts?
2. **Gap closed.** How much of the difference between the two tool baselines does 4B recover with extra context?
3. **Retrieval quality.** On the same issue, does finding more expert-annotated code predict a successful repair?

**Changes since the proposal.** We replaced Qwen2.5-Coder 3B/7B with the Qwen3 pair to avoid near-zero baseline rates and make comparison with CodeScout possible. We replaced ripgrep with BM25 and used OpenHands for interactive exploration. The available GPU memory and time budget led us to run the full retrieval study on 313 issues, concentrate the repair comparison on 4B, and run 30B in FP8 for both tool and CodeScout on one L40S per run. See the [solver choice](docs/decisions/0001-solver-pair.md), [repair study design](docs/decisions/0012-stage2-focused-4b-cost-study.md) and [hardware decision](docs/decisions/0016-stage2-l40s-and-measurement-rules.md).

## Map of the field

| Research problem | Approach and representative work | What we test |
|---|---|---|
| How can an agent explore as it reasons? | [ReAct](https://arxiv.org/abs/2210.03629) interleaves reasoning and actions. [SWE-agent](https://arxiv.org/abs/2405.15793) designs an interface for repository work. | A solver starts with the issue and uses tools independently. |
| How can we narrow a large repository? | [SWE-bench](https://arxiv.org/abs/2310.06770) includes lexical search. [Aider RepoMap](https://aider.chat/docs/repomap.html) ranks symbols using code relationships. [RepoGraph](https://arxiv.org/abs/2410.14684) models dependencies between lines. | Compare keyword overlap, repository structure and [embedding similarity](https://arxiv.org/abs/2506.05176). |
| Can a separate agent locate useful code? | [CodeScout](https://arxiv.org/abs/2603.17829) trains an agent to identify files and symbols. | Charge the search agent's GPU time to the repair attempt. |
| What counts as useful context? | [ContextBench](https://arxiv.org/abs/2602.05892) annotates relevant regions. SWE-bench executes tests on the patch. | Measure retrieval and repair separately for each issue. |

## Methods and setup

| Method | Initial information | Why include it | Implementation |
|---|---|---|---|
| Tool baseline | Issue text | Measure independent exploration at both model sizes | [OpenHands benchmark fork at 7cf83b8](https://github.com/adityasoni9998/benchmarks/tree/7cf83b841010d1cc939745a155dc53d99ff8bf22) |
| BM25 | Keyword-ranked 40-line chunks | Test inexpensive lexical matching | [BM25Okapi](src/cvc/methods/bm25.py), rank-bm25 0.2.2 |
| Semantic | Code chunks ranked by embedding similarity | Match related concepts with different wording | [Qwen3-Embedding-0.6B](src/cvc/methods/semantic.py), 512-token encoder limit, sentence-transformers 6.1.0 |
| CodeScout | Source spans resolved from predicted locations | Test a separately trained search agent | [CodeScout-4B adapter](src/cvc/methods/codescout.py) and [inference settings](infra/codescout.md) |
| RepoMap | Definitions ranked by symbol relationships | Test structural search in Stage 1 only | [RepoMap](src/cvc/methods/repomap.py), aider-chat 0.86.2 |
| Oracle-loc / oracle | Reference patch locations / expert-selected snippets | Separate localization from the remaining repair work | [Location prompts](src/cvc/oracle_loc.py) and [snippet packing](src/cvc/bundle.py) |

- **Data.** We used [313 Python issues](data/pool.jsonl) from SWE-bench Verified with ContextBench annotations. We sampled 50 proportionally by repository with seed 0. See [sampling details](docs/data.md). Retrievers receive the issue and the repository at its base commit. Only the two oracle controls use answer-derived inputs.
- **Hardware and settings.** Each solver used one NVIDIA L40S on Columbia Insomnia. Two Google Cloud `n2-standard-8` CPU VMs split the conditions. Each ran one OpenHands agent at a time, connected to vLLM through an SSH tunnel, and evaluated patches in Docker. The solvers used BF16 (Qwen3-4B-Instruct-2507) and FP8 (Qwen3-Coder-30B-A3B-Instruct). Both used vLLM 0.10.2, PyTorch 2.8.0+cu128, Transformers 4.57.6, seed 0, one active sequence, 65,536 context tokens, 4,096 output tokens per response, up to 100 steps and one attempt per condition per issue.
- **Retrieval.** Each bundle contains at most 8,192 tokens counted with the 4B tokenizer. CodeScout-4B ran at temperature 0.7 for up to 15 turns. The initial retrieval study used CPU for BM25 and RepoMap, an L4 for CodeScout and an A6000 for semantic search. We retained the original bundles for scoring and solver prompts. The GPU times below come from separate L40S measurements.
- **Timing.** We measured the change in vLLM's `request_inference_time_seconds_sum` across each attempt. We measured [semantic search](reports/stage1/retime-l40s-50/semantic_report_l40s_gpu.md) and [CodeScout](reports/stage1/retime-l40s-50/codescout_report_l40s_gpu.md) separately on the same 50 issues on L40S. Semantic cost includes rebuilding the index, excluding model loading and two warm-up calls. CodeScout includes the first task of each job. The new snippets sometimes differed, so the timings estimate the cost of the original bundles.

## Retrieval quality

We gave each retrieval method the same 8,192-token budget. The [Stage 1 summary](reports/stage1_summary.csv) reports means over all 313 issues, with empty results scored as zero. Parentheses give 95% bootstrap intervals from 1,000 task resamples with seed 0.

| Retrieval method | File F1 × 100 | Line recall (%) |
|---|---:|---:|
| BM25 | 13.3 (12.0–14.7) | 27.2 (23.5–31.0) |
| RepoMap | 5.5 (4.3–7.0) | 5.5 (3.7–7.5) |
| CodeScout | 58.7 (54.4–63.2) | 23.3 (20.0–26.5) |
| Semantic search | 20.0 (18.2–21.7) | 48.5 (44.5–52.7) |

[File F1](src/cvc/stage1.py) compares the file paths represented in the delivered snippets with the annotated file paths. A snippet from the right file can earn file credit even if it comes from the wrong function. **Line recall** counts the fraction of annotated file-and-line pairs actually present. A predicted symbol that cannot be resolved supplies no snippet.

Across the 313 tasks, semantic search returned the largest share of annotated lines, while CodeScout had the highest file F1. On the 50 repair issues the [within-method correlations](https://github.com/DingFong/context-vs-capacity/blob/1e4e47120123a3834d561584cd667863d2508dfe/reports/stage2/questions.md) between line recall and 4B repair success were weak (BM25 0.16, CodeScout 0.18, semantic 0.21). These are exploratory associations with only 5–6 successes per method. The linked earlier analysis is used only for its 4B associations.

## How the results compare with the literature

| Measure | [CodeScout study](https://arxiv.org/pdf/2603.17829) on 500 issues | T03 | What changes |
|---|---:|---:|---|
| CodeScout-4B file F1 × 100 | 68.52 | 68.65 | Our 313-task score here uses raw predicted filenames and reference patch files. |
| 4B tool → gold locations | 13.4% → 19.6% | 14% → 14% | The location gain did not appear on our 50 issues. |
| 4B tool → learned retrieval | 13.4% → 17.2% | 14% → 10% | The paper supplied 14B explorer locations. We supplied snippets from a 4B explorer. |
| 30B tool → learned retrieval | 45.2% → 46.0% | 40% → 40% | We used the same smaller sample, an FP8 solver and a 65,536-token window. |

The [file-score comparison](reports/codescout_vs_paper.md) explains why 68.65 and 58.7 differ. Evaluating the same predictions against ContextBench's broader set of relevant files gives 63.0. Scoring only files represented in the delivered snippets gives 58.7.

## Discussion

The 30B tool configuration fixed 13 more issues than the 4B baseline at about 100 extra GPU-seconds per fix. For 4B, even the gold-code control closed only one of those 13 fixes. Matching names to unique definitions can include unintended code and skipping ambiguous names can omit relevant code. Even relevant code can leave the agent unable to construct a correct patch.

The comparison between solvers also changes training, architecture and precision, so it cannot isolate the effect of parameter count. Results are limited to Python, 50 repair issues, one main attempt per condition and L40S timings. Future tests could vary the solver precision independently, repeat matched runs and measure whether reuse of an embedding index lowers the cost per fix.

## Team and contributions

| Member | UNI | GitHub | Contribution |
|---|---|---|---|
| Ting-Feng Huang | th3192 | [@DingFong](https://github.com/DingFong) | Designed the study, built the shared task, packing and scoring interfaces and the CodeScout adapter, and set up the L40S–GCP workflow. Ran CodeScout timing, the 4B snippet conditions and the 30B tool comparison, then checked paired outcomes and GPU costs. |
| Byeolah Kwon | bk2833 | [@Byeolah-Kwon](https://github.com/Byeolah-Kwon) | Implemented BM25 and measured its retrieval cost. Established the OpenHands and SWE-bench evaluation path and analyzed viewed code and failure types. |
| Siri Du | xd2179 | [@heysiridu](https://github.com/heysiridu) | Surveyed retrieval methods and evaluation benchmarks for the literature comparison. Implemented semantic retrieval and measured embedding and index construction costs on the L40S. Organized the paper and analyzed retrieval and repair results. |
| ChunYi (Victor) Tsai | ct3316 | [@gaivic](https://github.com/gaivic) | Implemented RepoMap and the shared Stage 1 scoring runner. Ran the 4B tool, BM25 and oracle-loc conditions and the complete 30B CodeScout evaluation. |

## AI tool use

| Tool | Work assisted | Verification |
|---|---|---|
| Claude Code | Experiment design, retrieval interfaces, scripts, debugging, running jobs, result summaries and drafting the paper | Checked sample selection, prompt construction, scoring logic and measurements against fixtures, run logs and per-task results. |
| OpenAI Codex | Code and infrastructure checks, experiment monitoring, presentation and paper editing, citation checks, this README and the offline results command | Compared original papers and model cards, independently summed per-task costs, checked scorer reports and tested deliberately corrupted inputs in isolated copies. |

## Repository and submission

[Data manifests](data/) define the study population. [Source](src/cvc/) implements retrieval, prompt construction and cost accounting. [Scripts](scripts/) and [infrastructure notes](infra/) describe execution. [Reports](reports/) contain the evidence. The [reproduction guide](docs/reproduction.md) separates offline analysis from new model runs.

See [the submission checklist](deliverables/) for `deliverables/T03_SLLM_Final_Paper.pdf` and `deliverables/T03_SLLM_Final_Presentation.pptx` (or `.pdf`). The final files in GitHub and CourseWorks must be identical.

## Licensing and citation

The [MIT License](LICENSE) covers the team's original software. External code, benchmark material, model weights and data retain their respective terms. See [third-party sources and licensing](THIRD_PARTY.md) for the dataset and checkpoint details.

```bibtex
@misc{t032026context,
  title  = {Context vs. Capacity: Where Should a Coding Agent Spend Its GPU Time?},
  author = {Huang, Ting-Feng and Du, Siri and Kwon, Byeolah and Tsai, ChunYi},
  year   = {2026},
  note   = {Scaling LLMs Fall 2026 Final Project, Columbia University},
  url    = {https://github.com/DingFong/context-vs-capacity}
}
```
