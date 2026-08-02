#!/usr/bin/env bash
# mission_replay_pilot.sh — Measurement-driven pilot. Replays ONE fixed Docker measurement
# schedule (results/omnet_mission_schedule.csv) across seeds in the verified OMNeT
# AODV FANET, preserving message_id, then computes mission metrics per run.
# Same measurement log for every network condition (so the network effect is isolated).
#
#
# N-SERIES RETIRED (docs/audit/N_SERIES_RETIRED.md): the mobility profiles never crossed a
# link threshold inside the measurement window (N1: 0% of messages), and the replay is
# airtime-dominated so the seed spread exceeded every between-profile difference. Only the
# static condition remains; a profile argument other than STATIC is refused rather than
# silently producing a differently-labelled copy of the same run.
#
# Usage: mission_replay_pilot.sh [STATIC] "7 11 23 31 37 41 43 47 53 59"
set -u
PROFILES="${1:-STATIC}"; SEEDS="${2:-7 11 23 31 37 41 43 47 53 59}"
# Retired-profile guard (see docs/audit/N_SERIES_RETIRED.md)
. "$(dirname "$0")/fanet_profile_guard.sh"
for P in $PROFILES; do
  fanet_guard_profile "$P" || exit 2
  case "$P" in
    FANET-STATIC-BASELINE|STATIC) ;;
    *) echo "REFUSED: unknown profile '$P'" >&2; exit 2 ;;
  esac
done
REPO=/home/user/honeydrone; FANET="$REPO/simulators/omnetpp/fanet"
MP="$REPO/src/fanet_honeydrone/mission_plane.py"
SCHED="$REPO/results/omnet_mission_schedule.csv"
OUT="$REPO/results"; RES="$OUT/mission_results"; mkdir -p "$RES"
METRICS="$OUT/mission_measurement_metrics.csv"; rm -f "$METRICS"
W=/tmp/mrep; mkdir -p "$W/results"
set +u; source /home/user/omnetpp-6.0.3/setenv >/dev/null 2>&1; source /home/user/inet4.5/setenv >/dev/null 2>&1; set -u
cd "$FANET"

python3 "$MP" gen-replay "$SCHED" "$W/apps.txt" "$W/appmap.json"

# Mobility overrides removed with the N series. Nodes keep the omnetpp.ini static formation.
profile_net() { : ; }

for P in $PROFILES; do
 for S in $SEEDS; do
  RUN="R-${P}-D0-S$(printf %02d "$S")"
  # 20s, not 12s: the schedule's last send is ~11.5s and 12s truncated in-flight packets
  # (12s -> 20s recovered ~+0.05 PDR; nothing changes beyond 20s). See N_SERIES_RETIRED.md.
  { echo "[Config MISSION-$P]"; echo "sim-time-limit = 20s";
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
