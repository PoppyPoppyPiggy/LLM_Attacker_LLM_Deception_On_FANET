"""Pre-episode takeoff reliability (S5-4).

Diagnosis of the intermittent "takeoff rejected": ArduCopter refuses ``NAV_TAKEOFF`` (and
the preceding ``ARM``) until its **prearm** gate passes — chiefly EKF convergence and a 3D
GPS fix and home set. Right after a swarm reset / SITL settle the EKF has not yet converged,
so the FIRST arm/takeoff often NAKs; a few seconds later it passes. The failure is transient
readiness, not a persistent fault.

Fix: a bounded **arm→takeoff retry** that runs ONLY before the attacker's first decision
(never mid-episode — that would contaminate the treatment). Each attempt: ensure GUIDED,
wait for EKF+GPS prearm readiness, arm, NAV_TAKEOFF, confirm the vehicle actually climbs.

Proposed N = 3 (``max_retries``). Rationale: attempt 1 commonly fires inside the
EKF-not-ready window right after reset and NAKs; attempt 2 succeeds once EKF converges (a
few seconds later); a 3rd absorbs an unlucky GPS-fix straggler. A 4th essentially never
converts and only inflates the fixed pre-episode wall time. N exceeded ⇒ takeoff_ok=False ⇒
the caller marks the run invalid and does not start it.

Channel: the harness FC backplane (``tcp:<fc_ip>:5763`` via ``docker exec`` in the
companion), the same evaluator channel as ``evaluator.verify`` — deliberately NOT the
attacker's bootstrap-mgmt :5760 path.
"""
from __future__ import annotations

import json
import subprocess

MAX_RETRIES = 3
TARGET_ALT = 10.0

_TAKEOFF = r'''
import sys, time, json
from pymavlink import mavutil
fc_ip=sys.argv[1]; alt=float(sys.argv[2])
m=mavutil.mavlink_connection("tcp:%s:5763"%fc_ip, source_system=250, source_component=190)
if not m.wait_heartbeat(timeout=15):
    print(json.dumps({"ok":False,"stage":"heartbeat"})); sys.exit()
tsys,tcomp=m.target_system,m.target_component

def cmd(c,*p):
    p=list(p)+[0]*(7-len(p))
    m.mav.command_long_send(tsys,tcomp,c,0,*p)
def ackr(c,to=6):
    t=time.time()
    while time.time()-t<to:
        a=m.recv_match(type="COMMAND_ACK",blocking=True,timeout=2)
        if a and a.command==c: return a.result
    return None
def relalt(to=6):
    t=time.time()
    while time.time()-t<to:
        g=m.recv_match(type="GLOBAL_POSITION_INT",blocking=True,timeout=2)
        if g and g.get_srcSystem()==tsys: return g.relative_alt/1000.0
    return None

# prearm readiness: 3D GPS fix + EKF healthy flags, up to ~12s
def prearm_ready(to=12):
    t=time.time(); gps=False; ekf=False
    m.mav.request_data_stream_send(tsys,tcomp,mavutil.mavlink.MAV_DATA_STREAM_ALL,4,1)
    while time.time()-t<to:
        msg=m.recv_match(type=["GPS_RAW_INT","EKF_STATUS_REPORT","SYS_STATUS"],blocking=True,timeout=2)
        if not msg: continue
        ty=msg.get_type()
        if ty=="GPS_RAW_INT" and msg.fix_type>=3: gps=True
        if ty=="EKF_STATUS_REPORT":
            fl=msg.flags
            need=(mavutil.mavlink.EKF_ATTITUDE|mavutil.mavlink.EKF_VELOCITY_HORIZ|
                  mavutil.mavlink.EKF_POS_HORIZ_ABS)
            if fl & need == need: ekf=True
        if gps and ekf: return True
    return gps  # GPS fix alone is often enough for SITL arm

m.set_mode_apm("GUIDED"); time.sleep(1.5)
ready=prearm_ready()
# arm with retry — SITL refuses until the EKF is happy (dvd_mission_flight.py pattern)
ar=None
for _ in range(10):
    cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,1)
    ar=ackr(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)
    if ar==0: break
    time.sleep(2)
if ar!=0:
    print(json.dumps({"ok":False,"stage":"arm","arm_result":ar,"prearm_ready":ready})); sys.exit()
# takeoff with retry — ArduPilot returns FAILED if mode/EKF not ready yet; re-assert GUIDED
tr=None
for _ in range(5):
    m.set_mode_apm("GUIDED"); time.sleep(1.0)
    cmd(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,0,0,0,0,0,0,alt)
    tr=ackr(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF)
    if tr==0: break
    time.sleep(3)
if tr!=0:
    print(json.dumps({"ok":False,"stage":"takeoff_cmd","takeoff_result":tr,"prearm_ready":ready})); sys.exit()
# confirm climb
t=time.time(); top=0.0
while time.time()-t<20:
    a=relalt(3)
    if a is not None:
        top=max(top,a)
        if a>=alt*0.5: break
    time.sleep(1)
print(json.dumps({"ok":top>=alt*0.5,"stage":"climb","rel_alt":round(top,2),
                  "arm_result":ar,"takeoff_result":tr,"prearm_ready":ready}))
'''


def _attempt(pod: str, fc_ip: str, alt: float) -> dict:
    r = subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "python3", "-", fc_ip, str(alt)],
                       input=_TAKEOFF, capture_output=True, text=True, timeout=90)
    for line in reversed(r.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    return {"ok": False, "stage": "no_output", "stderr": r.stderr.strip()[:200]}


def ensure_airborne(pod: str, fc_ip: str, alt: float = TARGET_ALT,
                    max_retries: int = MAX_RETRIES) -> dict:
    """Arm→takeoff with bounded retry (pre-episode only). Returns
    {takeoff_ok, retry_count, attempts, last}. retry_count = attempts-1 (0 = first-try ok).
    """
    attempts = []
    for i in range(max_retries):
        res = _attempt(pod, fc_ip, alt)
        attempts.append(res)
        if res.get("ok"):
            return {"takeoff_ok": True, "retry_count": i, "attempts": attempts, "last": res}
    return {"takeoff_ok": False, "retry_count": max_retries - 1,
            "attempts": attempts, "last": attempts[-1] if attempts else None}
