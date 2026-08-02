#!/usr/bin/env bash
# fanet_env_capture.sh — ONE DVD mission run that produces BOTH inputs the FANET environment
# needs, on one time base:
#
#   * five UAV GPS traces, recorded from the flight controllers' own MAVLink
#     GLOBAL_POSITION_INT at the shared receiver
#   * the mission-agent coordination traffic, with its ready barrier
#
# They MUST come from the same run: results/fanet_environment/ is refused otherwise
# (FANET minimum environment, section 11).
#
# Sequence:
#   1. enable the shared-receiver endpoint and start the GPS recorder
#   2. fly all five UAVs (guided: arm -> takeoff -> one reposition -> hold)
#   3. once airborne, run the mission-agent sidecars (barrier + mission window)
#   4. stop the recorder, restore the receiver endpoint to its default (off)
#
# No attack or deception component is started at any point.
#
# Usage: fanet_env_capture.sh [run_id] [mission_window_s]
set -u
RUN_ID="${1:-FANET-ENV-$(date +%Y%m%d-%H%M%S)}"
WINDOW="${2:-20}"
REPO=/home/user/honeydrone
RUNDIR="$REPO/results/runs/$RUN_ID"
ENVOUT="$REPO/results/fanet_environment"
mkdir -p "$ENVOUT"
# mission_agents_run.sh OWNS the run directory and enforces immutability; this script must
# not pre-create it, or that guard fires on our own capture.
if [ -e "$RUNDIR" ] && [ "${MISSION_OVERWRITE:-0}" != "1" ]; then
  echo "RUN_DIRECTORY_EXISTS: $RUNDIR — choose a new run_id" >&2; exit 2
fi
GPSTMP=$(mktemp -d)

case "$RUN_ID" in
  *N0*|*N1*|*N2*|*N3*) echo "RETIRED_PROFILE_LABEL_IN_RUN_ID: '$RUN_ID'" >&2; exit 2 ;;
esac

# per-UAV reposition targets (metres from that UAV's own home). Distinct directions so the
# five traces stay separable; magnitudes are a plain spread, not tuned for connectivity.
declare -A EAST=( [md1]=70  [md2]=-50 [md3]=60  [md4]=-60 [hd1]=-80 )
declare -A NORTH=( [md1]=55  [md2]=-65 [md3]=-55 [md4]=50  [hd1]=45  )

echo "=== FANET environment capture: run_id=$RUN_ID ==="
echo "[1/5] enabling the shared-receiver endpoint (opt-in) ..."
MAVLINK_RECEIVER=1 bash "$REPO/scripts/dvd_swarm_boot.sh" md1 md2 md3 md4 hd1 >/dev/null 2>&1
docker exec swarm-gcs pkill -f "udpin:0.0.0.0:14560" 2>/dev/null || true

echo "[2/5] starting the GPS recorder ..."
docker cp "$REPO/scripts/gps_recorder.py" swarm-gcs:/tmp/gps_recorder.py
docker exec -d swarm-gcs sh -c "python3 /tmp/gps_recorder.py /tmp/gps_trace.jsonl 400 > /tmp/gps_rec.log 2>&1"
sleep 3

echo "[3/5] flying five UAVs (guided arm/takeoff/reposition) ..."
docker cp "$REPO/scripts/dvd_mission_flight.py" md1-companion:/tmp/f.py >/dev/null
for p in md1 md2 md3 md4 hd1; do
  docker cp "$REPO/scripts/dvd_mission_flight.py" "$p-companion:/tmp/f.py" >/dev/null
  # remove the previous run's log first: the airborne poll below greps it, and a stale file
  # from an earlier capture would satisfy the poll immediately.
  docker exec "$p-companion" rm -f /tmp/flight.log 2>/dev/null || true
  docker exec -d "$p-companion" sh -c \
    "python3 /tmp/f.py --alt 30 --east ${EAST[$p]} --north ${NORTH[$p]} --hold 150 > /tmp/flight.log 2>&1"
done
echo "  waiting for all five to be airborne ..."
for i in $(seq 1 60); do
  up=0
  for p in md1 md2 md3 md4 hd1; do
    docker exec "$p-companion" grep -q '^airborne' /tmp/flight.log 2>/dev/null && up=$((up+1))
  done
  echo "    attempt $i: $up/5 airborne"
  [ "$up" = 5 ] && break
  sleep 5
done

echo "[4/5] mission-agent run (barrier + ${WINDOW}s window) ..."
bash "$REPO/scripts/mission_agents_run.sh" "$RUN_ID" "$WINDOW" "$RUNDIR/agent_logs" 1 2>&1 | tail -8

echo "[5/5] stopping the GPS recorder and restoring the default (receiver off) ..."
docker exec swarm-gcs pkill -f gps_recorder.py 2>/dev/null || true
sleep 1
docker cp swarm-gcs:/tmp/gps_trace.jsonl "$GPSTMP/gps_trace.jsonl"
mkdir -p "$RUNDIR"
cp "$GPSTMP/gps_trace.jsonl" "$RUNDIR/gps_trace.jsonl"
for p in md1 md2 md3 md4 hd1; do
  docker exec "$p-companion" sh -c 'cat /tmp/flight.log' > "$RUNDIR/flight_$p.log" 2>/dev/null || true
  docker exec -d "$p-companion" pkill -f dvd_mission_flight 2>/dev/null || true
  docker exec -d "$p-companion" pkill -f '/tmp/f.py' 2>/dev/null || true
done
bash "$REPO/scripts/dvd_swarm_boot.sh" md1 md2 md3 md4 hd1 >/dev/null 2>&1

echo "=== capture done: $RUNDIR ==="
wc -l "$RUNDIR/gps_trace.jsonl" 2>/dev/null
ls "$RUNDIR/agent_logs" 2>/dev/null | tr '\n' ' '; echo
