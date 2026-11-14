<!--
Stage 1 section for paper/midpoint.md (T18). Not part of the report text.
Numbers: reports/stage1_summary.csv on PR #30 (T11). CodeScout re-scored 2026-11-14 with the timing fix
on t10-codescout (60f79c3); only latency_s and gpu_s changed, and neither is in this table.
Decisions 0009 and 0010 are on t10-codescout (PR #27); they reach main when #27 merges.
-->

## Stage 1: context quality at a fixed budget

**Setup.** Each method ranks line ranges for the 313 SWE-bench Verified tasks in the ContextBench pool (decision 0002). The ranked list is packed into one bundle of at most 8,192 tokens, counted with the Qwen3-4B-Instruct-2507 tokenizer (the two solvers' tokenizers are identical), and scored against ContextBench's gold line ranges. For each task we compute file-level and line-level recall and F1, and *useful context per token*: bundle tokens that overlap gold, divided by all bundle tokens. The table reports means over tasks. Brackets are 95% percentile bootstrap CIs over tasks (1,000 resamples). The midpoint covers the four bundle methods; the `tool` baseline and the solver runs follow after it (decision 0011).

| Method | Tasks | File recall | File F1 | Line recall | Line F1 | Useful / token | Mean bundle tokens |
|---|---|---|---|---|---|---|---|
| BM25 (Stage 1 reference only) | 313 | 0.56 [0.51, 0.60] | 0.13 [0.12, 0.15] | 0.27 [0.23, 0.31] | 0.05 [0.05, 0.06] | 0.03 [0.02, 0.03] | 8,158 |
| Semantic (Qwen3-Embedding-0.6B) | 313 | 0.73 [0.69, 0.77] | 0.20 [0.18, 0.22] | 0.48 [0.45, 0.53] | 0.11 [0.10, 0.13] | 0.06 [0.05, 0.07] | 8,185 |
| RepoMap (provisional) | 313 | 0.24 [0.21, 0.28] | 0.06 [0.04, 0.07] | 0.05 [0.04, 0.07] | 0.01 [0.01, 0.01] | 0.01 [0.00, 0.01] | 8,185 |
| CodeScout-4B | 313 | 0.54 [0.49, 0.58] | 0.59 [0.54, 0.63] | 0.23 [0.20, 0.27] | 0.26 [0.23, 0.29] | 0.47 [0.42, 0.51] | 413 |
| CodeScout-4B, non-empty bundles only | 275 | 0.61 [0.57, 0.66] | 0.67 [0.63, 0.71] | 0.26 [0.23, 0.30] | 0.30 [0.26, 0.33] | 0.53 [0.49, 0.58] | 470 |

BM25 is scored in Stage 1 only, as a sanity check, and does not enter Stage 2 (decision 0003).

**Findings.**
- **Semantic retrieval finds the most gold, CodeScout wastes the fewest tokens.** Semantic retrieval has the highest line recall (0.48), but it fills the budget, so only 6% of its tokens are gold. CodeScout returns about 400 tokens, 47% of them gold. Its line recall (0.23) is about half of semantic retrieval's and close to BM25's (0.27, CIs overlap).
- **CodeScout's small bundles are how the model behaves, not a conversion error.** It is trained to localize with high precision and names 1.10 locations per task; the authors' published runs of the same model name 1.18. 38 tasks get an empty bundle: 9 where the model gave no answer, 24 where it named code that is not in the repository, and 5 where a name matched more than one place. These count as 0 (decision 0010). The non-empty row leaves them out, so it overstates CodeScout: the dropped tasks are likely the harder ones.
- **RepoMap is provisional.** Its line recall (0.05) is far below every other method. We are checking the adapter, and the row will be replaced or removed before Stage 2 uses it.

**What this table cannot answer yet.**
- *Whether CodeScout is better or only shorter.* CodeScout uses about 400 tokens and the other methods about 8,000, so F1 and useful-per-token favour CodeScout and recall favours the methods that fill the budget. Whether a solver gains more from recall or from precision is what Stage 2 measures. Stage 1 gives the context quality that Stage 2 results will be explained with.
- *Cost.* The methods ran on different hardware, so their times are not comparable.[^hw] Qualitatively, BM25 and RepoMap need only a CPU, semantic retrieval runs an embedding model on a GPU, and CodeScout runs a 4B agent on a GPU (about 39 s per task with 4 concurrent agents on an L4). After the midpoint, every method is re-timed on one GPU type (spec §4.6), and those GPU-seconds are the cost axis of the research question.

[^hw]: BM25 and RepoMap ran on Insomnia CPU nodes; semantic retrieval on an Insomnia GPU whose type was not recorded; CodeScout on a GCP L4 (`infra/codescout.md`).
