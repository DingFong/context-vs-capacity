# Stage 2 hardware: current thinking and what to test

- Status: draft (2026-11-18, Ting-Feng with Claude). Not a decision. After the tests below, decision 0015 records the setup and supersedes or confirms decision 0014.
- Related: decisions 0004, 0012, 0013, 0014; spec §4.6 (cost) and §4.7 (compute); `infra/insomnia/split-test/`.

## What Stage 2 needs from hardware
1. **One GPU type for every timed number:** 4B and 30B solver runs, plus the re-timing of semantic and CodeScout retrieval. Comparing GPU-seconds across card types is invalid.
2. **Memory:** the 30B in FP8 (29.0 GiB of weights) at a 65,536-token context needs a 48 GB card (decision 0014). Both models in BF16 need an 80–96 GB card.
3. **Docker on x86 Linux** for OpenHands and the SWE-bench scorer. Insomnia has no Docker.
4. **Budget:** about $400 of GCP course credit across four accounts. Insomnia is free.

**Best setup, ignoring availability:** one 80–96 GB card, both models in BF16. Then the 30B is the model of decision 0001, with no FP8 caveat. Decision 0014 (one 48 GB card, 30B in FP8) is the fallback.

## What we found (2026-11-18, GCP project `cvc-siri-2026`)
| Option | Result |
|---|---|
| GCP G4 `g4-standard-48` (full RTX PRO 6000, 96 GB, about $4.50/h) | us-central1-b/c/f: out of stock at 17:17 and 18:11; quota passed. Other US regions: quota 0. |
| GCP G4 `g4-standard-24` (half card, 48 GB) | us-central1: out of stock. Other US regions: not offered in that configuration. |
| GCP A100 40 GB / 80 GB | Quota 0 in every region. Siri planned to request A100 80GB quota on Oct 22 (issue #1); the outcome is not recorded. |
| GCP H100 (Spot) | Quota 0. |
| GCP L4 24 GB | Quota 1 per region. G1 passed on `cvc-dev-l4` (4B only, 65,536 tokens). The 30B does not fit. |
| Insomnia `burst` | RTX A6000 48 GB (Siri was allocated one after a short queue), L40, L40S ×2, H100 80 GB ×2, R6000 ×8 (exact model unknown). Free, but no Docker. |

Nothing that requires a new quota application is considered (Ting-Feng, 2026-11-18).

## Options, in order of preference
**A. Split setup (preferred if the tests pass).** vLLM serves the solver on one Insomnia `burst` GPU. OpenHands, the task containers and the scorer run on a GCP VM with Docker. A reverse SSH tunnel joins them: the Insomnia side opens it, because a GCP VM cannot reach Insomnia without the Columbia VPN.
- Gains: 48–80 GB cards at no cost; one GPU type for all timings. The GCP VM can be CPU-only, which saves credit.
- Card choice: an H100 allows BF16 for both models (the best setup). An L40S has native FP8 for the 30B. An A6000 (Ampere) has no FP8 hardware, so the 30B in FP8 runs weight-only and slower, which biases the cost comparison against the 30B. Use the best card that can be scheduled reliably.
- Risks: queue wait, preemption on `burst`, tunnel drops, Insomnia's December maintenance (date unknown; Stage 2 is planned to Dec 6).

**B. GCP G4 when stock appears.** `g4-standard-48` gives the best setup (96 GB, BF16 for both) on one machine with Docker. `g4-standard-24` matches decision 0014. Both are unavailable today.

**C. Different cards per model on GCP** (4B on an L4, 30B elsewhere). Valid only if cost is compared in dollars at stated prices, not in GPU-seconds. This is the weakest option.

## Measurement rules for any option
- **Solver GPU time** = the sum of vLLM's server-side processing time over a task's requests, taken from vLLM's per-request timing metrics (check which metrics the installed version exports). Report end-to-end wall time and billed VM time separately. This changes spec §4.6 (GPU-seconds = batch GPU wall time ÷ tasks); decision 0015 must record it.
- **Peak memory** = weights + the largest KV-cache use during the run (from vLLM's `kv_cache_usage_perc` in `/metrics`) + overhead. Do not use `nvidia-smi`, because vLLM preallocates memory.
- **Infrastructure failures** (preemption, tunnel drop, VM restart) are rerun in full and counted in the report. They never count as unresolved.
- **Dollar figures:** Insomnia costs us nothing, so choose one reference price per GPU type, state it, and use GPU-seconds as the primary axis.

## Tests to run
| # | Test | Who / cost | Pass means |
|---|---|---|---|
| H1 | `infra/insomnia/split-test/probe.sh`: which `burst` GPUs exist (and what R6000 is), queue wait, whether a compute node reaches the internet over HTTPS and SSH | Siri (has VPN) / free | A compute node can SSH out, or can reach the login node on port 22 (then the tunnel starts from the login node) |
| H2 | `vllm_setup.sh` + `vllm_serve.sbatch`: 4B served on a `burst` GPU with G1's settings | Anyone with Insomnia access / free | `/v1/models` answers on the node; the environment stays within the file quota |
| H3 | Rerun G1 (`sympy__sympy-15875`) with OpenHands on `cvc-dev-l4` talking to the Insomnia vLLM through the tunnel | Ting-Feng via gcloud + an Insomnia user / about $1–2 | The official SWE-bench report lists the task (resolved or not), with zero infrastructure errors |
| H4 | The 30B in FP8 (and in BF16 on an H100) on the chosen card at 65,536 tokens | Insomnia user / free | The model loads, a full context fits, tool calls parse; tokens/s recorded for the 4B and the 30B |
| H5 | Metric capture on one task: GPU time from vLLM metrics, peak KV use, wall time | With H3 or H4 / free | All three numbers are logged per task by our scripts |
| H6 | Reliability: several submissions to see the queue wait per card type; kill the tunnel mid-run and confirm that the run is detected and rerun | Insomnia user / free | Wait times recorded per card type; a dropped run is detected and rerun |
| H7 | Retrieval re-timing on the same card: semantic and CodeScout without Docker | Siri (semantic), Ting-Feng (CodeScout) / free | Both run on the chosen card |
| H8 | In parallel: retry G4 in us-central1; delete the VM at once if created | Ting-Feng via gcloud / cents if created | A G4 machine can be created |

After H1–H4, write decision 0015 (setup, card, 30B precision, fallback order, measurement rules). Then run the 5-task budget pilot (gate G3) on that setup.

## Open questions for teammates
- Siri: the outcome of the Oct 22 A100 80GB + L4 quota request; which GPU semantic retrieval ran on; the date of Insomnia's December maintenance.
- Everyone: whose accounts hold the remaining credit, and how much is left.
