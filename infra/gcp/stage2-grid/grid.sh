#!/usr/bin/env bash
# Run a queue of Stage 2 runs on the GCP CPU VM, one at a time, and survive the solver going away.
#   CVC_ROOT=<checkout> grid.sh <queue file>        queue lines: "<4b|30b> <condition> <instance_id>"
# A run is done when one attempt folder has record.jsonl and exit code 0 (one.sh checks the record).
# The solver server on Insomnia can be preempted, so before every run this waits until the model
# answers. A failed attempt counts toward the limit of three only if the model was still reachable
# afterwards; otherwise the attempt folder gets a file named `outage` and the run is tried again,
# at most ten times. One run may take RUN_LIMIT (default 3h) before it is stopped as failed.
# The queue is read again until a full pass starts nothing. Safe to start again at any time.
# Exit code: 0 all runs done, 3 some run is not done, 4 disk nearly full, 5 inputs missing.
set -u -o pipefail
root=${CVC_ROOT:?set to the project checkout on the VM}
queue=$(readlink -f "${1:?queue file}")
here=$(dirname "$(readlink -f "$0")")
cd "$root"
exec 9> grid.lock
flock -n 9 || { echo "another grid.sh holds grid.lock"; exit 1; }
base=http://172.17.0.1:8000

served() {   # true when the model for this solver is the one being served
    local name
    case "$1" in 4b) name=Qwen/Qwen3-4B-Instruct-2507 ;; 30b) name=Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8 ;; *) return 2 ;; esac
    curl -fsS --max-time 10 "$base/v1/models" 2>/dev/null | grep -Fq "\"$name\""
}

while :; do
    started=0
    while read -r solver condition inst || [ -n "${solver:-}" ]; do
        [ -n "${inst:-}" ] || continue
        d="runs/stage2/$condition"
        accepted=false
        failed=0
        outages=0
        for a in "$d/$inst.$solver".*; do
            [ -d "$a" ] || continue
            if [[ -s "$a/record.jsonl" ]] && grep -qx 0 "$a/exit-code" 2>/dev/null; then
                accepted=true
            elif [[ -e "$a/outage" ]]; then
                outages=$((outages + 1))
            else
                failed=$((failed + 1))
            fi
        done
        "$accepted" && continue
        if (( failed >= 3 || outages >= 10 )); then
            continue
        fi
        if (( $(df --output=avail -B1 . | tail -1) < 15000000000 )); then
            echo "$(date -u +%FT%TZ) under 15 GB of free disk, stopping"
            exit 4
        fi
        waited=false
        until served "$solver"; do
            "$waited" || echo "$(date -u +%FT%TZ) waiting for the $solver server"
            waited=true
            sleep 30
        done
        echo "$(date -u +%FT%TZ) $solver $condition $inst (failed attempts so far: $failed, outages: $outages)"
        started=$((started + 1))
        attempt=$({ CVC_ROOT="$root" timeout --kill-after=60 "${RUN_LIMIT:-3h}" bash "$here/one.sh" "$solver" "$condition" "$inst" < /dev/null
                    echo $? > grid.last-rc; } | head -1)
        if [[ -z "$attempt" || ! -d "$attempt" ]]; then
            echo "$(date -u +%FT%TZ) one.sh stopped before it made an attempt folder (inputs missing?), stopping"
            exit 5
        fi
        rc=$(cat grid.last-rc)
        # A run stopped at the time limit can leave 0 behind; what the wrapper saw is what counts.
        [[ "$rc" == 0 ]] || echo "$rc" > "$attempt/exit-code"
        rc=$(cat "$attempt/exit-code" 2>/dev/null || echo missing)
        if [[ "$rc" != 0 ]]; then
            if served "$solver"; then
                echo "$(date -u +%FT%TZ) FAILED rc=$rc $attempt"
            else
                : > "$attempt/outage"
                echo "$(date -u +%FT%TZ) OUTAGE rc=$rc $attempt (server gone, not counted)"
            fi
        fi
    done < "$queue"
    (( started == 0 )) && break
done
echo "$(date -u +%FT%TZ) queue finished"
left=0
while read -r solver condition inst || [ -n "${solver:-}" ]; do
    [ -n "${inst:-}" ] || continue
    ok=""
    for a in "runs/stage2/$condition/$inst.$solver".*; do
        [[ -s "$a/record.jsonl" ]] && grep -qx 0 "$a/exit-code" 2>/dev/null && ok=$a
    done
    if [[ -z "$ok" ]]; then
        left=$((left + 1))
        echo "NOT DONE (three failed attempts or ten outages): $solver $condition $inst"
    elif grep -Eq '"status": *"(crash|timeout)"' "$ok/record.jsonl"; then
        echo "LOOK AT (scored, but the agent crashed or timed out): $ok"
    fi
done < "$queue"
(( left == 0 )) || exit 3
