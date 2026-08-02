#!/usr/bin/env bash
# mission_pilot.sh — trace-driven mission-coordination pilot (Stage 1 + metrics).
# For each network profile x seed: run the pure-OMNeT AODV FANET with the SAME mission
# message schedule (drone<->drone, 5 nodes), extract the delivery trace, compute metrics.
# The Docker adapter (Stage 2, real replay) is exercised separately (smoke + optional).
#
# N-SERIES RETIRED (docs/audit/N_SERIES_RETIRED.md). The mobility profiles did not do what
# their names claimed: N1 crossed no link threshold inside the measurement window, N2 broke a
# single link over the last 18% of it, and N3's "sustained-partial-partition" was a rewiring
# (HD1 GAINS a link to MD4 at t=4s before losing MD2, so it never partitions). Only the static
# condition remains; retired profile names are refused rather than silently re-run as N0.
#
# Usage: scripts/mission_pilot.sh [STATIC] "7 11 23"   [start_s stop_s]
set -u
PROFILES="${1:-STATIC}"; SEEDS="${2:-7 11 23}"
# Retired-profile guard (see docs/audit/N_SERIES_RETIRED.md)
. "$(dirname "$0")/fanet_profile_guard.sh"
for P in $PROFILES; do
  fanet_guard_profile "$P" || exit 2
  case "$P" in
    FANET-STATIC-BASELINE|STATIC) ;;
    *) echo "REFUSED: unknown profile '$P'" >&2; exit 2 ;;
  esac
done
START="${3:-5}"; STOP="${4:-20}"; SIM=$((STOP+2))
REPO=/home/user/honeydrone; FANET="$REPO/simulators/omnetpp/fanet"
MP="$REPO/src/fanet_honeydrone/mission_plane.py"
OUT="$REPO/results"; TRC="$OUT/traces"; mkdir -p "$TRC"
W=/tmp/mission; mkdir -p "$W/results"
set +u; source /home/user/omnetpp-6.0.3/setenv >/dev/null 2>&1; source /home/user/inet4.5/setenv >/dev/null 2>&1; set -u
cd "$FANET"

# one shared schedule (same nodes/payload/timing across all profiles+seeds)
python3 "$MP" gen-apps "$W/apps.txt" "$START" "$STOP" "$W/appmap.json"

# Mobility overrides removed with the N series (static omnetpp.ini formation).
profile_net() { : ; }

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
