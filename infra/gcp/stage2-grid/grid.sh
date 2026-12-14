#!/usr/bin/env bash
# One stream of Stage 2 runs on the GCP CPU VM: works through a queue with one solver server, one
# run at a time on that server, and survives the server going away.
#   CVC_ROOT=<checkout> [STREAM=<name>] [SOLVER_PORT=<port>] grid.sh <queue file>
#   queue lines: "<4b|30b> <condition> <instance_id>"
# Several streams, each with its own name, its own server (SOLVER_PORT on the Docker bridge
# address, default 8000) and the same queue, share the work: a run belongs to the stream that
# locks `locks/run.<solver>.<condition>.<instance>` first.
# A run has two halves. one.sh does the timed inference on this stream's server; score.sh does
# the official scoring in the background, so the server starts the next run at once. A run is
# done when one attempt folder has record.jsonl and exit code 0 (score.sh checks the record).
# Before every run this waits until the model answers. A failed attempt counts toward the limit
# of three only if the model was still reachable afterwards; otherwise the attempt folder gets a
# file named `outage` and the run is tried again, at most ten times. Inference may take RUN_LIMIT
# (default 3h) and scoring SCORE_LIMIT (default 2h) before it is stopped as failed. An attempt
# whose scorer died (the VM stopped) is scored again, not run again.
# The queue is read again until a full pass finds every run settled. Safe to start again at any
# time. Exit code: 0 all runs done, 3 some run is not done, 4 disk nearly full, 5 inputs missing.
set -u -o pipefail
root=${CVC_ROOT:?set to the project checkout on the VM}
queue=$(readlink -f "${1:?queue file}")
here=$(dirname "$(readlink -f "$0")")
stream=${STREAM:-main}
port=${SOLVER_PORT:-8000}
poll=${POLL_S:-30}
cd "$root"
mkdir -p locks
exec 9> "locks/stream.$stream"
flock -n 9 || { echo "another grid.sh runs stream $stream"; exit 1; }
exec 5> "locks/port.$port"
flock -n 5 || { echo "another stream uses solver port $port"; exit 1; }
base=http://${SOLVER_HOST:-172.17.0.1}:$port
export STREAM="$stream" SOLVER_PORT="$port"

served() {   # true when the model for this solver is the one being served
    local name
    case "$1" in 4b) name=Qwen/Qwen3-4B-Instruct-2507 ;; 30b) name=Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8 ;; *) return 2 ;; esac
    curl -fsS --max-time 10 "$base/v1/models" 2>/dev/null | grep -Fq "\"$name\""
}

score() {    # start the scorer for an attempt; it must not inherit this stream's locks
    CVC_ROOT="$root" setsid nohup timeout --kill-after=60 "${SCORE_LIMIT:-2h}" \
        bash "$here/score.sh" "$1" "$2" "$3" > /dev/null 2>&1 < /dev/null 4>&- 5>&- 9>&- &
}

look() {     # what the attempt folders of $solver $condition $inst say
    accepted=false
    pending=false
    failed=0
    outages=0
    local a
    for a in "$d/$inst.$solver".*; do
        [ -d "$a" ] || continue
        if [[ -s "$a/record.jsonl" ]] && grep -qx 0 "$a/exit-code" 2>/dev/null; then
            accepted=true
        elif [[ -e "$a/outage" ]]; then
            outages=$((outages + 1))
        elif [[ -e "$a/exit-code" || ! -e "$a/scoring" ]]; then
            failed=$((failed + 1))
        else
            pending=true
            # No scorer holds the attempt's lock: it died before it finished. Start it again.
            if flock -n "$a/score.lock" true 4>&- 5>&- 9>&-; then
                echo "$(date -u +%FT%TZ) [$stream] scoring again: $a"
                score "$solver" "$condition" "$a"
            fi
        fi
    done
}

while :; do
    started=0
    unsettled=0
    while read -r solver condition inst || [ -n "${solver:-}" ]; do
        [ -n "${inst:-}" ] || continue
        d="runs/stage2/$condition"
        told=false
        while :; do
            exec 4> "locks/run.$solver.$condition.$inst"
            if ! flock -n 4; then       # another stream is on this run
                unsettled=$((unsettled + 1))
                break
            fi
            look
            if "$pending"; then
                unsettled=$((unsettled + 1))
                break
            fi
            if "$accepted" || (( failed >= 3 || outages >= 10 )); then
                break
            fi
            if ! served "$solver"; then  # let another stream take it while this one has no server
                exec 4>&-
                "$told" || echo "$(date -u +%FT%TZ) [$stream] waiting for the $solver server on port $port"
                told=true
                sleep "$poll"
                continue
            fi
            if (( $(df --output=avail -B1 . | tail -1) < 15000000000 )); then
                echo "$(date -u +%FT%TZ) [$stream] under 15 GB of free disk, stopping"
                exit 4
            fi
            echo "$(date -u +%FT%TZ) [$stream] $solver $condition $inst (failed attempts so far: $failed, outages: $outages)"
            started=$((started + 1))
            attempt=$({ CVC_ROOT="$root" timeout --kill-after=60 "${RUN_LIMIT:-3h}" bash "$here/one.sh" "$solver" "$condition" "$inst" < /dev/null
                        echo $? > "grid.$stream.last-rc"; } | head -1)
            if [[ -z "$attempt" || ! -d "$attempt" ]]; then
                echo "$(date -u +%FT%TZ) [$stream] one.sh stopped before it made an attempt folder (inputs missing?), stopping"
                exit 5
            fi
            rc=$(cat "grid.$stream.last-rc")
            # A run stopped at the time limit can leave no exit code; what the wrapper saw is what counts.
            [[ "$rc" == 0 ]] || echo "$rc" > "$attempt/exit-code"
            if [[ -e "$attempt/exit-code" ]]; then
                rc=$(cat "$attempt/exit-code")
                if served "$solver"; then
                    echo "$(date -u +%FT%TZ) [$stream] FAILED rc=$rc $attempt"
                else
                    : > "$attempt/outage"
                    echo "$(date -u +%FT%TZ) [$stream] OUTAGE rc=$rc $attempt (server gone, not counted)"
                fi
            else
                score "$solver" "$condition" "$attempt"
            fi
            break
        done
        exec 4>&-
    done < "$queue"
    if (( started == 0 )); then
        (( unsettled == 0 )) && break
        sleep "$poll"
    fi
done
echo "$(date -u +%FT%TZ) [$stream] queue finished"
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
