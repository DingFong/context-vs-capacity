# Third-party sources

The [MIT License](LICENSE) applies to the original software written by the Context vs. Capacity contributors. The following resources have their own terms. The offline result check reads recorded measurements and requires no downloads.

## Checkpoints

| Component | Source and version | License listed on the model card |
|---|---|---|
| 4B solver and bundle tokenizer | [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), BF16, snapshot `cdbee75f17c01a7cc42f958dc650907174af0554` | Apache-2.0 |
| 30B solver | [Qwen3-Coder-30B-A3B-Instruct-FP8](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8), snapshot `dcaee4d4dfc5ee71ad501f01f530e5652438fde0` | Apache-2.0 |
| Semantic retrieval | [Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) | Apache-2.0 |
| Agentic retrieval | [OpenHands/CodeScout-4B](https://huggingface.co/OpenHands/CodeScout-4B) | Apache-2.0 |

The [solver launcher](infra/insomnia/split-test/serve_l40s.sbatch) records the default snapshots. The retrieval instructions use model names. The repository contains no model weights.

## Benchmarks and annotations

| Input | Use | License information |
|---|---|---|
| [ContextBench](https://huggingface.co/datasets/Contextbench/ContextBench/blob/c2855792b006af41c67202d33883fb9d46362853/README.md) | Default configuration, training split, Verified source. The project uses task metadata and annotated ranges. | No dataset license declared on the pinned card. |
| [SWE-bench Verified](https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified) | Issues, base commits, patches and test-based evaluation. The harness uses the [princeton-nlp identifier](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified). | No dataset-wide license identified on the cards reviewed. Check the source projects for their own terms. |
| [OpenHands/SWE-bench_Verified-locagent](https://huggingface.co/datasets/OpenHands/SWE-bench_Verified-locagent/blob/ffa2f8bf98d03bc317695ad31594cd080d503a76/README.md) | File and symbol annotations for the oracle-location control and published scoring convention. | No dataset license declared on the pinned card. |
| [OpenHands/CodeScout_Eval_Rollouts](https://huggingface.co/datasets/OpenHands/CodeScout_Eval_Rollouts) | Authors' published predictions for the [comparison with prior work](reports/codescout_vs_paper.md) only. | No separate license identified on the dataset card. |

An unspecified license does not establish redistribution rights. Check the upstream terms and obtain any necessary permission before redistributing third-party issue text, patches, source files or model artifacts. The [task manifest](data/pool.jsonl) provides the repository URL and base commit for each issue. The project license does not relicense those materials or the third-party content in experiment outputs.

## Implementations

The [OpenHands benchmark fork](https://github.com/adityasoni9998/benchmarks/tree/7cf83b841010d1cc939745a155dc53d99ff8bf22), [SWE-bench harness](https://github.com/SWE-bench/SWE-bench), [vLLM](https://github.com/vllm-project/vllm/tree/v0.10.2) and [Aider](https://github.com/Aider-AI/aider/tree/v0.86.2) run in separate environments. Their upstream licenses and dependency terms apply. For version and setup details, see [the reproduction guide](docs/reproduction.md).
