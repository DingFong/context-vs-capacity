# Stage 2 runs without anyone at the keyboard

These files run a list of Stage 2 runs (one task, one condition, one solver each) on a GCP CPU VM while the solver is served from an Insomnia L40S. They follow `infra/STAGE2_RUNBOOK.md` sections 1 and 3; what they add is that nothing has to be typed when the GPU allocation starts, and that a preempted allocation is picked up again.

| File | Runs on | What it does |
|---|---|---|
| `one.sh` | VM | One run: the runbook's section 3 as a script (the December 8 pilot's script plus a solver argument). Every attempt gets its own folder `runs/stage2/<condition>/<instance>.<solver>.XXXXXX/` with `run.log`, `exit-code`, what the server reported it was serving (`served-models.json`, `served-version.json`) and, when it worked, `record.jsonl`. The scorer's run ID is `stage2-XXXXXX`, different for every attempt, because the scorer's container name contains it and a container left by an interrupted run would otherwise block the retry. |
| `grid.sh` | VM | Works through a queue file (`<4b\|30b> <condition> <instance_id>` per line). Waits while the solver is not reachable. A run is done when one attempt has `record.jsonl` and exit code 0. A failed run is tried at most three times; attempts that failed because the solver went away are marked with a file `outage`, do not count toward the three and are limited to ten. A run that takes longer than `RUN_LIMIT` (default 3 hours) is stopped and counts as failed. Can be started again at any time. Exit code 3 means some run is not done. |
| `make_queue.py` | where the inputs are | Writes the queue. All conditions of a task run back to back, and the order within a task rotates so that each condition is first, second, third and last equally often and follows every other condition equally often. Whatever a task's first run pays (a cold image or disk cache) is then spread evenly over the conditions. |
| `../../insomnia/split-test/serve_l40s_tunnel.sbatch` | Insomnia | Starts `serve_l40s.sbatch` unchanged, opens the reverse tunnel to the VM and reopens it when it drops. Ends by itself after 45 minutes without a request. |

## Set-up used on 2026-12-14 (decisions 0023 and 0024)

Who runs what is in [decision 0024](../../../docs/decisions/0024-stage2-split-no-duplicate-conditions.md): this VM runs the 4B with `codescout`, `semantic` and `oracle`, then the 30B FP8 with `tool`; Victor runs the 4B with `tool` and `oracle-loc` on `cvc-dev-cpu`. One run at a time on each VM.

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
  The 30B job is the same command with `SOLVER=30b` added. It was submitted while the 4B queue was still running, with `--begin=22:30` and `IDLE_MIN=300` (the idle clock starts when the server is ready, and the 30B waits for the 4B runs to finish). Both jobs use the VM's port 8001, so the 30B tunnel opens only when the 4B job has ended: cancel the 4B job when `grid.log` shows the first `30b` line, or wait the 45 idle minutes.
- Tunnel key: made on Insomnia, authorized in the VM account's `~/.ssh/authorized_keys` with `restrict,port-forwarding,permitopen="127.0.0.1:1",permitlisten="127.0.0.1:8001",command="/bin/false",expiry-time="20261221000000Z"`. Checked on 2026-12-14: the tunnel opens; a shell and a listener on another port are refused.

## Inputs built on 2026-12-14

All prompt sets come from `scripts/run_stage2.py prepare` on `data/subset50.jsonl` (runbook section 2).

| Condition | Tasks | Built from | First 12 characters of the SHA-256 of `<condition>.prompts.jsonl` |
|---|---|---|---|
| `tool` | 50 | the issue text only | `1510f7f93a90` |
| `oracle-loc` | 49 | `runs/stage1/gt_locations.jsonl`; `astropy__astropy-13398` has no gold locations and is left out until the team decides | `facfda62` (first 8) |
| `codescout` | 50 | bundles packed by `scripts/pack_and_score.py --write-bundles` from the 50 rows of `reports/stage1/codescout.ranked.jsonl`; 6 bundles are empty, so those prompts equal `tool` | `232cb658` (first 8) |
| `semantic` | 50 | Chun-Yi Tsai's bundle file of 2026-12-08 (`/insomnia001/depts/edu/users/ct3316/cvc-h7/runs/stage2/bundles/`); its per-task scores equal the Stage 1 score file in PR #43 on all 50 tasks | `a61eb5adbeef` |
| `bm25` | 50 | his bundle file from the same folder; its per-task scores equal the Stage 1 score file in PR #41 on all 50 tasks | `0563b702156c` |
| `oracle` | 50 | bundles packed the same way from a ranked file that lists each task's gold line ranges in the order `cvc.tasks.load_pool()` gives them; no bundle reaches the 8,192-token budget (largest 5,576). The first five rows reproduce the December 8 pilot file (`38b3b820…`) | `2d631dbd4cf8` |

The `gpu_s` inside the `codescout`, `semantic` and `bm25` bundles is the Stage 1 value. The re-timed L40S value (decision 0017) replaces it in the analysis (`scripts/summarize_stage2.py --retrieval-cost`), not in the records.

Queue, in the order the runs were made (times are EST on 2026-12-14):

1. 15:03–15:55: the first 6 runs of `queue-4b-four.txt` (`make_queue.py 4b tool oracle-loc codescout oracle`).
2. 16:05–18:10: `queue-4b-six.txt` (`make_queue.py 4b tool oracle-loc bm25 codescout semantic oracle`), which reached the tenth task. By then `tool`, `oracle-loc` and `bm25` had 9 finished tasks each. One of those `bm25` runs (`sympy__sympy-15875`, 16:00) was made by the set-aside parallel driver before this queue started.
3. From 18:10 (decision 0024): the lines not yet started were replaced by 150 lines for `codescout`, `semantic` and `oracle` on the 50 tasks, in the same task order, the three conditions of a task back to back and their order rotating through all six orders. Runs that were already finished are skipped. The 50 lines of `make_queue.py 30b tool` follow. The file before the change is kept on the VM as `queue-4b-six.txt.before-20261214T230957Z`.

One finished run is repeated: the scoring phase of `codescout` on `scikit-learn__scikit-learn-26323` (inference 15:34:53–15:36:03, scoring until 15:43:48) ran while other programs were being started on the VM (a test of the set-aside parallel set-up at about 15:38), so its folder was moved to `runs/stage2/_set-aside/codescout/` and the run is made again. Its inference was over before that activity and its scoring took 465 s against 471 s for the run before it, so no effect is visible; the repeat removes the question. `tool` on the same task (`…26323.4b.qrsFFf`, inference 15:43:48–15:52:05) overlapped uploads and a 3 GB image download during inference and scoring. It is not in the main table (decision 0024) and was left as it is; leave it out of the cross-check between the VMs.

Six of the 50 task images were not on the VM. They were downloaded before the first run (`~/cvc-stage2/pull.log`), so that no timed run includes a download.

## Runs added by decision 0026 (Chun-Yi, `cvc-dev-cpu`)

Written on 2026-12-14 at about 21:40 EST from the scripts in this repository. How Chun-Yi drives runs and opens the tunnel on `cvc-dev-cpu` was not looked at; where this section says "as for your `tool` run", his own set-up decides.

**4B `bm25`, on the running 4B server job, after `oracle-loc`**

```bash
uv run python scripts/run_stage2.py prepare --condition bm25 --bundles <your BM25 bundle file of 2026-12-08> \
    --base-url <the base_url in your tool/llm_4b_l40s.json> --out-dir runs/stage2/bm25
shasum -a 256 runs/stage2/bm25/bm25.prompts.jsonl <your BM25 bundle file>   # must begin 0563b702156c and 235562758488
{ sed -n '10,50p' runs/stage2/bm25/instances.txt; sed -n '1,9p' runs/stage2/bm25/instances.txt; }   # the order of the runs
```

- `--base-url` defaults to `http://172.17.0.1:8000/v1`. Decision 0024 recorded that the relay port on `cvc-dev-cpu` is a different one, so pass the value of the `tool` run.
- `instances.txt` is in the order of `data/subset50.jsonl`. The `record` step gets the same bundle file with `--bundles`.

**30B server job**

```bash
sbatch --time=12:00:00 --output=$HOME/vllm-%j.out --export=ALL,SOLVER=30b,PORT=8019 \
    infra/insomnia/split-test/serve_l40s.sbatch
```

- `--time`: the script's own limit is 3 hours. The time counts from the moment the job gets a card, which can be hours before the 4B runs are over. A job that starts at 23:19 with an 8-hour limit ends at 07:19; 50 30B tasks from 03:20 on take until about 08:20 (5 hours, estimated from one task; range 4 to 7).
- `PORT`: the script's default is 8000. A node has two cards, so the new job can land next to a server that already listens on 8000, and then it does not start. 8017 and 8018 are the two server jobs of `cvc-dev-cpu-2`. The tunnel's compute-node side is then `localhost:8019`.
- `--output`: the default log path is on the class storage, which was 100% full at 21:35 EST (27 GB free of 15 TB). The script also writes `node-<job id>.txt` under `/insomnia001/depts/edu/users/$USER/split-test/` and stops if it cannot (`set -e`). Create that file right after `sbatch`, while there is room.
- No earliest start time (`--begin`). The model is read from the `th3192` folder (the script's default; readable by the group).
- With `serve_l40s_tunnel.sbatch` in place of the plain script (tunnel opened and reopened by the job, nobody at the keyboard), add `VM_IP`, `TUNNEL_USER`, `TUNNEL_KEY`, `VM_KNOWN_HOSTS` and `IDLE_MIN=600`. The default of 45 idle minutes, counted from the moment the server is ready, ends the job before the 4B runs are over.

**Changing from the 4B to the 30B on the VM**

- The 4B tunnel and the 30B tunnel use the same port on the VM, so that `base_url` stays the same. The 30B tunnel can open only when the 4B one is closed. Close the 4B tunnel after the last `bm25` run, not before.
- Before the first 30B run: `curl -s <base_url>/models` must name `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8`. A run sent to the wrong model fails. `grid.sh` in this folder waits for the right name by itself.
- A manual tunnel (runbook section 1) needs a person at this point. The 30B run then starts when someone is at the keyboard.

**30B `codescout`**

```bash
uv run python scripts/run_stage2.py prepare --condition codescout --bundles runs/stage1/codescout.bundles.jsonl \
    --base-url <as above> --out-dir runs/stage2/codescout
shasum -a 256 runs/stage2/codescout/codescout.prompts.jsonl runs/stage1/codescout.bundles.jsonl   # 232cb6581784 and 78ad9ca8d4ae
```

- The bundle file is the one Ting-Feng sends (50 rows, 117 KB), not a CodeScout bundle file of 2026-12-08.
- The run uses `runs/stage2/codescout/llm_30b_fp8_l40s.json`, which `prepare` writes. All 50 tasks in the order of `instances.txt`, one at a time, the same `swebench-infer` options as the 4B runs.
- If only this 30B server has a card on the morning of 12/15, the run is `tool` (the `llm_30b_fp8_l40s.json` in the `tool` folder, prompt set `1510f7f93a90`) and `codescout` follows if time is left.

## Looking at progress

`tail ~/cvc-stage2/grid.log` on the VM shows one line per started run and a line for every failure. A failed attempt can also contain a `record.jsonl`, so count finished runs by exit code:

```bash
cd ~/cvc-stage2 && grep -lx 0 runs/stage2/*/*.4b.*/exit-code | wc -l
```

When the queue ends, `grid.log` lists every run that is not done, and every scored run whose status is `crash` or `timeout`; look at those by hand.

A tunnel that dropped and came back within the client's retries does not fail a run but makes its wall time longer. The server job's log on Insomnia (`split-test/vllm-<job>.out`) prints `tunnel up` with a time whenever it reconnects; compare those times with the attempts' `infer-start.epoch` and `infer-end.epoch` and rerun any run that overlaps one.

## After a fix to the record step

Each `record.jsonl` was written on the VM by `scripts/run_stage2.py record` as that script was when the run finished. After a fix to that step, rebuild the records on a copy of the run tree that still has each attempt's raw files (`output.jsonl`, `before.prom`, `after.prom`, the scorer's `<solver>.stage2-<suffix>.json`), on a machine that is not running a timed job:

```bash
PYTHONPATH=src .venv/bin/python infra/gcp/stage2-grid/rerecord.py <copy of runs/stage2> --solver 4b --stage1 runs/stage1
```

It prints every field that changes, one line per field (`tool/django__django-15930.4b.<suffix>: status 'crash' -> 'max_steps'`), and writes nothing. Add `--write` to replace the records; each old file stays next to the new one as `record.jsonl.before-rerecord`. Only accepted attempts (exit code 0) are rebuilt, and a record step that fails stops the script with the attempt's name.

## Teardown

Remove the key line from `~/.ssh/authorized_keys` on the VM and delete the key pair on Insomnia. Copy `~/cvc-stage2/runs/stage2` off the VM before deleting it. Delete the VM, its disk and the address `cvc-dev-cpu-2-ip` when Stage 2 is finished; a stopped VM still pays for the disk and the address.
