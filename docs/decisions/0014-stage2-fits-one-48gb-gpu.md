# 0014: Stage 2 is designed to fit one 48 GB GPU (L40S class)

- Status: accepted
- Date: 2026-11-18 · Decided by: Ting-Feng
- Affects: decision 0004 (timed runs on one A100 80GB), decision 0012 (30B FP8 accuracy check against BF16), decision 0001 (30B in BF16); spec §4.6 cost and §4.7 compute; midpoint report §IV-A "Hardware", §IV-C, Table V

## Context
No A100 80GB has been obtained (decision 0004, midpoint report blocker 1). The official Qwen3-Coder-30B-A3B-Instruct-FP8 checkpoint is 29.0 GiB of weights, against 56.9 GiB in BF16 (sizes of the Hugging Face safetensors, checked 2026-11-18), so the 30B fits a 48 GB card in FP8 and the 80 GB card is no longer needed for the solver itself.

## Decision
- **Target:** every Stage 2 run, and the re-timing of the GPU retrieval methods (semantic, CodeScout), runs on one 48 GB GPU of a single type, preferably an NVIDIA L40S (Ada, native FP8). The exact card and provider are set when the GPU is booked; all timed numbers must come from that one type.
- **Models:** Qwen3-4B-Instruct-2507 in BF16 (7.5 GiB); Qwen3-Coder-30B-A3B-Instruct in the official FP8 checkpoint (29.0 GiB).
- **Context length 65,536 tokens for both solvers** (as in gate G1), KV cache in BF16. Estimated memory at 90% of a 48 GB card (about 40 GiB) minus about 2.5 GiB overhead:
  - 30B FP8: about 8.5 GiB left for KV cache, about 93K tokens (96 KiB per token), so one agent at 65,536 tokens fits with about 3 GiB to spare; two at once do not.
  - 4B BF16: about 30 GiB left, about 3 agents at a full 65,536 tokens (144 KiB per token).
- **No BF16 run of the 30B.** It does not fit 48 GB. The FP8 check in decision 0012 becomes: our 30B FP8 `tool` resolve rate, with its 95% CI, against the BF16 45.2% that CodeScout reports for the same model under OpenHands on SWE-bench Verified.

## Options considered
- A100 80GB (decision 0004): fits BF16 and FP8, but has not been obtained and costs more per hour; A100 has no FP8 hardware, so FP8 there saves memory but not time.
- A100 40GB: the 30B FP8 leaves about 3.9 GiB for KV cache, about 43K tokens, below G1's 65,536 unless the KV cache is also FP8.
- GCP G4 (RTX PRO 6000) at a fractional share: may give a 48 GB-class slice within our GCP credit; not yet checked.

## Accepted cost
- The 30B is a quantized deployment, not decision 0001's BF16 model, and no in-house BF16 comparison exists; the check against published numbers can only catch large drops.
- GCP's GPU list shows L4, RTX PRO 6000 (G4), A100/H100-class and older cards, but no L40S, so an L40S may require a provider outside our GCP credit, and that provider must allow Docker for the SWE-bench harness.
- Memory headroom for the 30B is about 3 GiB at 65,536 tokens; a longer context is not possible without an FP8 KV cache.

## Revisit if
The 5-task pilot shows the 30B running out of memory or vLLM failing to load the FP8 MoE checkpoint on the chosen card, or no 48 GB card with Docker can be booked within the credit.
