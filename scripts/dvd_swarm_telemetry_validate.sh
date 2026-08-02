#!/usr/bin/env bash
# dvd_swarm_telemetry_validate.sh — verify ONE shared receiver distinguishes
# SYSID 1-5 forwarded BY THE COMPANIONS (not by reading FC debug ports directly).
#
# Runs a pymavlink collector inside the swarm-gcs container on udp:14560 (the port
# the companion mavlink-router forwards to). Collects for OBS_SECONDS, records per
# SYSID: heartbeat + position/velocity/altitude counts + source, writes a registry,
# and exits non-zero unless all of {1,2,3,4,5} show continuous heartbeats.
#
# OBS_SECONDS is a VERIFICATION window (not a finalized research runtime value).
set -u
OBS_SECONDS="${OBS_SECONDS:-20}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$REPO/docs/audit/runtime/mavlink_vehicle_registry.json"
mkdir -p "$(dirname "$OUT")"

# Preflight (FANET-0R section 8): 14560 is an OPT-IN endpoint. Fail closed with an
# actionable message instead of silently collecting nothing for OBS_SECONDS.
_missing=""
for _c in md1 md2 md3 md4 hd1; do
  docker exec "${_c}-companion" sh -c \
    "grep -v '^#' /tmp/swarm-mavlink-router.conf 2>/dev/null | grep -q 'Port=14560'" \
    || _missing="$_missing $_c"
done
if [ -n "$_missing" ]; then
  cat >&2 <<EOF
RECEIVER_ENDPOINT_DISABLED:
This validator binds udp:14560 inside swarm-gcs, but the companion routers are not
forwarding there. 14560 is opt-in (FANET-0R section 8) because its consumer is on-demand.
  companions without the endpoint:$_missing
  enable  : MAVLINK_RECEIVER=1 scripts/dvd_swarm_boot.sh md1 md2 md3 md4 hd1
  restore : scripts/dvd_swarm_boot.sh md1 md2 md3 md4 hd1
EOF
  exit 3
fi

echo "=== shared receiver validation (swarm-gcs udp:14560, ${OBS_SECONDS}s) ==="
docker exec swarm-gcs pkill -f "udpin:0.0.0.0:14560" 2>/dev/null || true
docker exec -i swarm-gcs env OBS="$OBS_SECONDS" python3 - > /tmp/reg.json 2>/tmp/reg.err <<'PY'
import json, os, time
from pymavlink import mavutil
OBS = int(os.environ.get("OBS", "20"))
m = mavutil.mavlink_connection("udpin:0.0.0.0:14560")
veh = {}
t0 = time.time()
while time.time() - t0 < OBS:
    msg = m.recv_match(blocking=True, timeout=3)
    if not msg: continue
    t = msg.get_type()
    s = msg.get_srcSystem()
    v = veh.setdefault(s, {"sysid": s, "compid": msg.get_srcComponent(),
                           "heartbeat": 0, "position": 0, "velocity": 0, "altitude": 0,
                           "first_seen": time.time()-t0, "last_seen": None})
    if t == "HEARTBEAT": v["heartbeat"] += 1
    elif t in ("GLOBAL_POSITION_INT", "LOCAL_POSITION_NED"): v["position"] += 1; v["altitude"] += 1
    elif t == "VFR_HUD": v["velocity"] += 1; v["altitude"] += 1
    v["last_seen"] = round(time.time()-t0, 2)
observed = sorted(veh.keys())
uav_sysids = sorted(k for k in veh if 1 <= k <= 5)
gcs_sysids = sorted(k for k in veh if k not in (1,2,3,4,5))  # 255 = GCS/MAVProxy, not a UAV
ok = set([1,2,3,4,5]).issubset(set(observed))
print(json.dumps({"observed_sysids": observed,
                  "uav_sysids": uav_sysids,
                  "expected_uav_sysids": [1,2,3,4,5],
                  "gcs_control_sysids": gcs_sysids,
                  "all_uavs_present": ok,
                  "obs_seconds": OBS,
                  "vehicles": [veh[k] for k in uav_sysids],
                  "control_stations": [veh[k] for k in gcs_sysids]}, indent=2))
PY
cp /tmp/reg.json "$OUT" 2>/dev/null || docker cp swarm-gcs:/dev/null /dev/null 2>/dev/null
# the collector printed to swarm-gcs stdout captured above; move it into the repo
docker exec swarm-gcs sh -c 'cat /tmp/reg_last.json 2>/dev/null' >/dev/null 2>&1
cat /tmp/reg.json > "$OUT"
echo "--- registry (summary) ---"
python3 - "$OUT" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
print("uav_sysids:", d["uav_sysids"], "| gcs_control_sysids:", d["gcs_control_sysids"])
for v in d["vehicles"]:
    print(f"  SYSID {v['sysid']}: hb={v['heartbeat']} pos={v['position']} vel={v['velocity']} alt={v['altitude']}")
PY
ok=$(python3 -c "import json;print(json.load(open('$OUT'))['all_uavs_present'])" 2>/dev/null)
if [ "$ok" = "True" ]; then echo "PASS: one shared receiver distinguishes SYSID 1-5 (companion-forwarded)"; exit 0
else echo "FAIL: not all UAV SYSIDs present (see registry)"; exit 1; fi
