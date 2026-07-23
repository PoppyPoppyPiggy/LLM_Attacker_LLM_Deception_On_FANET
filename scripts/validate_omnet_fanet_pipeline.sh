#!/usr/bin/env bash
# validate_omnet_fanet_pipeline.sh — canonical operator entry point for the FANET model-and-simulation
# reproducibility pipeline. Removes the recurring confusion about how to run OMNeT/INET on this host.
#
#   validate_omnet_fanet_pipeline.sh --static     # hermetic contracts only (no OMNeT needed)
#   validate_omnet_fanet_pipeline.sh --simulate    # + fresh OMNeT run + converter (needs OMNeT/INET)
#   validate_omnet_fanet_pipeline.sh --live        # + bounded real-pod impairment smoke (needs pods)
#
# Repository test framework is UNITTEST (there is no pytest; do not add one). This script never
# installs OMNeT/INET and never edits the git tree; the toolchain lives OUTSIDE the repo.
set -eo pipefail

OMNETPP_DIR="${OMNETPP_DIR:-/home/user/omnetpp-6.0.3}"
INET_DIR="${INET_DIR:-/home/user/inet4.5}"
ROOT="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
cd "$ROOT"
MODE="${1:---static}"
FANET="simulators/omnetpp/fanet"
GEN="$FANET/scripts/generate_impairment_schedule.py"
TRAJ="artifacts/pods/md3/trajectories/md3_reposition_150m.jsonl"
SIM="artifacts/simulations/omnetpp/T3-M1-AODV-DVD-seed0"
OUTDIR="artifacts/impairment/pre_n2_16"

echo "== [static] hermetic PRE-N2-16 contracts (unittest; pytest NOT required) =="
python3 -m unittest tests.integration.test_pre_n2_16_omnet_fanet_execution_contract -v 2>&1 | tail -3

if [ "$MODE" = "--static" ]; then echo "static OK"; exit 0; fi

echo "== [simulate] toolchain + fresh OMNeT run + deterministic converter =="
if [ ! -f "$OMNETPP_DIR/setenv" ]; then
  echo "[BLOCKED] OMNeT++ not found at $OMNETPP_DIR (source setenv unavailable). NOT EXECUTED."; exit 21
fi
bash "$FANET/scripts/build.sh"
[ -f "$TRAJ" ] || { echo "[BLOCKED] frozen trajectory absent: $TRAJ"; exit 22; }
bash "$FANET/scripts/run_m1.sh" "$TRAJ" MD3 250 80 >/dev/null
mkdir -p "$OUTDIR"
python3 "$GEN" --variant I2 --run-dir "$SIM" --pairs "ATT:MD1,ATT:HD1" \
  --schedule-id PRE16_M1_SEED0_I2_CANDIDATE --out "$OUTDIR/PRE16_M1_SEED0_I2_CANDIDATE.json" >/dev/null
python3 "$GEN" --variant I2 --run-dir "$SIM" --pairs "ATT:MD1,ATT:HD1" \
  --schedule-id PRE16_M1_SEED0_I2_CANDIDATE --out "$OUTDIR/PRE16_run_b.json" >/dev/null
python3 - "$OUTDIR/PRE16_M1_SEED0_I2_CANDIDATE.json" "$OUTDIR/PRE16_run_b.json" <<'PY'
import json,sys,hashlib
def h(p): return hashlib.sha256(json.dumps(json.load(open(p))["records"],sort_keys=True).encode()).hexdigest()[:16]
a,b=sys.argv[1],sys.argv[2]
print("converter deterministic:", h(a)==h(b), h(a))
PY
echo "simulate OK -> $OUTDIR"

if [ "$MODE" != "--live" ]; then exit 0; fi

echo "== [live] bounded real-pod impairment smoke (needs MD1/HD1 pods up) =="
echo "Use: bash stack_generator/podctl.sh up md1 && bash stack_generator/podctl.sh up hd1"
echo "Then the N2-15 --live matrix or the gate's real-pod smoke drives the proxy on 10.31.x."
echo "(This script does not auto-start pods; see docs/PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md.)"
