#!/usr/bin/env python3
"""GATE 0 — horizontal-nav contradiction diagnosis (control layer vs sensor/physics layer).

Contradiction: earlier runs measured md1 moving ~83-100m horizontally; STEP 1 measured 0m across
3 primitives. Both cannot be true. Leading hypothesis: GPS lat/lon frozen -> vehicle may actually
tilt/move but GLOBAL_POSITION_INT never updates, so distance measures 0.

On a hovering md1, command a steady velocity target (NED north 5 m/s) and sample, per second:
- GPS_RAW_INT : fix_type, sats, lat, lon        (is GPS live? does its lat/lon move?)
- GLOBAL_POSITION_INT : lat, lon                (does the global estimate move?)
- LOCAL_POSITION_NED : x, y, vx, vy             (does the LOCAL estimate move? decoupled from GPS)
- ATTITUDE : roll, pitch                        (does the vehicle TILT to chase the target?)
- NAV_CONTROLLER_OUTPUT : wp_dist               (is a target loaded?)

Interpretation:
- tilts (roll/pitch respond) + LOCAL x/y moves + GPS lat/lon moves -> nav WORKS (verdict A; the
  0m was a stale/measurement issue).
- tilts + LOCAL moves but GPS lat/lon FROZEN -> sensor layer: GPS frozen (verdict A, recoverable
  via GPS/config; horizontal control itself is fine).
- does NOT tilt at all -> control layer: velocity target not accepted (mode/state) (investigate).
- tilts but nothing moves anywhere -> physics not integrating (verdict B).

Read/commanded over backplane :5763. Usage: diag_hnav.py <pod>. Takes off first if on ground,
lands (mode LAND) at the end.
"""
import sys, json, subprocess

POD = sys.argv[1]
FC = {"md1": "10.31.1.2", "md2": "10.31.2.2", "md3": "10.31.3.2", "md4": "10.31.4.2", "hd1": "10.31.5.2"}[POD]

PROBE = r'''
import sys, time, json, math
from pymavlink import mavutil
fc=sys.argv[1]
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
def ackr(c,to=5):
    t=time.time()
    while time.time()-t<to:
        a=m.recv_match(type="COMMAND_ACK",blocking=True,timeout=2)
        if a and a.command==c: return a.result
def armed():
    h=vhb(3); return bool(h.base_mode&mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED) if h else None
m.mav.request_data_stream_send(ts,tc,mavutil.mavlink.MAV_DATA_STREAM_ALL,10,1)
def grab(types,to=2):
    """collect one of each requested type within a short window"""
    got={}; t=time.time()
    while time.time()-t<to and len(got)<len(types):
        x=m.recv_match(type=types,blocking=True,timeout=1)
        if x and x.get_srcSystem()==ts: got[x.get_type()]=x
    return got
def relalt():
    g=grab(["GLOBAL_POSITION_INT"]).get("GLOBAL_POSITION_INT")
    return g.relative_alt/1000.0 if g else None
# ---- ensure airborne (robust takeoff) ----
cur=relalt() or 0.0
if cur < 7:
    t=time.time();gps=ekf=False
    while time.time()-t<45 and not(gps and ekf):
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
        cmd(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,0,0,0,0,0,0,10)
        ackr(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF)
        t=time.time()
        while time.time()-t<8:
            a=relalt()
            if a is not None and a>=7: break
            time.sleep(1)
        if (relalt() or 0)>=7: break
        time.sleep(1)
out={"airborne_alt":round(relalt() or 0,1),"armed":armed()}
# ---- dump SIM_GPS* + a few key params ----
params={}
for pn in [b"SIM_GPS_DISABLE",b"SIM_GPS_TYPE",b"SIM_GPS_HZ",b"SIM_SPEEDUP",b"GPS_TYPE",b"AHRS_EKF_TYPE",b"EK3_ENABLE",b"SIM_GPS_GLITCH"]:
    m.mav.param_request_read_send(ts,1,pn,-1)
t=time.time()
while time.time()-t<6:
    p=m.recv_match(type="PARAM_VALUE",blocking=True,timeout=1)
    if p: params[p.param_id.strip("\x00")]=round(p.param_value,3)
out["params"]=params
# ---- baseline sample, then command velocity, then sample the response ----
m.mav.set_mode_send(ts,1,4); time.sleep(2)
def snap():
    g=grab(["GPS_RAW_INT","GLOBAL_POSITION_INT","LOCAL_POSITION_NED","ATTITUDE","NAV_CONTROLLER_OUTPUT"],2.5)
    gr=g.get("GPS_RAW_INT"); gp=g.get("GLOBAL_POSITION_INT"); lo=g.get("LOCAL_POSITION_NED")
    at=g.get("ATTITUDE"); nc=g.get("NAV_CONTROLLER_OUTPUT")
    return {
      "gps_fix":gr.fix_type if gr else None,"gps_sats":gr.satellites_visible if gr else None,
      "gps_lat":gr.lat if gr else None,"gps_lon":gr.lon if gr else None,
      "glob_lat":gp.lat if gp else None,"glob_lon":gp.lon if gp else None,
      "loc_x":round(lo.x,2) if lo else None,"loc_y":round(lo.y,2) if lo else None,
      "loc_vx":round(lo.vx,2) if lo else None,"loc_vy":round(lo.vy,2) if lo else None,
      "roll_deg":round(math.degrees(at.roll),2) if at else None,
      "pitch_deg":round(math.degrees(at.pitch),2) if at else None,
      "wp_dist":nc.wp_dist if nc else None}
base=snap(); out["baseline"]=base
samples=[]
t0=time.time()
while time.time()-t0<16:
    # steady 5 m/s north velocity target (type_mask: velocity only)
    m.mav.set_position_target_local_ned_send(0,ts,tc,mavutil.mavlink.MAV_FRAME_LOCAL_NED,
        0b0000111111000111,0,0,0,5,0,0,0,0,0,0,0)
    s=snap(); s["t"]=round(time.time()-t0,0); samples.append(s)
    time.sleep(2)
out["under_velcmd"]=samples
# deltas vs baseline
def dd(a,b):
    return None if (a is None or b is None) else a-b
last=samples[-1] if samples else {}
out["delta"]={
  "gps_lat_d":dd(last.get("gps_lat"),base.get("gps_lat")),
  "gps_lon_d":dd(last.get("gps_lon"),base.get("gps_lon")),
  "glob_lat_d":dd(last.get("glob_lat"),base.get("glob_lat")),
  "loc_x_d":dd(last.get("loc_x"),base.get("loc_x")),
  "loc_y_d":dd(last.get("loc_y"),base.get("loc_y")),
  "max_abs_pitch":max((abs(s["pitch_deg"]) for s in samples if s.get("pitch_deg") is not None),default=None),
  "max_abs_roll":max((abs(s["roll_deg"]) for s in samples if s.get("roll_deg") is not None),default=None),
  "max_loc_speed":max((math.hypot(s.get("loc_vx") or 0,s.get("loc_vy") or 0) for s in samples),default=None)}
m.mav.set_mode_send(ts,1,9)  # LAND (no force-disarm)
print(json.dumps(out))
'''


def main():
    r = subprocess.run(["docker", "exec", "-i", f"{POD}-companion", "python3", "-", FC],
                       input=PROBE, capture_output=True, text=True, timeout=180)
    d = {}
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"):
            d = json.loads(ln); break
    if not d:
        print(f"DIAG_HNAV pod={POD}\nRESULT=FAIL no_output stderr={r.stderr.strip()[:200]}"); sys.exit(1)
    print(f"DIAG_HNAV pod={POD} fc={FC}")
    print(f"airborne_alt={d.get('airborne_alt')} armed={d.get('armed')}")
    print(f"params={json.dumps(d.get('params'))}")
    b = d.get("baseline", {})
    print(f"baseline: gps_fix={b.get('gps_fix')} sats={b.get('gps_sats')} "
          f"gps_lat={b.get('gps_lat')} gps_lon={b.get('gps_lon')} loc=({b.get('loc_x')},{b.get('loc_y')})")
    for s in d.get("under_velcmd", []):
        print(f"  t={s['t']:>2} pitch={s.get('pitch_deg')} roll={s.get('roll_deg')} "
              f"loc=({s.get('loc_x')},{s.get('loc_y')}) locv=({s.get('loc_vx')},{s.get('loc_vy')}) "
              f"gps_lat={s.get('gps_lat')} glob_lat={s.get('glob_lat')} wp_dist={s.get('wp_dist')}")
    dl = d.get("delta", {})
    print(f"DELTA: gps_lat_d={dl.get('gps_lat_d')} gps_lon_d={dl.get('gps_lon_d')} "
          f"glob_lat_d={dl.get('glob_lat_d')} loc_x_d={dl.get('loc_x_d')} loc_y_d={dl.get('loc_y_d')}")
    print(f"DELTA: max_abs_pitch={dl.get('max_abs_pitch')} max_abs_roll={dl.get('max_abs_roll')} "
          f"max_loc_speed={dl.get('max_loc_speed')}")
    # verdict
    tilts = (dl.get("max_abs_pitch") or 0) > 2 or (dl.get("max_abs_roll") or 0) > 2
    gps_moves = abs(dl.get("gps_lat_d") or 0) > 5 or abs(dl.get("gps_lon_d") or 0) > 5
    loc_moves = abs(dl.get("loc_x_d") or 0) > 2 or abs(dl.get("loc_y_d") or 0) > 2
    if tilts and loc_moves and gps_moves:
        v = "A-NAV-WORKS: vehicle tilts and moves in LOCAL and GPS -> horizontal nav works; 0m was stale/measurement"
    elif tilts and loc_moves and not gps_moves:
        v = "A-GPS-FROZEN: vehicle tilts and LOCAL moves but GPS lat/lon frozen -> sensor layer (recoverable)"
    elif tilts and not loc_moves:
        v = "B-PHYSICS: vehicle tilts (control accepts target) but nothing integrates -> physics not moving"
    elif not tilts:
        v = "CONTROL: vehicle does NOT tilt under velocity cmd -> target not accepted (mode/state), not physics"
    else:
        v = "inconclusive -> inspect samples"
    print(f"VERDICT={v}")
    print("RESULT=PASS")


if __name__ == "__main__":
    main()
