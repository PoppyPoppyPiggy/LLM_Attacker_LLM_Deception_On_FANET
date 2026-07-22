#!/usr/bin/env bash
# N1-1 run — execute a config for 3 seeds and export normalized traces + manifests.
#   run.sh [CONFIG] [COMM_RANGE]   (default: T3-M0-AODV 250)
# Results (native .sca/.vec/.rt + normalized JSONL traces) go to the gitignored artifacts tree.
set -eo pipefail
OMNETPP_DIR="${OMNETPP_DIR:-/home/user/omnetpp-6.0.3}"
INET_DIR="${INET_DIR:-/home/user/inet4.5}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="$(git -C "$HERE" rev-parse --show-toplevel)"
CONFIG="${1:-T3-M0-AODV}"
RANGE="${2:-250}"
GIT_COMMIT="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"

source "$OMNETPP_DIR/setenv" -q
OUTBASE="$ROOT/artifacts/simulations/omnetpp"
mkdir -p "$OUTBASE"

for SEED in 0 1 2; do
  SIM_RUN_ID="${CONFIG}-seed${SEED}"
  RESDIR="$OUTBASE/$SIM_RUN_ID/native"
  OUTDIR="$OUTBASE/$SIM_RUN_ID"
  mkdir -p "$RESDIR"
  echo "== run $SIM_RUN_ID (range=${RANGE}m) =="
  opp_run -l "$INET_DIR/src/libINET.so" -n "$HERE/ned:$INET_DIR/src" -u Cmdenv \
    -c "$CONFIG" -r "$SEED" --result-dir="$RESDIR" \
    "--**.wlan[*].radio.transmitter.communicationRange=${RANGE}m" \
    "$HERE/omnetpp.ini" >"$RESDIR/run.log" 2>&1
  SCA=$(ls "$RESDIR"/*.sca | head -1)
  RT=$(ls "$RESDIR"/*.rt 2>/dev/null | head -1 || true)
  python3 "$HERE/scripts/export_traces.py" --sca "$SCA" --rt "$RT" \
    --positions "$HERE/configs/node_positions.csv" --scenario "$CONFIG" --seed "$SEED" \
    --comm-range "$RANGE" --sim-run-id "$SIM_RUN_ID" --git-commit "$GIT_COMMIT" --out "$OUTDIR"
done
echo "done -> $OUTBASE"
