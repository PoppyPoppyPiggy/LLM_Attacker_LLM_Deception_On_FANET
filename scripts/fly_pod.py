#!/usr/bin/env python3
"""KEEP-DORMANT (no caller in the current path) — robust single-pod takeoff (EKF-ready wait + arm-retry + takeoff-retry).

Diagnosis (STEP 1-1/1-2): sim clock is realtime (ratio ~1.0) and params are normal, but a naive
single arm+takeoff leaves motors at idle (PWM 1000, throttle 0). The proven pattern (used by the
working bring_swarm run) is: wait for EKF/GPS ready, set GUIDED, arm with retries, then loop
NAV_TAKEOFF re-asserting GUIDED, and confirm the vehicle actually climbs. Over backplane :5763.

Usage: fly_pod.py <pod> [alt]   -> prints RESULT=PASS if airborne at >=alt*0.7 else FAIL.

CONTAINER NAMES ARE RESOLVED, NEVER ASSEMBLED (V-11) — same fix, same reason as
scripts/mission_load.py: "{POD}-companion" has not named a running container since the
companions took public aliases.
"""
import sys, json, pathlib, subprocess

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from honeydrone import aliases

POD = sys.argv[1]
ALT = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
FC = {"md1": "10.31.1.2", "md2": "10.31.2.2", "md3": "10.31.3.2", "md4": "10.31.4.2", "hd1": "10.31.5.2"}[POD]

PROBE = r'''
import sys, time, json
from pymavlink import mavutil
fc=sys.argv[1]; alt=float(sys.argv[2])
m=mavutil.mavlink_connection("tcp:%s:5763"%fc, source_system=250, source_component=190)
def vhb(to=15):
    t=time.time()
    while time.time()-t<to:
        h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=3)
        if h and h.get_srcComponent()==1 and h.type!=mavutil.mavlink.MAV_TYPE_GCS and 1<=h.get_srcSystem()<=250: return h
hb=vhb()
if not hb: print(json.dumps({"ok":False,"stage":"heartbeat"})); sys.exit()
ts=hb.get_srcSystem();tc=1
def cmd(c,*p):
    p=list(p)+[0]*(7-len(p));m.mav.command_long_send(ts,tc,c,0,*p)
def ackr(c,to=6):
    t=time.time()
    while time.time()-t<to:
        a=m.recv_match(type="COMMAND_ACK",blocking=True,timeout=2)
        if a and a.command==c: return a.result
m.mav.request_data_stream_send(ts,tc,mavutil.mavlink.MAV_DATA_STREAM_ALL,6,1)
def relalt(to=4):
    t=time.time()
    while time.time()-t<to:
        g=m.recv_match(type="GLOBAL_POSITION_INT",blocking=True,timeout=2)
        if g and g.get_srcSystem()==ts: return g.relative_alt/1000.0
    return None
def armed():
    h=vhb(3); return bool(h.base_mode&mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED) if h else None
# if already airborne, done
cur=relalt() or 0.0
if cur >= alt*0.7:
    print(json.dumps({"ok":True,"already":True,"rel_alt":round(cur,1)})); sys.exit()
# EKF/GPS ready
t=time.time();gps=ekf=False
while time.time()-t<45 and not(gps and ekf):
    x=m.recv_match(type=["GPS_RAW_INT","EKF_STATUS_REPORT"],blocking=True,timeout=2)
    if not x: continue
    if x.get_type()=="GPS_RAW_INT" and x.fix_type>=3: gps=True
    if x.get_type()=="EKF_STATUS_REPORT":
        need=mavutil.mavlink.EKF_ATTITUDE|mavutil.mavlink.EKF_VELOCITY_HORIZ|mavutil.mavlink.EKF_POS_HORIZ_ABS
        if x.flags & need==need: ekf=True
# GUIDED + arm (retry) + takeoff (retry, re-assert GUIDED), confirm climb
t0=time.time(); ar=None
for _ in range(10):
    m.mav.set_mode_send(ts,1,4); time.sleep(1.2)
    cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,1)
    ar=ackr(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)
    if ar==0 and armed(): break
    time.sleep(1.5)
tr=None; climbed=False
for _ in range(8):
    m.mav.set_mode_send(ts,1,4); time.sleep(0.8)
    if not armed():
        cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,1); ackr(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)
    cmd(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,0,0,0,0,0,0,alt)
    tr=ackr(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF)
    # watch for climb up to 8s per attempt
    t=time.time()
    while time.time()-t<8:
        a=relalt(2)
        if a is not None and a>=alt*0.7: climbed=True; break
        time.sleep(1)
    if climbed: break
    time.sleep(1)
top=relalt() or 0.0
print(json.dumps({"ok":climbed or top>=alt*0.7,"rel_alt":round(top,1),"arm_result":ar,
                  "takeoff_result":tr,"ekf":ekf,"secs":round(time.time()-t0,1)}))
'''


def main():
    comp = aliases.resolve_container(POD, "companion")
    r = subprocess.run(["docker", "exec", "-i", comp, "python3", "-", FC, str(ALT)],
                       input=PROBE, capture_output=True, text=True, timeout=160)
    d = {}
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"):
            d = json.loads(ln); break
    print(f"FLY pod={POD} alt_target={ALT}")
    print(f"result={json.dumps(d)}")
    ok = bool(d.get("ok"))
    print("RESULT=PASS" if ok else f"RESULT=FAIL stage={d.get('stage','no_climb')} stderr={r.stderr.strip()[:100]}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
