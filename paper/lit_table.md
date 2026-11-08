# Literature Table

| Paper | Design choices | Assumptions | Reported results | Limitations |
|---|---|---|---|---|
| ReAct | | | | |
| SWE-agent | | | SWE-agent + GPT-4 Turbo resolves 12.47% of full SWE-bench (286/2,294) and 18.00% of SWE-bench Lite (54/300), best among systems tested. Vs. a RAG baseline (Lite): 8–13x more expensive but 6.7x higher resolve rate. The custom ACI contributes a 64% relative gain over a shell-only interface (both GPT-4 Turbo). Also SOTA on HumanEvalFix: 88.3% pass@1. | Cost outpaces gains: 8–13x more expensive than RAG for only 6.7x better resolve rate — cost-efficiency is questionable, not just raw performance. Absolute resolve rate stays low (12.47%); most tasks remain unsolved. Per-instance results are volatile despite stable averages across runs. Findings are tied to GPT-4 Turbo and may not generalize to other models. |
| SWE-bench (BM25 baseline) | | | | |
| Agent Retrieval Bench | | | | |
| ContextBench | | | | |
| Aider RepoMap | | | | |
| RepoGraph | | | | |
| CodeScout | | | | |
