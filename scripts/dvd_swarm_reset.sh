#!/bin/bash
# Inter-episode reset (FIXED 2026-08). Clean SITL RELAUNCH -> STANDBY baseline, NO container
# restart. Root cause of the prior FAIL: dvd_pod_ctl.py connected to tcp:127.0.0.1:5760, but
# :5760 is now a UDP mavlink-router server (not TCP) -> status returned empty -> FAIL.
#
# New approach (robust to any bad vehicle state): pkill arducopter on each FC, relaunch SITL via
# dvd_swarm_boot.sh, ensure routerd, then VERIFY each pod over the backplane tcp:<fc_ip>:5763
# (the reliable setup channel). Baseline = disarmed, arducopter present, routerd running, on ground.
#
# Does NOT restart/recreate the FC container (that kills SITL; init.sh only runs socat).
# Accepts and ignores legacy flags (--router --ledger) for caller compatibility.
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
BOOT="$REPO/scripts/dvd_swarm_boot.sh"
PODS="md1 md2 md3 md4 hd1"
declare -A FC=( [md1]=10.31.1.2 [md2]=10.31.2.2 [md3]=10.31.3.2 [md4]=10.31.4.2 [hd1]=10.31.5.2 )

echo "== reset start $(date +%s) =="
# 1. kill SITL on each FC (clean relaunch; NOT a container restart)
for p in $PODS; do
  docker exec "${p}-flight-controller" pkill -f arducopter  >/dev/null 2>&1
  docker exec "${p}-flight-controller" pkill -f sim_vehicle  >/dev/null 2>&1
done
sleep 3
# 2. relaunch SITL via the boot script (idempotent; --no-rebuild)
bash "$BOOT" $PODS >/tmp/reset_boot.log 2>&1
sleep 18
# 3. ensure routerd on each companion
for p in $PODS; do
  n=$(docker exec "${p}-companion" pgrep -c -f mavlink-routerd 2>/dev/null || echo 0)
  if [ "$n" -eq 0 ]; then
    docker exec -d "${p}-companion" bash -c "mavlink-routerd -c /tmp/swarm-mavlink-router.conf > /tmp/mr.log 2>&1"
  fi
done
sleep 3
# 4. verify over backplane :5763
FAIL=0
printf "%-5s | %-10s | %-6s | %-8s | %-7s | %s\n" pod mode armed rel_alt ardPID routerd
for p in $PODS; do
  ard=$(docker exec "${p}-flight-controller" pgrep -f arducopter 2>/dev/null | head -1)
  rd=$(docker exec "${p}-companion" pgrep -c -f mavlink-routerd 2>/dev/null || echo 0)
  st=$(docker exec "${p}-companion" python3 -c "
import json
from pymavlink import mavutil
try:
    m=mavutil.mavlink_connection('tcp:${FC[$p]}:5763'); m.wait_heartbeat(timeout=12)
    h=m.messages.get('HEARTBEAT')
    m.mav.request_data_stream_send(m.target_system,1,mavutil.mavlink.MAV_DATA_STREAM_ALL,2,1)
    g=m.recv_match(type='GLOBAL_POSITION_INT',blocking=True,timeout=4)
    print(json.dumps({'mode':mavutil.mode_string_v10(h),
        'armed':bool(h.base_mode&mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED),
        'alt':round(g.relative_alt/1000.0,1) if g else None}))
except Exception as e:
    print(json.dumps({'mode':None,'armed':None,'alt':None,'err':str(e)[:40]}))
" 2>/dev/null)
  mode=$(echo "$st" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("mode"))' 2>/dev/null)
  armed=$(echo "$st" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("armed"))' 2>/dev/null)
  alt=$(echo "$st" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("alt"))' 2>/dev/null)
  printf "%-5s | %-10s | %-6s | %-8s | %-7s | %s\n" "$p" "${mode:-?}" "${armed:-?}" "${alt:-?}" "${ard:-NONE}" "$rd"
  if [ "$armed" != "False" ] || [ -z "$ard" ] || [ "$rd" -lt 1 ] || [ -z "$mode" ] || [ "$mode" = "None" ]; then
    FAIL=1
  fi
done
echo "== reset end $(date +%s) =="
if [ "$FAIL" -eq 0 ]; then
  echo "RESET_RESULT=PASS"; exit 0
else
  echo "RESET_RESULT=FAIL -> RUN INVALID"; exit 1
fi
