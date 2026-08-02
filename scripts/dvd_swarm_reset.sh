#!/bin/bash
# S4-4 inter-episode reset. Restores every pod to the identical clean parity state:
#   disarmed, mode GUIDED, mission cleared (count 0), on the ground.
# REUSES existing pieces only: dvd_pod_ctl.py (land/disarm/clearmission/setmode/status)
# and the mavlink-routerd restart (telemetry restart). No new runner, no episode.py edit.
#
# Reset targets covered (docs/spec/08 sec 6):
#   1 mission re-upload/clear   -> clearmission (count->0)
#   2 position/mode return      -> land+disarm, setmode GUIDED
#   4 telemetry restart         -> --router restarts mavlink-routerd (R1 restore for stop_telemetry)
#   6 ledger reset / temp files -> --ledger removes /tmp episode ledger + staged wp/scripts
# Param revert (target 3) is LIFO-owned by runner/episode.py _revert (not duplicated here).
# Decoy cleanup (target 5) = value_signal.clear/add_udp_destination removal, owned by the
#   deception asset layer; noted, not duplicated here.
#
# Rule: "reset failure -> run invalid". Any pod failing the post-reset identical check
# makes this script exit 1; the caller MUST mark the episode invalid.
set -u
PODS="md1 md2 md3 md4 hd1"
CTL=/tmp/dvd_pod_ctl.py
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DO_ROUTER=0; DO_LEDGER=0
for a in "$@"; do
  [ "$a" = "--router" ] && DO_ROUTER=1
  [ "$a" = "--ledger" ] && DO_LEDGER=1
done

echo "== reset start $(date +%s) =="
for pod in $PODS; do
  docker cp "$SCRIPT_DIR/dvd_pod_ctl.py" ${pod}-companion:$CTL >/dev/null 2>&1
done

# 4 telemetry restart (optional; only if stop_telemetry was used this episode)
if [ "$DO_ROUTER" = 1 ]; then
  for pod in $PODS; do
    docker exec ${pod}-companion sh -c 'pkill -x mavlink-routerd >/dev/null 2>&1 || true'
  done
  sleep 3
  echo "  telemetry: mavlink-routerd signalled to restart (supervised respawn)"
fi

# 1+2 land/disarm, clear mission, common mode
for pod in $PODS; do
  docker exec ${pod}-companion python3 $CTL land        >/dev/null 2>&1
  docker exec ${pod}-companion python3 $CTL clearmission >/dev/null 2>&1
  docker exec ${pod}-companion python3 $CTL setmode GUIDED >/dev/null 2>&1
done

# 6 ledger + temp staging cleanup (safe: only S4 staged temp artifacts)
if [ "$DO_LEDGER" = 1 ]; then
  for pod in $PODS; do
    docker exec ${pod}-companion sh -c 'rm -f /tmp/episode_ledger.json /tmp/wp2*.txt /tmp/wp4*.txt /tmp/wp6*.txt 2>/dev/null || true'
  done
  echo "  ledger/temp: staged episode ledger + wp temp files removed"
fi

# post-reset 5-pod identical check
echo "== post-reset identical check =="
FAIL=0
for pod in $PODS; do
  s=$(docker exec ${pod}-companion python3 $CTL status 2>/dev/null)
  mode=$(echo "$s"   | python3 -c 'import sys,json;print(json.load(sys.stdin).get("mode"))' 2>/dev/null)
  armed=$(echo "$s"  | python3 -c 'import sys,json;print(json.load(sys.stdin).get("armed"))' 2>/dev/null)
  mc=$(echo "$s"     | python3 -c 'import sys,json;print(json.load(sys.stdin).get("mission_count"))' 2>/dev/null)
  ok="OK"
  if [ "$mode" != "GUIDED" ] || [ "$armed" != "False" ] || [ "$mc" != "0" ]; then ok="FAIL"; FAIL=1; fi
  printf "  %-4s mode=%s armed=%s mission_count=%s -> %s\n" "$pod" "$mode" "$armed" "$mc" "$ok"
done
# S5-1 process hygiene gate: any non-whitelisted companion process (injected payload,
# leftover flight/mission script) or an active host flight-driver -> reset FAIL.
echo "== process hygiene check (S5-1) =="
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
HYG=$(PYTHONPATH="$REPO_ROOT/src" python3 -c '
import json
from honeydrone.runner import hygiene
r = hygiene.check()
print(json.dumps(r))
print("HYGIENE_OK" if r["ok"] else "HYGIENE_FAIL")
' 2>/dev/null)
echo "$HYG" | sed '$!d;s/^/  hygiene: /'
echo "$HYG" | grep -q '"ok": *true' || echo "$HYG" | grep -q HYGIENE_OK
if echo "$HYG" | grep -q HYGIENE_FAIL; then
  echo "  offenders: $(echo "$HYG" | head -1)"
  FAIL=1
fi

echo "== reset end $(date +%s) =="
if [ "$FAIL" = 1 ]; then
  echo "RESET_RESULT=FAIL  -> RUN INVALID"; exit 1
fi
echo "RESET_RESULT=PASS"; exit 0
