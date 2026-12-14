#!/usr/bin/env bash
# Checks grid.sh's bookkeeping with stand-ins for one.sh and score.sh and a stand-in server.
# Needs Linux (flock, timeout, setsid) and python3; touches nothing outside a temporary folder.
#   bash infra/gcp/stage2-grid/selftest.sh            # GRID=<other grid.sh> to test another copy
set -u -o pipefail
grid=$(readlink -f "${GRID:-$(dirname "$0")/grid.sh}")
tmp=$(mktemp -d)
pids=()
trap 'kill "${pids[@]}" 2>/dev/null; rm -rf "$tmp"' EXIT
fails=0
check() { if eval "$2"; then echo "ok    $1"; else echo "FAIL  $1   [$2]"; fails=$((fails + 1)); fi; }

mkdir -p "$tmp/www/v1"
echo '{"data": [{"id": "Qwen/Qwen3-4B-Instruct-2507"}]}' > "$tmp/www/v1/models"
for port in 18990 18991; do
    python3 -m http.server "$port" --bind 127.0.0.1 --directory "$tmp/www" > /dev/null 2>&1 &
    pids+=($!)
done
sleep 1

new_root() {    # a fresh work folder with the grid.sh under test and the stand-ins next to it
    root=$(mktemp -d "$tmp/root.XXXX")
    mkdir -p "$root/driver" "$root/runs/stage2"
    cp "$grid" "$root/driver/grid.sh"
    cat > "$root/driver/one.sh" <<'SH'
#!/usr/bin/env bash
d="$CVC_ROOT/runs/stage2/$2"; mkdir -p "$d"
attempt=$(mktemp -d "$d/$3.$1.XXXXXX"); echo "$attempt"
exec > "$attempt/run.log" 2>&1
echo "$3" > "$attempt/id"; echo "${STREAM:-main}" > "$attempt/stream"
sleep 0.3
if [ -e "$CVC_ROOT/fail-infer.$2.$3" ]; then echo 1 > "$attempt/exit-code"; exit 1; fi
: > "$attempt/scoring"
SH
    cat > "$root/driver/score.sh" <<'SH'
#!/usr/bin/env bash
attempt=$3
exec 8> "$attempt/score.lock"; flock -n 8 || exit 0
[ -e "$attempt/exit-code" ] && exit 0
sleep 0.6
if [ -e "$CVC_ROOT/fail-score.$2.$(cat "$attempt/id")" ]; then echo 1 > "$attempt/exit-code"; exit 1; fi
echo '{"status": "ok"}' > "$attempt/record.jsonl"; echo 0 > "$attempt/exit-code"
echo "$attempt" >> "$CVC_ROOT/scored.log"
SH
    : > "$root/queue.txt"
    for task in t1 t2 t3 t4; do for c in tool oracle codescout; do echo "4b $c $task" >> "$root/queue.txt"; done; done
}
streams=()
run() {         # run <stream> <port>: one stream in the background; its exit code lands in rc.<stream>
    ( cd "$root" && CVC_ROOT="$root" STREAM="$1" SOLVER_PORT="$2" SOLVER_HOST=127.0.0.1 POLL_S=1 \
        timeout 120 bash driver/grid.sh queue.txt > "grid.$1.log" 2>&1; echo $? > "rc.$1" ) &
    streams+=($!)
}
finish() {      # wait for the streams started with run (not for the stand-in servers)
    wait "${streams[@]}"
    streams=()
}
attempts() { find "$root/runs/stage2" -mindepth 2 -maxdepth 2 -type d -name "$1" | wc -l; }
accepted() { grep -lx 0 "$root"/runs/stage2/*/*/exit-code 2>/dev/null | wc -l; }

echo "A. two streams share one queue"
new_root; run a 18990; run b 18991; finish
check "both streams end with 0" '[ "$(cat "$root/rc.a")$(cat "$root/rc.b")" = 00 ]'
check "12 runs accepted" '[ "$(accepted)" -eq 12 ]'
check "no run was started twice" '[ "$(attempts "*")" -eq 12 ]'
check "both streams did some of the work" '[ "$(cat "$root"/runs/stage2/*/*/stream | sort -u | wc -l)" -eq 2 ]'

echo "B. inference of one run always fails"
new_root; : > "$root/fail-infer.oracle.t2"; run a 18990; run b 18991; finish
check "three attempts, then given up" '[ "$(attempts "t2.4b.*" | tail -1)" -eq 5 ] && [ "$(find "$root/runs/stage2/oracle" -name "t2.4b.*" | wc -l)" -eq 3 ]'
check "the other 11 are accepted" '[ "$(accepted)" -eq 11 ]'
check "exit code 3 and a NOT DONE line" '[ "$(cat "$root/rc.a")" = 3 ] && grep -q "NOT DONE.*4b oracle t2" "$root/grid.a.log"'

echo "C. scoring of one run always fails"
new_root; : > "$root/fail-score.tool.t3"; run a 18990; finish
check "three attempts, then given up" '[ "$(find "$root/runs/stage2/tool" -name "t3.4b.*" | wc -l)" -eq 3 ]'
check "exit code 3" '[ "$(cat "$root/rc.a")" = 3 ]'

echo "D. an attempt whose scorer died is scored again, not run again"
new_root; mkdir -p "$root/runs/stage2/tool/t1.4b.dead00"; echo t1 > "$root/runs/stage2/tool/t1.4b.dead00/id"
: > "$root/runs/stage2/tool/t1.4b.dead00/scoring"; run a 18990; finish
check "ends with 0, 12 accepted" '[ "$(cat "$root/rc.a")" = 0 ] && [ "$(accepted)" -eq 12 ]'
check "the old attempt is the accepted one" '[ "$(find "$root/runs/stage2/tool" -name "t1.4b.*" | wc -l)" -eq 1 ] && grep -q dead00 "$root/scored.log"'

echo "E. a stream without a server leaves the work to the other and ends when all is done"
new_root; run a 18990; run nosrv 18999; finish
check "both end with 0" '[ "$(cat "$root/rc.a")$(cat "$root/rc.nosrv")" = 00 ]'
check "all 12 by stream a, none twice" '[ "$(attempts "*")" -eq 12 ] && [ "$(cat "$root"/runs/stage2/*/*/stream | sort -u)" = a ]'

echo "F. the same stream name or port cannot run twice"
new_root; run a 18990; sleep 0.5
( cd "$root" && CVC_ROOT="$root" STREAM=a SOLVER_PORT=18991 SOLVER_HOST=127.0.0.1 bash driver/grid.sh queue.txt > dup1.log 2>&1; echo $? > rc.dup1 )
( cd "$root" && CVC_ROOT="$root" STREAM=z SOLVER_PORT=18990 SOLVER_HOST=127.0.0.1 bash driver/grid.sh queue.txt > dup2.log 2>&1; echo $? > rc.dup2 )
finish
check "second copy refused" '[ "$(cat "$root/rc.dup1")$(cat "$root/rc.dup2")" = 11 ]'
check "the first still finished everything" '[ "$(cat "$root/rc.a")" = 0 ] && [ "$(accepted)" -eq 12 ]'

echo "G. starting again after everything is done starts nothing"
before=$(attempts "*"); run a 18990; finish
check "no new attempt" '[ "$(attempts "*")" -eq "$before" ] && [ "$(cat "$root/rc.a")" = 0 ]'

if (( fails )); then echo "$fails check(s) failed"; exit 1; fi
echo "all checks passed"
