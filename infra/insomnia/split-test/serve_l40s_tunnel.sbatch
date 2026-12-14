#!/bin/bash
#SBATCH --job-name=cvc-stage2-l40s
#SBATCH --account=edu
#SBATCH --partition=burst
#SBATCH --gres=gpu:l40s:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --time=12:00:00
#SBATCH --output=/insomnia001/depts/edu/users/%u/split-test/vllm-%j.out
# Stage 2 solver server plus its reverse tunnel in one job, so that a run needs nobody at the
# keyboard when the allocation starts and comes back by itself after a preemption (the `burst`
# partition requeues). The server is serve_l40s.sbatch, unchanged, so the serving settings stay
# those of decision 0016. Same resources as that script.
#   sbatch --export=ALL,VM_IP=<address>,TUNNEL_USER=<account>,TUNNEL_KEY=<private key>,VM_KNOWN_HOSTS=<file> \
#       infra/insomnia/split-test/serve_l40s_tunnel.sbatch            # add SOLVER=30b for the 30B
# PORT is the server's port on the compute node; VM_PORT is the loopback port on the VM that the
# tunnel listens on (default 8001). A VM does one timed run at a time (decision 0024), so a second
# job for the same VM uses the same VM_PORT and its tunnel opens when the first job has ended.
# The job ends by itself when the server has had no request for IDLE_MIN minutes (default 45),
# counted from the moment the server is ready and again after every request. A VM that is off
# or a finished queue therefore frees the GPU within that time.
set -uo pipefail
: "${VM_IP:?}" "${TUNNEL_USER:?}" "${TUNNEL_KEY:?}" "${VM_KNOWN_HOSTS:?}"
HERE="${SLURM_SUBMIT_DIR:?}/infra/insomnia/split-test"
PORT="${PORT:-8000}"
VM_PORT="${VM_PORT:-8001}"
IDLE_MIN="${IDLE_MIN:-45}"
test -s "$HERE/serve_l40s.sbatch" && test -s "$TUNNEL_KEY" && test -s "$VM_KNOWN_HOSTS" || { echo "missing server script, key or known-hosts file"; exit 2; }

# serve_l40s.sbatch reads these from the environment; anything set here changes what is served.
echo "overrides from the environment: MODEL_PATH=${MODEL_PATH:-} HOST=${HOST:-} EXTRA_ARGS=${EXTRA_ARGS:-} VLLM_ENV=${VLLM_ENV:-}"
bash "$HERE/serve_l40s.sbatch" &
SERVER=$!
TUNNEL=""
trap 'kill $SERVER $TUNNEL 2>/dev/null' EXIT

started=$(date +%s)
until curl -fsS --max-time 5 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; do
    kill -0 "$SERVER" 2>/dev/null || { echo "server exited before it was ready"; exit 1; }
    (( $(date +%s) - started < 2400 )) || { echo "server not ready after 40 minutes, giving the GPU back"; exit 1; }
    sleep 10
done
echo "server ready $(date '+%F %T')"

requests() {   # total requests the server has finished, from its /metrics page (name as in vLLM 0.10.2)
    curl -fsS --max-time 5 "http://127.0.0.1:$PORT/metrics" 2>/dev/null |
        awk '/^vllm:request_success_total/ {s += $NF} END {printf "%d\n", s}'
}

open_tunnel() {
    ssh -i "$TUNNEL_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes \
        -o UserKnownHostsFile="$VM_KNOWN_HOSTS" -o ExitOnForwardFailure=yes \
        -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ConnectTimeout=20 \
        -N -R "127.0.0.1:$VM_PORT:127.0.0.1:$PORT" "$TUNNEL_USER@$VM_IP" &
    TUNNEL=$!
}

last=$(requests)
idle_since=$(date +%s)
while kill -0 "$SERVER" 2>/dev/null; do
    if [ -z "$TUNNEL" ] || ! kill -0 "$TUNNEL" 2>/dev/null; then
        open_tunnel
        sleep 25    # longer than ConnectTimeout, so a failed connection has exited by now
        if kill -0 "$TUNNEL" 2>/dev/null; then
            echo "tunnel up $(date '+%F %T') (VM port $VM_PORT)"
        else
            echo "tunnel failed $(date '+%F %T'), trying again in a minute"
        fi
    fi
    sleep 60
    now=$(requests)
    if [ "$now" != "$last" ]; then
        last=$now
        idle_since=$(date +%s)
    elif (( $(date +%s) - idle_since > IDLE_MIN * 60 )); then
        echo "no request for $IDLE_MIN minutes ($last finished in total), ending the job $(date '+%F %T')"
        exit 0
    fi
done
echo "server exited $(date '+%F %T')"
exit 1
