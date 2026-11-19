# Taxonomy: Context-Finding Methods for Coding Agents

## Categories

### 1. Agent self-exploration (no dedicated retrieval step)
Agents iteratively reason, use tools, and inspect their environment to gather information.

Papers: ReAct, SWE-agent

### 2. Lexical / structural retrieval
Retrieve relevant code using keyword matching, repository structure, or code relationships.

Papers: SWE-bench (BM25 baseline), Aider RepoMap, RepoGraph

### 3. Learned / semantic retrieval
Use learned representations or specialized models to identify relevant context.

Papers: ContextBench, CodeScout, FastContext (withdrawn)

- **CodeScout:** a separate localization step before the solver: a small LLM (Qwen3, 1.7B–14B) trained with RL to search the repo with a bash terminal and name the files, classes and functions to edit. "Learned" here means a trained search agent, not embeddings; it builds no index.

### 4. Benchmarks / evaluation frameworks
Measure retrieval quality, coding-agent performance, or both.

Papers: SWE-bench, ContextBench, Agent Retrieval Bench

## How the categories relate

## Mapping to our own methods
