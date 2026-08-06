#!/usr/bin/env python3
"""Machine-readable environment VERIFY block for Makefile targets.

Usage: env_verify.py <target-name> [mode]
  mode = status   -> print state only (RESULT=PASS if all pods readable)
         hygiene  -> expected state (baseline 16/0 OR reconfigured 17/1 if seg_attacker exists),
                     sitl up, routerd>=2, all disarmed
         baseline -> hygiene AND mode==STABILIZE AND rel_alt~0 (STANDBY on ground)

Reads FC state over the backplane tcp:<fc_ip>:5763 (setup channel). Never touches FC
containers. Exit code 0 on PASS, 1 on FAIL.
"""
import sys, json, subprocess, datetime

TARGET = sys.argv[1] if len(sys.argv) > 1 else "verify"
MODE = sys.argv[2] if len(sys.argv) > 2 else "status"
FC = {"md1": "10.31.1.2", "md2": "10.31.2.2", "md3": "10.31.3.2", "md4": "10.31.4.2", "hd1": "10.31.5.2"}
PODS = ["md1", "md2", "md3", "md4", "hd1"]


def sh(*a):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


nc = len(sh("docker", "ps", "-q").split())   # RUNNING only (stopped cap-*/probe-* not counted)
sidecar = len(sh("docker", "ps", "-q", "-f", "name=build2-attacker").split())
# Two explicit expected states (M1): baseline = 16 swarm / 0 sidecar; reconfigured (A2-lite
# applied, seg_attacker exists) = 16 swarm + 1 attacker sidecar = 17 / 1.
reconfigured = bool(sh("docker", "network", "ls", "-q", "-f", "name=seg_attacker").strip())
exp_nc, exp_sc = (17, 1) if reconfigured else (16, 0)
# INFO only: stopped containers pile up because the guard blocks `docker rm` (cap-*/probe-*/
# veth-probe-target/alpine-tcpdump-build). Visible, NOT a FAIL condition. (guard narrowing = post-M1.)
stopped = len(sh("docker", "ps", "-aq", "-f", "status=exited").split())
ts = datetime.datetime.now().isoformat(timespec="seconds")
print(f"VERIFY target={TARGET} ts={ts}")
print(f"containers={nc} sidecar={sidecar} state={'reconfigured' if reconfigured else 'baseline'} expected={exp_nc}/{exp_sc}")
print(f"stopped_containers={stopped}  # INFO (guard blocks docker rm; not a FAIL)")
fail = MODE in ("hygiene", "baseline") and (nc != exp_nc or sidecar != exp_sc)

FCPROG = """
import json
from pymavlink import mavutil
try:
    m=mavutil.mavlink_connection('tcp:%s:5763'); m.wait_heartbeat(timeout=10)
    h=m.messages.get('HEARTBEAT')
    m.mav.request_data_stream_send(m.target_system,1,mavutil.mavlink.MAV_DATA_STREAM_ALL,2,1)
    g=m.recv_match(type='GLOBAL_POSITION_INT',blocking=True,timeout=4)
    print(json.dumps({'mode':mavutil.mode_string_v10(h),
        'armed':bool(h.base_mode&mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED),
        'alt':round(g.relative_alt/1000.0,1) if g else None}))
except Exception:
    print(json.dumps({'mode':None,'armed':None,'alt':None}))
"""

for p in PODS:
    ard = sh("docker", "exec", f"{p}-flight-controller", "pgrep", "-f", "arducopter")
    sitl = "up" if ard else "down"
    rd = sh("docker", "exec", f"{p}-companion", "pgrep", "-c", "-f", "mavlink-routerd") or "0"
    out = subprocess.run(["docker", "exec", "-i", f"{p}-companion", "python3", "-"],
                         input=(FCPROG % FC[p]), capture_output=True, text=True, timeout=30).stdout
    d = {}
    for ln in out.splitlines():
        if ln.strip().startswith("{"):
            try:
                d = json.loads(ln)
            except Exception:
                pass
    mode, armed, alt = d.get("mode"), d.get("armed"), d.get("alt")
    print(f"pod={p} sitl={sitl} routerd={rd} mode={mode} armed={str(armed).lower()} rel_alt={alt}")
    try:
        rdn = int(rd)
    except Exception:
        rdn = 0
    if MODE in ("hygiene", "baseline") and (sitl != "up" or rdn < 2 or armed is not False):
        fail = True
    if MODE == "baseline" and (mode != "STABILIZE" or (alt is not None and abs(alt) > 1.0)):
        fail = True
    if MODE == "status" and mode is None:
        fail = True

print("RESULT=FAIL" if fail else "RESULT=PASS")
sys.exit(1 if fail else 0)
