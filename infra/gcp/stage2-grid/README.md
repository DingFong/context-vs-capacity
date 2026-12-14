# Stage 2 runs without anyone at the keyboard

These files run a list of Stage 2 runs (one task, one condition, one solver each) on a GCP CPU VM while the solver is served from an Insomnia L40S. They follow `infra/STAGE2_RUNBOOK.md` sections 1 and 3; what they add is that nothing has to be typed when the GPU allocation starts, and that a preempted allocation is picked up again.

| File | Runs on | What it does |
|---|---|---|
| `one.sh` | VM | One run: the runbook's section 3 as a script (the December 8 pilot's script plus a solver argument). Every attempt gets its own folder `runs/stage2/<condition>/<instance>.<solver>.XXXXXX/` with `run.log`, `exit-code`, what the server reported it was serving (`served-models.json`, `served-version.json`) and, when it worked, `record.jsonl`. The scorer's run ID is `stage2-XXXXXX`, different for every attempt, because the scorer's container name contains it and a container left by an interrupted run would otherwise block the retry. |
| `grid.sh` | VM | Works through a queue file (`<4b\|30b> <condition> <instance_id>` per line). Waits while the solver is not reachable. A run is done when one attempt has `record.jsonl` and exit code 0. A failed run is tried at most three times; attempts that failed because the solver went away are marked with a file `outage`, do not count toward the three and are limited to ten. A run that takes longer than `RUN_LIMIT` (default 3 hours) is stopped and counts as failed. Can be started again at any time. Exit code 3 means some run is not done. |
| `make_queue.py` | where the inputs are | Writes the queue. All conditions of a task run back to back, and the order within a task rotates so that each condition is first, second, third and last equally often and follows every other condition equally often. Whatever a task's first run pays (a cold image or disk cache) is then spread evenly over the conditions. |
| `../../insomnia/split-test/serve_l40s_tunnel.sbatch` | Insomnia | Starts `serve_l40s.sbatch` unchanged, opens the reverse tunnel to the VM and reopens it when it drops. Ends by itself after 45 minutes without a request. |

## Set-up used on 2026-12-14 (decision 0023)

- VM `cvc-dev-cpu-2` in project `cvc-siri-2026`, zone `northamerica-northeast2-b`: a copy of `cvc-dev-cpu`'s disk, enlarged to 300 GB, fixed address `34.130.169.154` (`cvc-dev-cpu-2-ip`). It stops by itself 30 hours after each start (`--max-run-duration`). After a stop, start it, then start the relay and the queue again (below).
- Work folder on the VM: `~/cvc-stage2` (`src`, `scripts`, `data` from `main` at the commit in `SOURCE_COMMIT`; inputs under `runs/`; these scripts under `driver/`). OpenHands fork: `~/codescout/benchmarks` at `7cf83b8`.
- Relay and queue on the VM, each in a `tmux` session:
  ```bash
  tmux new -d -s relay 'socat TCP-LISTEN:8000,bind=172.17.0.1,fork,reuseaddr TCP:127.0.0.1:8001'
  cd ~/cvc-stage2 && tmux new -d -s grid "CVC_ROOT=$HOME/cvc-stage2 bash driver/grid.sh runs/stage2/<queue file> >> grid.log 2>&1"
  ```
- Solver job, submitted from the checkout on Insomnia (`PORT` is set so that it cannot collide with another server on the same node):
  ```bash
  sbatch --export=ALL,PORT=8017,VM_IP=34.130.169.154,TUNNEL_USER=<VM account>,TUNNEL_KEY=$HOME/.ssh/cvc_cpu2_tunnel,VM_KNOWN_HOSTS=$HOME/.ssh/cvc_cpu2_known_hosts \
      infra/insomnia/split-test/serve_l40s_tunnel.sbatch
  ```
- Tunnel key: made on Insomnia, authorized in the VM account's `~/.ssh/authorized_keys` with `restrict,port-forwarding,permitopen="127.0.0.1:1",permitlisten="127.0.0.1:8001",command="/bin/false",expiry-time="20261221000000Z"`. Checked on 2026-12-14: the tunnel opens; a shell and a listener on another port are refused.

## Inputs built on 2026-12-14

All prompt sets come from `scripts/run_stage2.py prepare` on `data/subset50.jsonl` (runbook section 2).

| Condition | Tasks | Built from | First 12 characters of the SHA-256 of `<condition>.prompts.jsonl` |
|---|---|---|---|
| `tool` | 50 | the issue text only | `1510f7f93a90` |
| `oracle-loc` | 49 | `runs/stage1/gt_locations.jsonl`; `astropy__astropy-13398` has no gold locations and is left out until the team decides | `facfda62` (first 8) |
| `codescout` | 50 | bundles packed by `scripts/pack_and_score.py --write-bundles` from the 50 rows of `reports/stage1/codescout.ranked.jsonl`; 6 bundles are empty, so those prompts equal `tool` | `232cb658` (first 8) |
| `oracle` | 50 | bundles packed the same way from a ranked file that lists each task's gold line ranges in the order `cvc.tasks.load_pool()` gives them; no bundle reaches the 8,192-token budget (largest 5,576). The first five rows reproduce the December 8 pilot file (`38b3b820…`) | `2d631dbd4cf8` |

The `gpu_s` inside the `codescout` bundles is the Stage 1 value. The re-timed L40S value (decision 0017) replaces it in the analysis, not in the records.

Queue: `python3 infra/gcp/stage2-grid/make_queue.py 4b tool oracle-loc codescout oracle > runs/stage2/queue-4b-four.txt` (199 runs).

Six of the 50 task images were not on the VM. They were downloaded before the first run (`~/cvc-stage2/pull.log`), so that no timed run includes a download.

## Looking at progress

`tail ~/cvc-stage2/grid.log` on the VM shows one line per started run and a line for every failure. A failed attempt can also contain a `record.jsonl`, so count finished runs by exit code:

```bash
cd ~/cvc-stage2 && grep -lx 0 runs/stage2/*/*.4b.*/exit-code | wc -l
```

When the queue ends, `grid.log` lists every run that is not done, and every scored run whose status is `crash` or `timeout`; look at those by hand.

A tunnel that dropped and came back within the client's retries does not fail a run but makes its wall time longer. The server job's log on Insomnia (`split-test/vllm-<job>.out`) prints `tunnel up` with a time whenever it reconnects; compare those times with the attempts' `infer-start.epoch` and `infer-end.epoch` and rerun any run that overlaps one.

## Teardown

Remove the key line from `~/.ssh/authorized_keys` on the VM and delete the key pair on Insomnia. Copy `~/cvc-stage2/runs/stage2` off the VM before deleting it. Delete the VM, its disk and the address `cvc-dev-cpu-2-ip` when Stage 2 is finished; a stopped VM still pays for the disk and the address.
