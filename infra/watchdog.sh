#!/usr/bin/env bash
# Stop a long agent run and power off the VM so a hang cannot burn credit.
# usage (in tmux on the VM): bash watchdog.sh <run_log> <out_dir>
# Triggers: RUN_DONE in <run_log>; no new output.jsonl line for STALL_S; total time over LIMIT_S.
# Then kills run_infer and schedules shutdown in 30 min (cancel with: sudo shutdown -c).
# DRY_RUN=1 prints instead of killing/shutting down (used by the self-test below).
log=$1; out=$2
interval=${INTERVAL_S:-60}; stall=${STALL_S:-1200}; limit=${LIMIT_S:-14400}
start=$(date +%s); last=-1; since=$start
while true; do
  sleep "$interval"
  f=$(find "$out" -name output.jsonl 2>/dev/null | head -1)
  n=0; [ -n "$f" ] && n=$(wc -l < "$f")   # never `cat $(find ...)`: an empty list makes cat wait on stdin forever
  now=$(date +%s)
  if [ "$n" != "$last" ]; then last=$n; since=$now; fi
  reason=""
  grep -q RUN_DONE "$log" 2>/dev/null && reason="done"
  [ $((now - since)) -gt "$stall" ] && reason="no progress for ${stall}s at $n"
  [ $((now - start)) -gt "$limit" ] && reason="time limit at $n"
  echo "$(date -u +%T) lines=$n ${reason}"
  if [ -n "$reason" ]; then
    echo "WATCHDOG_STOP: $reason"
    if [ "${DRY_RUN:-0}" = 1 ]; then exit 0; fi
    pkill -f agentic_code_search.run_infer
    sudo -n shutdown -h +30 "cvc watchdog: $reason"
    exit 0
  fi
done
