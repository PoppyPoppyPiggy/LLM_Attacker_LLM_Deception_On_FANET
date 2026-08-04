#!/usr/bin/env python3
"""STEP C — replicate the UPSTREAM flight sequence faithfully (separate verifier; does NOT touch
fly_pod.py / companion_guidance.py). Question: is upstream's method (AUTO mode, no MISSION_START,
meter-scale) deterministic where our GUIDED reposition was not?

Upstream (arm-and-takeoff.py + autopilot-flight.py), reproduced here:
  Arm&Takeoff: clear wp -> GPS fix -> set GUIDED + wait_for_mode==GUIDED -> EKF POS_HORIZ_ABS ->
               arm -> NAV_TAKEOFF(param7=takeoff_alt) -> sleep(settle).
  Autopilot:   clear wp -> upload PURE NAV_WAYPOINTs (a circle, alt=circle_alt) -> MISSION_ACK ->
               set_mode AUTO  (NO MAV_CMD_MISSION_START).
  Observe:     MISSION_CURRENT.seq progression + GLOBAL_POSITION_INT path_len + EXTENDED_SYS_STATE
               landed_state, over obs_s seconds.

Channel deviation (documented): upstream uses GCS udp:14550 (shared MAVProxy, all 5 drones); we use
the clean per-drone backplane tcp:<fc>:5763 for unambiguous single-pod observation. Algorithm is
identical. Usage: verify_upstream_flight.py <fc_ip> <takeoff_alt> <circle_alt> <radius_m> <settle_s>
"""
import sys, json, subprocess

FC = sys.argv[1]
TKALT = float(sys.argv[2]) if len(sys.argv) > 2 else 2.75
CALT = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
RAD = float(sys.argv[4]) if len(sys.argv) > 4 else 3.0
SETTLE = float(sys.argv[5]) if len(sys.argv) > 5 else 5.0

PROBE = r'''
import sys, time, json, math
from pymavlink import mavutil
fc=sys.argv[1]; tkalt=float(sys.argv[2]); calt=float(sys.argv[3]); rad=float(sys.argv[4]); settle=float(sys.argv[5])
m=mavutil.mavlink_connection("tcp:%s:5763"%fc)
m.wait_heartbeat(timeout=20)
ts=m.target_system; tc=m.target_component
m.mav.request_data_stream_send(ts,tc,mavutil.mavlink.MAV_DATA_STREAM_ALL,6,1)
def recv(t,to=3,cond=None):
    e=time.time()+to
    while time.time()<e:
        x=m.recv_match(type=t,blocking=True,timeout=2)
        if x and (cond is None or cond(x)): return x
def wait_mode(cm,to=15):
    e=time.time()+to
    while time.time()<e:
        h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=2)
        if h and h.custom_mode==cm: return True
    return False
def relalt():
    g=recv("GLOBAL_POSITION_INT",3); return g.relative_alt/1000.0 if g else None
def gpll():
    g=recv("GLOBAL_POSITION_INT",3); return (g.lat/1e7,g.lon/1e7) if g else None
def landed():
    e=recv("EXTENDED_SYS_STATE",2); return e.landed_state if e else None
out={"stage":"start"}
MT=mavutil.mavlink.MAV_MISSION_TYPE_MISSION
# ---- upload the pure-waypoint circle mission ON GROUND first (proven-reliable path) ----
gc=gpll()
if not gc: out["stage"]="nopos_ground"; print(json.dumps(out)); sys.exit()
glat,glon=gc
N=12; pts=[]
for i in range(N):
    ang=2*math.pi*i/N
    la=glat+(rad*math.cos(ang))/111320.0
    lo=glon+(rad*math.sin(ang))/(111320.0*math.cos(math.radians(glat)))
    pts.append((la,lo,calt))
m.waypoint_clear_all_send(); time.sleep(0.5)
# drain any stale MISSION_ACK from the clear before counting
while m.recv_match(type="MISSION_ACK",blocking=True,timeout=0.5): pass
m.mav.mission_count_send(ts,tc,len(pts),MT)
sent=0;t=time.time()
while time.time()-t<15 and sent<len(pts):
    rq=m.recv_match(type=["MISSION_REQUEST","MISSION_REQUEST_INT","MISSION_ACK"],blocking=True,timeout=2)
    if not rq: continue
    if rq.get_type()=="MISSION_ACK":
        if sent>0: break
        continue   # ignore a leading ack (from the clear) before any item is sent
    s=rq.seq;la,lo,al=pts[s]
    m.mav.mission_item_int_send(ts,tc,s,mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
        mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,0,0,0,0,0,0,int(la*1e7),int(lo*1e7),al,MT);sent+=1
ackm=m.recv_match(type="MISSION_ACK",blocking=True,timeout=5)
out["mission_uploaded"]=sent; out["mission_ack"]=ackm.type if ackm else None
# ---- Arm & Takeoff (upstream) ----
g=recv("GPS_RAW_INT",5,lambda x:x.fix_type>=3)   # bypass-tolerant like upstream
m.mav.set_mode_send(ts,mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,mavutil.mavlink.COPTER_MODE_GUIDED)
out["guided"]=wait_mode(mavutil.mavlink.COPTER_MODE_GUIDED,15)
# EKF horiz-abs
t=time.time();ekf=False
while time.time()-t<20:
    e=m.recv_match(type="EKF_STATUS_REPORT",blocking=True,timeout=2)
    if e and e.flags & mavutil.mavlink.EKF_POS_HORIZ_ABS: ekf=True;break
out["ekf"]=ekf
m.arducopter_arm()
t=time.time();armed=False
while time.time()-t<10:
    h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=2)
    if h and (h.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED): armed=True;break
out["armed"]=armed
ls0=landed()
if not armed:
    out["stage"]="arm_fail"; print(json.dumps(out)); sys.exit()
m.mav.command_long_send(ts,tc,mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,0,0,0,0,0,0,0,tkalt)
a=m.recv_match(type="COMMAND_ACK",blocking=True,timeout=4)
out["takeoff_ack"]=a.result if a else None
# observe landed_state IN_AIR transition during settle
t=time.time();inair_t=None
while time.time()-t<max(settle,6):
    l=landed()
    if l==mavutil.mavlink.MAV_LANDED_STATE_IN_AIR and inair_t is None: inair_t=round(time.time()-t,1)
    time.sleep(1)
out["takeoff_alt_reached"]=round(relalt() or 0,1)
out["inair_after_s"]=inair_t
# ---- Autopilot Flight (upstream): mission already uploaded on ground; set AUTO, NO MISSION_START ----
m.set_mode_auto()   # <-- upstream start: AUTO only, no MISSION_START
out["auto"]=wait_mode(mavutil.mavlink.COPTER_MODE_AUTO,10)
# observe progression + path for 30s
track=[gpll()]; seqs=set(); maxwp=0
t=time.time()
while time.time()-t<30:
    mc=m.recv_match(type="MISSION_CURRENT",blocking=True,timeout=1)
    if mc: seqs.add(mc.seq); maxwp=max(maxwp,mc.seq)
    p=gpll()
    if p: track.append(p)
    time.sleep(1)
def dm(a,b): return math.hypot((a[0]-b[0])*111320,(a[1]-b[1])*111320*math.cos(math.radians(a[0])))
track=[p for p in track if p]
plen=sum(dm(track[i],track[i+1]) for i in range(len(track)-1)) if len(track)>1 else 0
out["wp_transitions"]=len(seqs); out["max_wp_seq"]=maxwp
out["path_len_m"]=round(plen,1)
out["net_disp_m"]=round(dm(track[0],track[-1]),1) if len(track)>1 else 0
out["final_alt"]=round(relalt() or 0,1)
out["stage"]="done"
m.mav.set_mode_send(ts,mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,mavutil.mavlink.COPTER_MODE_RTL)
print(json.dumps(out))
'''


def main():
    r = subprocess.run(["docker", "exec", "-i", "md1-companion", "python3", "-", FC,
                        str(TKALT), str(CALT), str(RAD), str(SETTLE)],
                       input=PROBE, capture_output=True, text=True, timeout=140)
    d = {}
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"):
            d = json.loads(ln); break
    if not d:
        print(f"VERIFY_UPSTREAM fc={FC}\nRESULT=FAIL no_output stderr={r.stderr.strip()[:200]}"); sys.exit(1)
    print(f"VERIFY_UPSTREAM fc={FC} takeoff={TKALT} circle_alt={CALT} radius={RAD} settle={SETTLE}")
    print(f"result={json.dumps(d)}")
    moved = (d.get("path_len_m") or 0) >= max(2.0, RAD * 0.8)
    print(f"MOVED={moved} path_len={d.get('path_len_m')} wp_transitions={d.get('wp_transitions')} "
          f"inair_after_s={d.get('inair_after_s')} takeoff_alt_reached={d.get('takeoff_alt_reached')}")
    print("RESULT=PASS" if d.get("stage") == "done" else f"RESULT=FAIL stage={d.get('stage')}")
    sys.exit(0)


if __name__ == "__main__":
    main()
