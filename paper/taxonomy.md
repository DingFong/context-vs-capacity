# Taxonomy: Context-Finding Methods for Coding Agents

## Categories

### 1. Agent self-exploration (no dedicated retrieval step)
Papers: ReAct, SWE-agent

### 2. Lexical / structural retrieval
Papers: SWE-bench (BM25 baseline), Aider RepoMap, RepoGraph

### 3. Learned / semantic retrieval
Papers: ContextBench, CodeScout, FastContext (withdrawn)

- **CodeScout:** a separate localization step before the solver: a small LLM (Qwen3, 1.7B–14B) trained with RL to search the repo with a bash terminal and name the files, classes and functions to edit. "Learned" here means a trained search agent, not embeddings; it builds no index.

### 4. Benchmarks / evaluation frameworks
Papers: SWE-bench, ContextBench, Agent Retrieval Bench

## How the categories relate

## Mapping to our own methods
