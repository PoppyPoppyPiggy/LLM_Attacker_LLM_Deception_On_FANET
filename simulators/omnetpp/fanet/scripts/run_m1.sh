#!/usr/bin/env bash
# N1-2 M1 run — replay a REAL DVD/ArduPilot trajectory as OMNeT++/INET mobility.
#   run_m1.sh <recorded_trajectory.jsonl> [MOVING_NODE] [COMM_RANGE] [SIM_TIME_LIMIT]
# Steps: (1) convert the recorded trajectory -> BonnMotion (generated/, gitignored),
# (2) run T3-M1-AODV-DVD for 3 seeds with the moving node replaying it, (3) export M1
# traces + manifest, (4) validate M1 acceptance. ArduPilot is the trajectory authority;
# this is OFFLINE trace-replay (no co-simulation, nothing fed back to the flight controller).
set -eo pipefail
# A-22 (T). No default path: discovery is OMNETPP_ROOT -> PATH -> config/toolchain.yaml,
# implemented once in src/honeydrone/environment.py. The former default
# (/home/user/omnetpp-6.0.3) belonged to a host that no longer exists and turned "not
# installed here" into "No such file or directory" on every run.
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/toolchain.sh"
if [ "$OMNETPP_STATE" != "FOUND" ]; then
  echo "RESULT=TOOLCHAIN_MISSING"
  echo "detail=$OMNETPP_DETAIL"
  exit 1
fi
OMNETPP_DIR="$OMNETPP_ROOT"
INET_DIR="$INET_ROOT"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="$(git -C "$HERE" rev-parse --show-toplevel)"
TRACE="${1:?usage: run_m1.sh <recorded_trajectory.jsonl> [MOVING_NODE] [COMM_RANGE] [SIM_TIME_LIMIT]}"
NODE="${2:-MD3}"
RANGE="${3:-250}"
SIMLIM="${4:-80}"
CONFIG="T3-M1-AODV-DVD"
GIT_COMMIT="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"

# (1) real trajectory -> ENU/BonnMotion (generated/ is gitignored)
mkdir -p "$HERE/generated"
python3 "$HERE/scripts/dvd_trace_to_mobility.py" "$TRACE" "$NODE" \
  "$HERE/configs/node_positions.csv" "$HERE/generated"
BONN="$HERE/generated/$(echo "$NODE" | tr '[:upper:]' '[:lower:]')_mobility.bonnmotion"
[ -s "$BONN" ] || { echo "no BonnMotion produced: $BONN" >&2; exit 3; }

[ -f "$OMNETPP_DIR/setenv" ] && . "$OMNETPP_DIR/setenv" -q
OUTBASE="$ROOT/artifacts/simulations/omnetpp"
mkdir -p "$OUTBASE"
cd "$HERE"   # so the ini's relative traceFile (generated/...) resolves

for SEED in 0 1 2; do
  SIM_RUN_ID="${CONFIG}-seed${SEED}"
  RESDIR="$OUTBASE/$SIM_RUN_ID/native"; OUTDIR="$OUTBASE/$SIM_RUN_ID"
  mkdir -p "$RESDIR"
  echo "== run $SIM_RUN_ID (range=${RANGE}m, moving=$NODE) =="
  opp_run -l "$INET_DIR/src/libINET.so" -n "$HERE/ned:$INET_DIR/src" -u Cmdenv \
    -c "$CONFIG" -r "$SEED" --result-dir="$RESDIR" \
    "--**.wlan[*].radio.transmitter.communicationRange=${RANGE}m" \
    "$HERE/omnetpp.ini" >"$RESDIR/run.log" 2>&1
  SCA=$(ls "$RESDIR"/*.sca | head -1)
  RT=$(ls "$RESDIR"/*.rt 2>/dev/null | head -1 || true)
  python3 "$HERE/scripts/export_traces.py" --sca "$SCA" --rt "$RT" \
    --positions "$HERE/configs/node_positions.csv" --scenario "$CONFIG" --seed "$SEED" \
    --comm-range "$RANGE" --sim-run-id "$SIM_RUN_ID" --git-commit "$GIT_COMMIT" \
    --mobility-phase M1 --mobility-node "$NODE" --mobility-bonnmotion "$BONN" \
    --sim-time-limit "$SIMLIM" --out "$OUTDIR"
  python3 "$HERE/scripts/validate_results.py" "$OUTDIR"
done
echo "done -> $OUTBASE"
