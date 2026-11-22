# 0017: Re-time all four retrieval methods on all 313 tasks; count semantic index time; split run time in three

- Status: accepted
- Date: 2026-11-21 · Decided by: Ting-Feng Huang (to be presented to the team at the Nov 21 meeting)
- Affects: Stage 2 plan W1 and W6, hardware plan test H7, `reports/stage1_summary.csv` timing columns, spec §4.6. Decision 0016 (not yet written; it will choose the card) only picks the card these runs use.

## Context
The Stage 1 timing columns are provisional, because the methods ran on different machines: CodeScout on a GCP L4 with 4 workers, semantic on an Insomnia A6000, and BM25 and RepoMap on CPUs. The plan re-times only semantic and CodeScout, on 50 tasks. BM25 and RepoMap use the CPU, and CPUs also differ between machines, so their timings cannot be compared with the others either. Without this change, the Stage 1 table would also pair quality measured on 313 tasks with timing measured on 50.

## Decision
1. **Re-time all four methods (CodeScout, semantic, BM25, RepoMap) on all 313 tasks**, on one node of the card type that decision 0016 chooses:
   - Run one method at a time, on a GPU that the Stage 2 vLLM server is not using.
   - Record `lscpu` and `nvidia-smi` for the node, and fix `--cpus-per-task`.
   - Time model loading once, separately. It is not part of any task's cost.
   - The new run supplies only the timing columns of `reports/stage1_summary.csv`. The quality columns, and the bundles that Stage 2 uses, stay from the scored Stage 1 run. Compare the re-run's spans with Stage 1, and report how many tasks differ. CodeScout is an LLM agent, so a few small differences are possible.
   - Stage 2's per-task retrieval cost uses the re-timed values for its 50 tasks.
2. **Semantic index building counts in each task's cost**, in both GPU-seconds and latency. The index is not built ahead of time and left out of the cost. All 313 tasks have a different (repo, base_commit), so no index is shared between tasks, and each task's cost is the build plus the query.
3. **W1 splits each Stage 2 run's wall time into three parts:**
   - **Solver GPU time:** vLLM's server-side processing time, summed over the task's requests.
   - **Tool time on the VM:** time spent running OpenHands actions in Docker.
   - **Other:** wall time minus the first two. This is the tunnel, the network and agent overhead.

   Queue waits and infrastructure reruns are still counted apart from all three.

## Options considered
- Re-time only semantic and CodeScout, as planned. Not chosen: BM25's and RepoMap's CPU timings would still come from other machines.
- Re-time all four methods on the 50 Stage 2 tasks only (about 2 hours). Not chosen: it is cheaper, but the Stage 1 table would show quality on 313 tasks and timing on 50.
- Build the semantic index ahead of time and leave it out of the cost. Not chosen: no task shares an index, so leaving it out would hide most of semantic's cost.
- Record only GPU time and total wall time. Not chosen: we could not tell whether slow runs are slow because of the tunnel or because of the tools.

## Accepted cost
- About 13 hours of GPU time on Insomnia, all run by Siri, the only one with the Columbia VPN. The estimate, from Stage 1 per-task times:
  - semantic: about 8 hours (313 × 93 s);
  - CodeScout: about 3.4 hours;
  - BM25 and RepoMap: about 35 minutes each.
- The serve script's 3-hour job limit means about 6 jobs.
- W1 has to read action timestamps from the OpenHands event log.

## Revisit if
- Insomnia's queue makes 313 tasks impossible before Stage 2 needs the GPU. Then re-time on the 50 Stage 2 tasks, and label the Stage 1 table as quality on 313 and timing on 50.
- The re-run's spans differ from Stage 1 on many tasks.
