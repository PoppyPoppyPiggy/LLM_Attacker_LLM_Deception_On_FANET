#!/usr/bin/env bash
# mission_pilot.sh — trace-driven mission-coordination pilot (Stage 1 + metrics).
# For each network profile x seed: run the pure-OMNeT AODV FANET with the SAME mission
# message schedule (drone<->drone, 5 nodes), extract the delivery trace, compute metrics.
# The Docker adapter (Stage 2, real replay) is exercised separately (smoke + optional).
#
# Profiles are mobility-induced (ini-only, no runtime radio mutation):
#   N0 nominal(static)  N1 path-instability(MD3 slow)  N2 transient-loss(MD3+MD4 fast)
#   N3 sustained-partial-partition(HD1 drifts out of range)
#
# Usage: scripts/mission_pilot.sh "N0 N1 N2 N3" "7 11 23"   [start_s stop_s]
set -u
PROFILES="${1:-N0 N1 N2 N3}"; SEEDS="${2:-7 11 23}"
START="${3:-5}"; STOP="${4:-20}"; SIM=$((STOP+2))
REPO=/home/user/honeydrone; FANET="$REPO/simulators/omnetpp/fanet"
MP="$REPO/src/fanet_honeydrone/mission_plane.py"
OUT="$REPO/results"; TRC="$OUT/traces"; mkdir -p "$TRC"
W=/tmp/mission; mkdir -p "$W/results"
set +u; source /home/user/omnetpp-6.0.3/setenv >/dev/null 2>&1; source /home/user/inet4.5/setenv >/dev/null 2>&1; set -u
cd "$FANET"

# one shared schedule (same nodes/payload/timing across all profiles+seeds)
python3 "$MP" gen-apps "$W/apps.txt" "$START" "$STOP" "$W/appmap.json"

profile_net() {   # emit profile-specific mobility ini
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
  { echo "[Config MISSION-$P]"; echo "sim-time-limit = ${SIM}s";
    echo '*.scenarioManager.script = xml("<scenario/>")';
    profile_net "$P"; cat "$W/apps.txt"; } > "$W/run.ini"
  rm -f "$W/results/MISSION-$P-"*
  timeout 300 opp_run -l /home/user/inet4.5/src/libINET.so -n ned:/home/user/inet4.5/src \
    -u Cmdenv -c "MISSION-$P" -r 0 --seed-set="$S" --result-dir="$W/results" \
    omnetpp.ini "$W/run.ini" > "$W/run_${RUN}.log" 2>&1
  rc=$?
  VEC=$(ls -t "$W/results/MISSION-$P-"*.vec 2>/dev/null | head -1)
  RT=$(ls -t "$W/results/MISSION-$P-"*.rt 2>/dev/null | head -1)
  ROUTE_CHG=$( [ -n "$RT" ] && grep -c '^' "$RT" || echo 0 )
  opp_scavetool export -T v -f 'name=~"endToEndDelay:vector"' -F CSV-R -o "$W/vec.csv" "$VEC" 2>/dev/null
  python3 "$MP" extract "$W/vec.csv" "$W/appmap.json" "$RUN" "$P" "$S" "$TRC/mission_trace_${RUN}.csv" "$ROUTE_CHG"
  python3 "$REPO/scripts/mission_metrics.py" "$TRC/mission_trace_${RUN}.csv"
 done
done
echo "── pilot done. traces: $TRC/  metrics: $OUT/mission_metrics_summary.csv ──"
