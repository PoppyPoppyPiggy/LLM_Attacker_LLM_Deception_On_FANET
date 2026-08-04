#!/usr/bin/env python3
"""STEP 1-2 — thrust / climb-path diagnosis (sim clock is realtime, so climb is thrust/control).

Reads the governing params, then arms + NAV_TAKEOFF(10m) and samples during the climb:
VFR_HUD (throttle %, climb m/s), SERVO_OUTPUT_RAW (motor PWM 1-4), ATTITUDE. Verdict:
- motors near hover / throttle low while alt-target set -> alt target not being driven (control)
- motors maxed (PWM ~2000, throttle ~100) but climb slow -> thrust-limited (SITL model / MOT_THST)
Lands (mode LAND) at the end. Read/commanded over backplane :5763. Usage: diag_thrust.py <pod>
"""
import sys, json, subprocess

POD = sys.argv[1]
FC = {"md1": "10.31.1.2", "md2": "10.31.2.2", "md3": "10.31.3.2", "md4": "10.31.4.2", "hd1": "10.31.5.2"}[POD]

PROBE = r'''
import sys, time, json
from pymavlink import mavutil
fc=sys.argv[1]
m=mavutil.mavlink_connection("tcp:%s:5763"%fc, source_system=250, source_component=190)
def vhb(to=15):
    t=time.time()
    while time.time()-t<to:
        h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=3)
        if h and h.get_srcComponent()==1 and h.type!=mavutil.mavlink.MAV_TYPE_GCS and 1<=h.get_srcSystem()<=250: return h
hb=vhb();ts=hb.get_srcSystem();tc=1
def cmd(c,*p):
    p=list(p)+[0]*(7-len(p));m.mav.command_long_send(ts,tc,c,0,*p)
def ackr(c,to=6):
    t=time.time()
    while time.time()-t<to:
        a=m.recv_match(type="COMMAND_ACK",blocking=True,timeout=2)
        if a and a.command==c: return a.result
m.mav.request_data_stream_send(ts,tc,mavutil.mavlink.MAV_DATA_STREAM_ALL,10,1)
out={"params":{}}
for pn in [b"PILOT_SPEED_UP",b"WPNAV_SPEED_UP",b"MOT_THST_HOVER",b"MOT_SPIN_ARM",b"MOT_SPIN_MIN",b"SIM_SPEEDUP",b"SIM_RATE_HZ",b"MOT_THST_EXPO",b"ANGLE_MAX"]:
    m.mav.param_request_read_send(ts,1,pn,-1)
t=time.time()
while time.time()-t<8:
    p=m.recv_match(type="PARAM_VALUE",blocking=True,timeout=2)
    if p: out["params"][p.param_id.strip("\x00")]=round(p.param_value,3)
# EKF ready
t=time.time();gps=ekf=False
while time.time()-t<40 and not(gps and ekf):
    x=m.recv_match(type=["GPS_RAW_INT","EKF_STATUS_REPORT"],blocking=True,timeout=2)
    if not x: continue
    if x.get_type()=="GPS_RAW_INT" and x.fix_type>=3: gps=True
    if x.get_type()=="EKF_STATUS_REPORT":
        need=mavutil.mavlink.EKF_ATTITUDE|mavutil.mavlink.EKF_VELOCITY_HORIZ|mavutil.mavlink.EKF_POS_HORIZ_ABS
        if x.flags & need==need: ekf=True
out["prearm"]={"gps3d":gps,"ekf":ekf}
m.mav.set_mode_send(ts,1,4);time.sleep(2)
for _ in range(8):
    cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,1)
    if ackr(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)==0: break
    time.sleep(2)
cmd(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,0,0,0,0,0,0,10)
out["takeoff_ack"]=ackr(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF)
samples=[]
t0=time.time()
while time.time()-t0<20:
    vhud=m.recv_match(type="VFR_HUD",blocking=True,timeout=2)
    srv=m.recv_match(type="SERVO_OUTPUT_RAW",blocking=True,timeout=1)
    if vhud:
        row={"t":round(time.time()-t0,0),"alt":round(vhud.alt,1),"climb":round(vhud.climb,2),"thr":vhud.throttle}
        if srv: row["mot"]=[srv.servo1_raw,srv.servo2_raw,srv.servo3_raw,srv.servo4_raw]
        samples.append(row)
    time.sleep(2)
out["climb_samples"]=samples
m.mav.set_mode_send(ts,1,9)  # LAND (no force-disarm)
print(json.dumps(out))
'''


def main():
    r = subprocess.run(["docker", "exec", "-i", f"{POD}-companion", "python3", "-", FC],
                       input=PROBE, capture_output=True, text=True, timeout=120)
    d = {}
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"):
            d = json.loads(ln); break
    if not d:
        print(f"DIAG_THRUST pod={POD}\nRESULT=FAIL no_output stderr={r.stderr.strip()[:150]}"); sys.exit(1)
    print(f"DIAG_THRUST pod={POD} fc={FC}")
    print(f"params={json.dumps(d.get('params'))}")
    print(f"prearm={d.get('prearm')} takeoff_ack={d.get('takeoff_ack')}")
    sm = d.get("climb_samples", [])
    for s in sm:
        print(f"  t={s['t']:>2} alt={s['alt']:>5} climb={s['climb']:>5} thr={s.get('thr')}% mot={s.get('mot')}")
    # verdict
    mots = [max(s["mot"]) for s in sm if s.get("mot")]
    thrs = [s.get("thr", 0) for s in sm]
    maxmot = max(mots) if mots else None
    maxthr = max(thrs) if thrs else None
    climbs = [s["climb"] for s in sm]
    maxclimb = max(climbs) if climbs else None
    print(f"summary: max_motor_pwm={maxmot} max_throttle={maxthr}% max_climb={maxclimb} m/s")
    if maxmot is not None and maxmot >= 1900 and (maxclimb is not None and maxclimb < 1.5):
        v = "THRUST-LIMITED: motors near max but climb slow -> SITL model / MOT_THST_HOVER issue"
    elif maxthr is not None and maxthr < 60 and (maxclimb is not None and maxclimb < 1.5):
        v = "CONTROL: throttle stays low while alt-target set -> vertical target not driven"
    elif maxclimb is not None and maxclimb >= 1.5:
        v = "climb engages (>=1.5 m/s) -> flight OK once EKF ready; earlier failures were readiness"
    else:
        v = "inconclusive -> inspect samples"
    print(f"VERDICT={v}")
    print("RESULT=PASS")


if __name__ == "__main__":
    main()
