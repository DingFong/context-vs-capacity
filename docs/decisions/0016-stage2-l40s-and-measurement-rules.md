# 0016: Stage 2 runs on Insomnia L40S + GCP CPU VM; serving cap and measurement rules

- Status: accepted
- Date: 2026-12-02 · Decided by: Ting-Feng Huang
- Affects: decisions 0014 (confirmed), 0015 (superseded — fallback not triggered), 0017 (timed card filled in); `docs/plans/2026-11-18-stage2-hardware.md`, `docs/plans/2026-11-19-stage2-plan.md` (W1, W6, G3, Phases 4–5); spec §4.6, §4.7

## Context
Hardware tests H1–H4 on Insomnia and GCP completed with all four gates passing (`#33`):
- **H1 (2026-11-19, Siri):** Insomnia compute nodes can SSH out (`srun --overlap` reverse tunnel works).
- **H2 (2026-11-23, Siri):** L40S serves `Qwen/Qwen3-4B-Instruct-2507` (BF16, 65,536 tokens) on vLLM 0.10.2 and exposes `vllm:request_*_time_seconds_{sum,count}` and cache usage gauges.
- **H3 (2026-12-01, Byeolah):** End-to-end G1 run (`sympy__sympy-15875`) succeeded across Insomnia vLLM + reverse SSH tunnel + GCP CPU-only VM (`cvc-dev-cpu`, `n2-standard-8`), surfacing two serving fixes: pin `transformers<5` (`4.57.6`) for vLLM 0.10.2, and cap per-reply tokens (`max_output_tokens: 4096`) to prevent 4B repetition loops near 65K.
- **H4 (2026-12-02, Ting-Feng):** On Insomnia **L40S** (46 GB, native FP8), 30B FP8 loaded cleanly (`29.10 GiB`, `10.36 GiB` KV cache, `1.73x` max concurrency at 65K, `qwen3_coder` tool calls parsed, 500-token decode `5.51–6.01 s`, 14 min queue) and 4B BF16 loaded cleanly (`7.61 GiB`, `32.18 GiB` KV cache, `3.58x`, `6.66–6.68 s`, 30 s queue). On **RTX A6000** (49 GB), queue waits were 59–100 min and vLLM fell back to Marlin weight-only FP8 (*"may degrade performance for compute-heavy workloads"*). **H100** remained fully allocated with queued jobs (`>5 min` `PD`).

Because H1–H3 succeeded, the proposed GCP-L4 4B-only fallback (`0015`) is not triggered.

## Decision
1. **Single timed GPU card:** Insomnia `burst` **NVIDIA L40S 46 GB** (`--gres=gpu:l40s:1`) for all Stage 2 solver runs (4B BF16 and 30B FP8) and all Stage 1 retrieval re-timing (`0017`).
2. **Agent and evaluation host:** GCP CPU-only VM (`n2-standard-8`, e.g. `cvc-dev-cpu`) running Docker, OpenHands (`~/benchmarks`), and the official SWE-bench harness, joined to Insomnia vLLM via `srun --overlap` reverse SSH tunnel + `socat`.
3. **Pinned serving configuration:**
   - Environment: vLLM `0.10.2`, PyTorch `2.8.0+cu128`, `transformers<5` (`4.57.6`).
   - vLLM flags: `--dtype bfloat16 --max-model-len 65536 --max-num-seqs 1 --seed 0 --enable-auto-tool-choice`, with `--tool-call-parser hermes` (4B) and `--tool-call-parser qwen3_coder` (30B FP8).
   - OpenHands reply cap: **`max_output_tokens: 4096`** for all Stage 2 runs (prevents runaway 65K-token loops observed in H3).
4. **Measurement rules (for W1 and reporting):**
   - **Solver GPU time:** delta of vLLM's `vllm:request_inference_time_seconds_sum` before and after each task at concurrency 1 (with `prefill`, `decode`, and `queue` deltas also logged for P1-4, and `vllm:request_inference_time_seconds_count` checked for counter resets).
   - **Three-way wall-time split (0017):** `wall_s = solver_gpu_s + tool_time_s + other_time_s`, where `tool_time_s` is summed from OpenHands action→observation event timestamps on the VM.
   - **Peak memory & memory-time (0012 P0-4):** `peak_mem_gb = weights_gb + longest_request_tokens * kv_bytes_per_token / 1024^3 + overhead_gb` (`7.61 GiB` + `144 KiB/tok` for 4B; `29.10 GiB` + `96 KiB/tok` for 30B FP8), cross-checked with vLLM `kv_cache_usage_perc` / `gpu_cache_usage_perc`.
   - **Infrastructure failures:** preemption, tunnel drop, or vLLM counter reset (`after < before`) are flagged as `infra_error`, rerun in full, and counted separately—never scored as unresolved.
   - **CPU retrieval & dollars:** CPU-only retrieval (`bm25`, `repomap`) counts as `0` GPU-seconds with `latency_s` reported alongside; Insomnia GPU time is free (reported in GPU-seconds with one stated reference rate if needed), and GCP budget tracking (`W7`) counts billed GCP VM wall-hours (`wall_s + setup_s`) only.

## Options considered
- **Insomnia H100 (80 GB, 30B in BF16):** all 6 H100s were allocated with long queues (`>5 min` `PD` even for a probe); unreliable for a 4-day Stage 2 window.
- **Insomnia RTX A6000 (49 GB):** 59–100 min queue waits and lacks native FP8 compute, causing Marlin fallback that would bias compute-heavy prefill against the 30B.
- **GCP L4 4B-only fallback (`0015`):** superseded because H1–H3 passed end to end and 30B FP8 runs cleanly on L40S.

## Accepted cost
- Stage 2 keeps decision `0014`'s 65,536-token context and FP8 quantization for the 30B (not BF16 at 128K), and uses `max_output_tokens: 4096` rather than uncapped replies.
- Insomnia queue waits and 3-hour `burst` job restarts remain operational risks managed by W4.

## Revisit if
L40S queues on `burst` stall Stage 2 past Dec 6 or Insomnia maintenance moves earlier, in which case the fallback cuts in `docs/plans/2026-11-19-stage2-plan.md` apply in order.
