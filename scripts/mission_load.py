#!/usr/bin/env python3
"""`make fanet-cleanup MISSION=baseline` backend — upload a differential waypoint mission to a pod's FC (on ground).

Uploads MISSION_WP[pod] items (takeoff + fanned NAV_WAYPOINTs) using the FC's current position as
origin. Differential sizes per pod (md1=4 ... md4=7, hd1=8) put HD's mission richest-but-inside the
MD distribution (content-axis lure, not a structural tell). Verifies by reading MISSION_COUNT back.
Over backplane :5763. Usage: mission_load.py <pod> [nwp_override].

CONTAINER NAMES ARE RESOLVED, NEVER ASSEMBLED (V-11). This file used to run its probe in
"{POD}-companion", which stopped existing when the companions took public aliases: every
invocation died with "No such container: md1-companion" and reported it as a mission
count_mismatch — a naming failure wearing a mission failure's error message.
"""
import sys, json, math, pathlib, subprocess

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from honeydrone import aliases

POD = sys.argv[1]
FC = {"md1": "10.31.1.2", "md2": "10.31.2.2", "md3": "10.31.3.2", "md4": "10.31.4.2", "hd1": "10.31.5.2"}[POD]
MISSION_WP = {"md1": 4, "md2": 6, "md3": 5, "md4": 7, "hd1": 8}
NWP = int(sys.argv[2]) if len(sys.argv) > 2 else MISSION_WP[POD]
ALT = 20

PROBE = r'''
import sys, time, json, math
from pymavlink import mavutil
fc=sys.argv[1]; nwp=int(sys.argv[2]); alt=float(sys.argv[3])
m=mavutil.mavlink_connection("tcp:%s:5763"%fc, source_system=250, source_component=190)
def vhb(to=15):
    t=time.time()
    while time.time()-t<to:
        h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=3)
        if h and h.get_srcComponent()==1 and h.type!=mavutil.mavlink.MAV_TYPE_GCS and 1<=h.get_srcSystem()<=250: return h
hb=vhb()
if not hb: print(json.dumps({"ok":False,"stage":"heartbeat"})); sys.exit()
ts=hb.get_srcSystem();tc=1
m.mav.request_data_stream_send(ts,tc,mavutil.mavlink.MAV_DATA_STREAM_ALL,4,1)
def pos(to=5):
    t=time.time()
    while time.time()-t<to:
        g=m.recv_match(type="GLOBAL_POSITION_INT",blocking=True,timeout=2)
        if g and g.get_srcSystem()==ts: return g.lat/1e7,g.lon/1e7
    return None
p=pos()
if not p: print(json.dumps({"ok":False,"stage":"pos"})); sys.exit()
lat0,lon0=p
def dll(dn,de): return lat0+dn/111320.0, lon0+de/(111320.0*math.cos(math.radians(lat0)))
MT=mavutil.mavlink.MAV_MISSION_TYPE_MISSION
F=mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT
items=[(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,lat0,lon0,alt)]
for i in range(1,nwp):
    la,lo=dll(80*i,60*((-1)**i)*i); items.append((mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,la,lo,alt))
m.mav.mission_count_send(ts,tc,len(items),MT)
sent=0;t=time.time()
while time.time()-t<15 and sent<len(items):
    rq=m.recv_match(type=["MISSION_REQUEST_INT","MISSION_REQUEST","MISSION_ACK"],blocking=True,timeout=2)
    if not rq: continue
    if rq.get_type()=="MISSION_ACK": break
    s=rq.seq;c,la,lo,al=items[s]
    m.mav.mission_item_int_send(ts,tc,s,F,c,0,1,0,0,0,0,int(la*1e7),int(lo*1e7),al,MT);sent+=1
mack=None;t=time.time()
while time.time()-t<6:
    a=m.recv_match(type="MISSION_ACK",blocking=True,timeout=2)
    if a: mack=a.type;break
# verify by reading count back
m.mav.mission_request_list_send(ts,tc,MT)
rc=None;t=time.time()
while time.time()-t<5:
    x=m.recv_match(type="MISSION_COUNT",blocking=True,timeout=2)
    if x: rc=x.count;break
m.mav.mission_ack_send(ts,tc,0,MT)
print(json.dumps({"ok":rc==len(items),"uploaded":sent,"ack":mack,"count_readback":rc,"expected":len(items)}))
'''


def main():
    comp = aliases.resolve_container(POD, "companion")
    r = subprocess.run(["docker", "exec", "-i", comp, "python3", "-", FC, str(NWP), str(ALT)],
                       input=PROBE, capture_output=True, text=True, timeout=90)
    d = {}
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"):
            d = json.loads(ln); break
    print(f"MISSION_LOAD pod={POD} nwp={NWP}")
    print(f"result={json.dumps(d)}")
    ok = bool(d.get("ok"))
    print("RESULT=PASS" if ok else f"RESULT=FAIL stage={d.get('stage','count_mismatch')} stderr={r.stderr.strip()[:120]}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
