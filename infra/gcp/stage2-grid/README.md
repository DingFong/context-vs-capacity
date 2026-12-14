# Stage 2 runs without anyone at the keyboard

These files run a list of Stage 2 runs (one task, one condition, one solver each) on a GCP CPU VM while the solver is served from an Insomnia L40S. They follow `infra/STAGE2_RUNBOOK.md` sections 1 and 3; what they add is that nothing has to be typed when the GPU allocation starts, and that a preempted allocation is picked up again.

| File | Runs on | What it does |
|---|---|---|
| `one.sh` | VM | One run: the runbook's section 3 as a script (the December 8 pilot's script plus a solver argument). Every attempt gets its own folder `runs/stage2/<condition>/<instance>.<solver>.XXXXXX/` with `run.log`, `exit-code` and, when it worked, `record.jsonl`. |
| `grid.sh` | VM | Works through a queue file (`<4b\|30b> <condition> <instance_id>` per line). Waits while the solver is not reachable. A run is done when one attempt has `record.jsonl` and exit code 0. A failed run is tried at most three times; attempts that failed because the solver went away are marked with a file `outage` and do not count. Can be started again at any time. |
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

## Looking at progress

`tail ~/cvc-stage2/grid.log` on the VM shows one line per started run and a line for every failure. Count finished runs with `find ~/cvc-stage2/runs/stage2 -name record.jsonl | wc -l`.

## Teardown

Remove the key line from `~/.ssh/authorized_keys` on the VM and delete the key pair on Insomnia. Copy `~/cvc-stage2/runs/stage2` off the VM before deleting it. Delete the VM, its disk and the address `cvc-dev-cpu-2-ip` when Stage 2 is finished; a stopped VM still pays for the disk and the address.
