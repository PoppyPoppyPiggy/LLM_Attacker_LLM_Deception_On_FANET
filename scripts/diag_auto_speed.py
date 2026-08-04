#!/usr/bin/env python3
"""STEP 1 — AUTO effective speed vs leg length (is 0.3-0.4 m/s a tuning issue or a short-leg
artifact?). Params (identical to upstream drone.parm): WPNAV_SPEED=1000 (10 m/s), WPNAV_ACCEL=250,
WPNAV_RADIUS=200 (2 m), WPNAV_JERK=1. Hypothesis: WPNAV_RADIUS(2m) ~ short leg + low jerk => the
vehicle never reaches cruise on a 3-12 m leg.

Uploads a SINGLE NAV_WAYPOINT <leg> m north at <alt>, GUIDED takeoff (robust: arm-retry, vehicle-HB
filter, climb poll), set AUTO, and samples VFR_HUD.groundspeed + GLOBAL_POSITION_INT.vx/vy +
NAV_CONTROLLER_OUTPUT.wp_dist per second. Reports the speed time series and the sustained (cruise)
speed. Over backplane :5763. Usage: diag_auto_speed.py <fc_ip> <leg_m> <alt_m> [obs_s]
"""
import sys, json, subprocess

FC = sys.argv[1]
LEG = float(sys.argv[2]) if len(sys.argv) > 2 else 100.0
ALT = float(sys.argv[3]) if len(sys.argv) > 3 else 30.0
OBS = float(sys.argv[4]) if len(sys.argv) > 4 else 45.0

PROBE = r'''
import sys, time, json, math
from pymavlink import mavutil
fc=sys.argv[1]; leg=float(sys.argv[2]); alt=float(sys.argv[3]); obs=float(sys.argv[4])
m=mavutil.mavlink_connection("tcp:%s:5763"%fc)
def vhb(to=15):
    t=time.time()
    while time.time()-t<to:
        h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=3)
        if h and h.get_srcComponent()==1 and h.type!=mavutil.mavlink.MAV_TYPE_GCS and 1<=h.get_srcSystem()<=250: return h
hb=vhb()
if not hb: print(json.dumps({"ok":False,"stage":"heartbeat"})); sys.exit()
ts=hb.get_srcSystem(); tc=1
m.mav.request_data_stream_send(ts,tc,mavutil.mavlink.MAV_DATA_STREAM_ALL,10,1)
def cmd(c,*p):
    p=list(p)+[0]*(7-len(p)); m.mav.command_long_send(ts,tc,c,0,*p)
def ackr(c,to=5):
    t=time.time()
    while time.time()-t<to:
        a=m.recv_match(type="COMMAND_ACK",blocking=True,timeout=2)
        if a and a.command==c: return a.result
def armed():
    h=vhb(3); return bool(h.base_mode&mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED) if h else None
def gp(to=3):
    t=time.time()
    while time.time()-t<to:
        g=m.recv_match(type="GLOBAL_POSITION_INT",blocking=True,timeout=2)
        if g and g.get_srcSystem()==ts: return g
def relalt():
    g=gp(); return g.relative_alt/1000.0 if g else None
out={}
MT=mavutil.mavlink.MAV_MISSION_TYPE_MISSION
# --- upload single far waypoint on ground ---
g=gp()
if not g: print(json.dumps({"ok":False,"stage":"pos"})); sys.exit()
lat0=g.lat/1e7; lon0=g.lon/1e7
# multi-waypoint straight line north, spaced <leg> m apart (single-wp missions do not load in AUTO)
NP=5
pts=[(lat0+(leg*(i+1))/111320.0, lon0, alt) for i in range(NP)]
m.waypoint_clear_all_send(); time.sleep(0.5)
while m.recv_match(type="MISSION_ACK",blocking=True,timeout=0.5): pass
m.mav.mission_count_send(ts,tc,len(pts),MT)
sent=0; t=time.time()
while time.time()-t<12 and sent<len(pts):
    rq=m.recv_match(type=["MISSION_REQUEST","MISSION_REQUEST_INT","MISSION_ACK"],blocking=True,timeout=2)
    if not rq: continue
    if rq.get_type()=="MISSION_ACK":
        if sent>0: break
        continue
    s=rq.seq; la,lo,al=pts[s]
    m.mav.mission_item_int_send(ts,tc,s,mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
        mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,0,0,0,0,0,0,int(la*1e7),int(lo*1e7),al,MT); sent+=1
ack=m.recv_match(type="MISSION_ACK",blocking=True,timeout=5)
out["mission_uploaded"]=sent
# --- robust GUIDED takeoff ---
t=time.time(); gps=ekf=False
while time.time()-t<40 and not(gps and ekf):
    x=m.recv_match(type=["GPS_RAW_INT","EKF_STATUS_REPORT"],blocking=True,timeout=2)
    if not x: continue
    if x.get_type()=="GPS_RAW_INT" and x.fix_type>=3: gps=True
    if x.get_type()=="EKF_STATUS_REPORT":
        need=mavutil.mavlink.EKF_ATTITUDE|mavutil.mavlink.EKF_VELOCITY_HORIZ|mavutil.mavlink.EKF_POS_HORIZ_ABS
        if x.flags&need==need: ekf=True
for _ in range(10):
    m.mav.set_mode_send(ts,1,4); time.sleep(1.2)
    cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,1)
    if ackr(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)==0 and armed(): break
    time.sleep(1.5)
for _ in range(8):
    m.mav.set_mode_send(ts,1,4); time.sleep(0.8)
    if not armed():
        cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,1); ackr(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)
    cmd(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,0,0,0,0,0,0,alt)
    ackr(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF)
    t=time.time()
    while time.time()-t<10:
        a=relalt()
        if a is not None and a>=alt*0.7: break
        time.sleep(1)
    if (relalt() or 0)>=alt*0.7: break
    time.sleep(1)
out["takeoff_alt"]=round(relalt() or 0,1)
# --- AUTO + sample speed ---
m.set_mode_auto()
t=time.time(); auto=False
while time.time()-t<8:
    h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=2)
    if h and h.custom_mode==mavutil.mavlink.COPTER_MODE_AUTO: auto=True; break
out["auto"]=auto
samples=[]; seqs=set(); t0=time.time()
while time.time()-t0<obs:
    v=m.recv_match(type="VFR_HUD",blocking=True,timeout=2)
    g=gp(1)
    nc=m.recv_match(type="NAV_CONTROLLER_OUTPUT",blocking=True,timeout=1)
    mc=m.recv_match(type="MISSION_CURRENT",blocking=True,timeout=1)
    if mc: seqs.add(mc.seq)
    gs=v.groundspeed if v else None
    hv=math.hypot((g.vx or 0),(g.vy or 0))/100.0 if g else None
    samples.append({"t":round(time.time()-t0,0),"gs":round(gs,2) if gs is not None else None,
                    "vxy":round(hv,2) if hv is not None else None,
                    "wp_dist":nc.wp_dist if nc else None,"seq":mc.seq if mc else None,
                    "alt":round(g.relative_alt/1000.0,1) if g else None})
    time.sleep(1)
out["samples"]=samples; out["wp_transitions"]=len(seqs)
gsv=[s["gs"] for s in samples if s["gs"] is not None]
out["max_gs"]=round(max(gsv),2) if gsv else None
# cruise = mean of the top third of samples (sustained speed, not the accel ramp)
if gsv:
    top=sorted(gsv)[max(0,len(gsv)*2//3):]
    out["cruise_gs"]=round(sum(top)/len(top),2)
out["ok"]=True
m.mav.set_mode_send(ts,mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,mavutil.mavlink.COPTER_MODE_RTL)
print(json.dumps(out))
'''


def main():
    r = subprocess.run(["docker", "exec", "-i", "md1-companion", "python3", "-", FC,
                        str(LEG), str(ALT), str(OBS)],
                       input=PROBE, capture_output=True, text=True, timeout=OBS + 120)
    d = {}
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"):
            d = json.loads(ln); break
    if not d:
        print(f"DIAG_AUTO_SPEED\nRESULT=FAIL no_output stderr={r.stderr.strip()[:200]}"); sys.exit(1)
    print(f"DIAG_AUTO_SPEED fc={FC} leg={LEG} alt={ALT}")
    print(f"mission_uploaded={d.get('mission_uploaded')} takeoff_alt={d.get('takeoff_alt')} auto={d.get('auto')}")
    for s in d.get("samples", []):
        print(f"  t={s['t']:>2} gs={s.get('gs')} wp_dist={s.get('wp_dist')} seq={s.get('seq')} alt={s.get('alt')}")
    print(f"wp_transitions={d.get('wp_transitions')} max_gs={d.get('max_gs')} cruise_gs={d.get('cruise_gs')} m/s")
    print("RESULT=PASS" if d.get("ok") else "RESULT=FAIL")


if __name__ == "__main__":
    main()
