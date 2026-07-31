#!/usr/bin/env bash
# mission_agents_run.sh — launch 5 mission-agent SIDECARS (one per drone companion netns),
# let them exchange REAL mission JSON for DURATION seconds, then stop. Logs land on the host.
# Companion image / app.py / rtsp.py / mavlink-routerd are NOT touched.
#
# Sidecars are started sequentially, so the agents run a READY BARRIER (bind -> CONTROL/READY
# exchange -> common epoch) before any mission message is sent. READY_BARRIER=0 reproduces the
# old skewed startup for A/B comparison.
#
# Usage: scripts/mission_agents_run.sh <run_id> <duration_s> [log_dir] [ready_barrier 0|1]
set -u
RUN_ID="${1:-R-DEV}"; DUR="${2:-18}"
REPO=/home/user/honeydrone
CFG="$REPO/config/mission_nodes.json"
AGENT="$REPO/src/fanet_honeydrone/mission_agent.py"
LOGDIR="${3:-$REPO/results/agent_logs}"
BARRIER="${4:-1}"
BARRIER_TIMEOUT_S="${BARRIER_TIMEOUT_S:-20}"
IMG=python:3.11-slim
rm -rf "$LOGDIR"; mkdir -p "$LOGDIR"
RUN_START_NS=$(date +%s%N)

# node_id -> companion container (from config, kept in sync)
declare -A COMP=( [MD1]=md1-companion [MD2]=md2-companion [MD3]=md3-companion [MD4]=md4-companion [HD1]=hd1-companion )

echo "[agents] run_id=$RUN_ID dur=${DUR}s start_ns=$RUN_START_NS  launching 5 sidecars..."
for N in MD1 MD2 MD3 MD4 HD1; do
  c="${COMP[$N]}"; sc="${c%-companion}-mission-agent"
  docker rm -f "$sc" >/dev/null 2>&1
  docker run -d --name "$sc" --network "container:$c" \
    -v "$CFG:/config/mission_nodes.json:ro" \
    -v "$AGENT:/agent/mission_agent.py:ro" \
    -v "$LOGDIR:/logs" \
    -e MISSION_NODE_ID="$N" -e RUN_ID="$RUN_ID" -e RUN_START_NS="$RUN_START_NS" \
    -e DURATION_S="$DUR" -e LOG_DIR=/logs -e MISSION_CFG=/config/mission_nodes.json \
    -e READY_BARRIER="$BARRIER" -e BARRIER_TIMEOUT_S="$BARRIER_TIMEOUT_S" \
    "$IMG" python3 /agent/mission_agent.py >/dev/null 2>&1 \
    && echo "  $sc  (netns of $c)" || echo "  $sc FAILED"
done

# barrier (if enabled) consumes wall-clock BEFORE the mission window opens
WAIT=$((DUR+5)); [ "$BARRIER" = "1" ] && WAIT=$((DUR+5+${BARRIER_TIMEOUT_S%.*}))
echo "[agents] ready_barrier=$BARRIER  waiting ${WAIT}s (mission window ${DUR}s)..."; sleep "$WAIT"
echo "[agents] stopping sidecars"
for N in MD1 MD2 MD3 MD4 HD1; do sc="${COMP[$N]%-companion}-mission-agent"; docker rm -f "$sc" >/dev/null 2>&1; done
echo "RUN_START_NS=$RUN_START_NS" > "$LOGDIR/run_meta.txt"
echo "RUN_ID=$RUN_ID" >> "$LOGDIR/run_meta.txt"
echo "READY_BARRIER=$BARRIER" >> "$LOGDIR/run_meta.txt"
echo "DURATION_S=$DUR" >> "$LOGDIR/run_meta.txt"
grep -h barrier_ok "$LOGDIR"/barrier_*.json 2>/dev/null | head -0
for f in "$LOGDIR"/barrier_*.json; do [ -e "$f" ] && python3 -c "
import json,sys; d=json.load(open('$f'))
print('  barrier', d['node'], 'ok=%s'%d['barrier_ok'], 'peers=%d/5'%len(d['peer_ready_ns']), 'epoch=%d'%d['mission_epoch_ns'])"; done
echo "[agents] logs -> $LOGDIR/  (send_*.jsonl, recv_*.jsonl)"
ls -la "$LOGDIR" | awk '{print $5, $NF}' | grep -E 'send_|recv_' 2>/dev/null
