#!/usr/bin/env bash
# mission_replay_pilot.sh — Measurement-driven pilot. Replays ONE fixed Docker measurement
# schedule (results/omnet_mission_schedule.csv) across N0..N3 x seeds in the verified OMNeT
# AODV FANET, preserving message_id, then computes mission metrics per run.
# Same measurement log for every network condition (so the network effect is isolated).
#
# Usage: mission_replay_pilot.sh "N0 N1 N2 N3" "7 11 23"
set -u
PROFILES="${1:-N0 N1 N2 N3}"; SEEDS="${2:-7 11 23}"
REPO=/home/user/honeydrone; FANET="$REPO/simulators/omnetpp/fanet"
MP="$REPO/src/fanet_honeydrone/mission_plane.py"
SCHED="$REPO/results/omnet_mission_schedule.csv"
OUT="$REPO/results"; RES="$OUT/mission_results"; mkdir -p "$RES"
METRICS="$OUT/mission_measurement_metrics.csv"; rm -f "$METRICS"
W=/tmp/mrep; mkdir -p "$W/results"
set +u; source /home/user/omnetpp-6.0.3/setenv >/dev/null 2>&1; source /home/user/inet4.5/setenv >/dev/null 2>&1; set -u
cd "$FANET"

python3 "$MP" gen-replay "$SCHED" "$W/apps.txt" "$W/appmap.json"

profile_net() {
  case "$1" in
    N0) : ;;
    N1) echo '*.MD3.mobility.typename = "LinearMobility"'; echo '*.MD3.mobility.speed = 8mps'; echo '*.MD3.mobility.angle = 40deg';;
    N2) echo '*.MD3.mobility.typename = "LinearMobility"'; echo '*.MD3.mobility.speed = 16mps'; echo '*.MD3.mobility.angle = 40deg';
        echo '*.MD4.mobility.typename = "LinearMobility"'; echo '*.MD4.mobility.speed = 14mps'; echo '*.MD4.mobility.angle = 200deg';;
    N3) echo '*.HD1.mobility.typename = "LinearMobility"'; echo '*.HD1.mobility.speed = 22mps'; echo '*.HD1.mobility.angle = 70deg';;
  esac
}

for P in $PROFILES; do
 for S in $SEEDS; do
  RUN="R-${P}-D0-S$(printf %02d "$S")"
  { echo "[Config MISSION-$P]"; echo "sim-time-limit = 12s";
    echo '*.scenarioManager.script = xml("<scenario/>")';
    profile_net "$P"; cat "$W/apps.txt"; } > "$W/run.ini"
  rm -f "$W/results/MISSION-$P-"*
  timeout 400 opp_run -l /home/user/inet4.5/src/libINET.so -n ned:/home/user/inet4.5/src \
    -u Cmdenv -c "MISSION-$P" -r 0 --seed-set="$S" --result-dir="$W/results" \
    omnetpp.ini "$W/run.ini" > "$W/run_${RUN}.log" 2>&1
  VEC=$(ls -t "$W/results/MISSION-$P-"*.vec 2>/dev/null|head -1)
  RT=$(ls -t "$W/results/MISSION-$P-"*.rt 2>/dev/null|head -1)
  RCHG=$( [ -n "$RT" ] && grep -c '^' "$RT" || echo 0 )
  opp_scavetool export -T v -f 'name=~"endToEndDelay:vector"' -F CSV-R -o "$W/vec.csv" "$VEC" 2>/dev/null
  python3 "$MP" extract-results "$W/vec.csv" "$W/appmap.json" "$SCHED" "$RUN" "$P" "$S" \
    "$RES/omnet_mission_results_${RUN}.csv" "$RCHG"
  python3 "$REPO/scripts/mission_metrics.py" "$RES/omnet_mission_results_${RUN}.csv" "$METRICS"
 done
done
echo "── measurement-driven pilot done. results: $RES/  metrics: $METRICS ──"
