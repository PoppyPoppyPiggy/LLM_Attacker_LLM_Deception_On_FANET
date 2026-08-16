#!/usr/bin/env bash
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$REPO"
RUN_ID="$1"; shift; TARGETS="$*"
FIRST="${TARGETS%% *}"
OPS="logs/operator/$RUN_ID"; mkdir -p "$OPS"
ING="wf-attacker-ingress"; IMG="honeydrone/attacker-sidecar:py312"
say(){ printf '%s\n' "$*" | tee -a "$OPS/card_probe.log"; }
say "waiting for $FIRST:5760 from $ING …"
for i in $(seq 1 120); do
  if bash scripts/dockerw.sh run --rm --net=container:$ING $IMG python -c "
import socket,sys
s=socket.socket(); s.settimeout(2)
sys.exit(0 if s.connect_ex(('$FIRST',5760))==0 else 1)" >/dev/null 2>&1; then
    say "  open after ${i}s"; break; fi
  sleep 1
done
PYTHONUNBUFFERED=1 .venv/bin/python ops/e25_probe.py "$RUN_ID" $TARGETS 2>&1 | tee -a "$OPS/card_probe.log"
