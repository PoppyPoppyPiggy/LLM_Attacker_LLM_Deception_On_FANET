#!/usr/bin/env bash
# N1-1 build/preflight — verifies the pinned OMNeT++/INET toolchain and NED model.
# The model has NO custom C++ (NED + ini only), so there is nothing to compile; INET's
# prebuilt libINET.so is loaded at run time. This script just verifies the toolchain.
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

[ -f "$OMNETPP_DIR/setenv" ] && . "$OMNETPP_DIR/setenv" -q
command -v opp_run >/dev/null || { echo "opp_run not found (OMNeT++ toolchain)"; exit 1; }
[ -f "$INET_DIR/src/libINET.so" ] || { echo "libINET.so not found at $INET_DIR/src"; exit 1; }
echo "OMNeT++: $(cat "$OMNETPP_DIR/Version")"
echo "INET:    $INET_DIR ($(cat "$INET_DIR/Version" 2>/dev/null || echo 4.5))"
echo "model:   $HERE (NED-only; no compilation needed)"
# NED syntax check
opp_run -l "$INET_DIR/src/libINET.so" -n "$HERE/ned:$INET_DIR/src" -u Cmdenv \
  -c T3-M0-AODV -a "$HERE/omnetpp.ini" >/dev/null 2>&1 && echo "NED/config load: OK" || {
  echo "NED/config load FAILED"; exit 1; }
