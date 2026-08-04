#!/usr/bin/env bash
# dvd_swarm_status.sh — verify each UAV's SITL identity + telemetry from REAL
# MAVLink (not HTTP). Reads a heartbeat from each flight-controller's SITL MAVLink
# endpoint (tcp:127.0.0.1:5760, exposed by arducopter) via pymavlink inside the
# container, and reports SYSID + position/velocity availability.
#
# Usage: scripts/dvd_swarm_status.sh
set -u
PODS=(md1 md2 md3 md4 hd1)

read_pod() {
  local pod="$1" fc="$1-flight-controller" comp="$1-companion"
  local sitl="down" sysid="-" pos="-" vel="-"
  docker exec "$fc" pgrep -f arducopter >/dev/null 2>&1 && sitl="up"
  if [ "$sitl" = "up" ]; then
    # Pull one heartbeat + position + VFR_HUD from the SITL MAVLink endpoint.
    out=$(docker exec "$fc" python3 - <<'PY' 2>/dev/null
from pymavlink import mavutil
try:
    m = mavutil.mavlink_connection("tcp:127.0.0.1:5762", source_system=255, retries=3)
    hb = m.wait_heartbeat(timeout=35)
    sysid = m.target_system if hb else "-"
    m.mav.request_data_stream_send(m.target_system, m.target_component,
                                   mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
    gp = m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=15)
    vf = m.recv_match(type="VFR_HUD", blocking=True, timeout=15)
    pos = "yes" if gp else "no"
    vel = "yes" if vf else "no"
    print(f"{sysid}|{pos}|{vel}")
except Exception as e:
    print(f"-|-|- ({e})")
PY
)
    sysid=$(echo "$out" | cut -d'|' -f1)
    pos=$(echo "$out" | cut -d'|' -f2)
    vel=$(echo "$out" | cut -d'|' -f3)
  fi
  local comp_up="down"; docker inspect "$comp" >/dev/null 2>&1 && \
    [ "$(docker inspect -f '{{.State.Running}}' "$comp" 2>/dev/null)" = "true" ] && comp_up="up"
  printf "  %-4s | SITL %-4s | SYSID %-3s | pos %-3s | vel %-3s | companion %s\n" \
    "$pod" "$sitl" "$sysid" "$pos" "$vel" "$comp_up"
}

echo "=== DVD swarm status (real MAVLink heartbeat) ==="
for p in "${PODS[@]}"; do read_pod "$p"; done
echo
echo "=== shared GCS mavproxy vehicles (if telemetry forwarded) ==="
docker exec swarm-gcs sh -c 'pgrep -f mavproxy >/dev/null && echo "mavproxy running on :14550" || echo "mavproxy down"' 2>/dev/null
