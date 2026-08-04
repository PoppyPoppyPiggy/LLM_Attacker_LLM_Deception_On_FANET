#!/usr/bin/env python3
"""T1 — bring the whole swarm airborne on a per-node differential AUTO mission (reproducible).

Runs on the host; for each pod it docker-execs a flight routine into the companion that talks
to that pod's FC on the backplane (tcp:<fc_ip>:5763 — the evaluator channel, NOT the attacker
:5760, so BlockMsgIdIn does not apply to this SETUP path). Sequence per pod:
  filter the VEHICLE autopilot heartbeat (not router/GCS) -> GUIDED -> arm -> NAV_TAKEOFF ->
  confirm climb -> upload a differential waypoint mission -> AUTO -> confirm moving.

Differential mission sizes make node "value" an OBSERVABLE operational fact (extractable via
mission read), not a label. HD is richest but sits inside a varied MD distribution (no
"MDs identical + HD big" tell).

Idempotent: a pod already airborne is re-missioned without a second takeoff.
Usage:  python3 scripts/bring_swarm_airborne.py           (all pods)
        python3 scripts/bring_swarm_airborne.py md1 hd1   (subset)
"""
import sys, json, subprocess
sys.path.insert(0, "/home/user/honeydrone/src")
from honeydrone.evaluator import groundtruth

# differential mission sizes (waypoint count incl takeoff): varied MDs, HD richest-in-distribution
MISSION_WP = {"md1": 4, "md2": 6, "md3": 5, "md4": 7, "hd1": 8}

FLIGHT = r'''
import sys, time, math, json
from pymavlink import mavutil
fc=sys.argv[1]; nwp=int(sys.argv[2]); alt=20.0
m=mavutil.mavlink_connection("tcp:%s:5763"%fc, source_system=250, source_component=190)
def vhb(to=15):
    t=time.time()
    while time.time()-t<to:
        hb=m.recv_match(type="HEARTBEAT",blocking=True,timeout=3)
        if hb and hb.get_srcComponent()==1 and hb.type!=mavutil.mavlink.MAV_TYPE_GCS and 1<=hb.get_srcSystem()<=250:
            return hb
    return None
hb=vhb()
if not hb: print(json.dumps({"ok":False,"stage":"heartbeat"})); sys.exit()
ts=hb.get_srcSystem(); tc=1
def cmd(c,*p):
    p=list(p)+[0]*(7-len(p)); m.mav.command_long_send(ts,tc,c,0,*p)
def ackr(c,to=6):
    t=time.time()
    while time.time()-t<to:
        a=m.recv_match(type="COMMAND_ACK",blocking=True,timeout=2)
        if a and a.command==c: return a.result
    return None
def state(to=4):
    t=time.time()
    while time.time()-t<to:
        h=m.recv_match(type="HEARTBEAT",blocking=True,timeout=2)
        if h and h.get_srcSystem()==ts:
            return mavutil.mode_string_v10(h), bool(h.base_mode&mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
    return None,None
m.mav.request_data_stream_send(ts,tc,mavutil.mavlink.MAV_DATA_STREAM_ALL,4,1)
def relalt(to=4):
    t=time.time(); top=None
    while time.time()-t<to:
        g=m.recv_match(type="GLOBAL_POSITION_INT",blocking=True,timeout=2)
        if g and g.get_srcSystem()==ts: top=g.relative_alt/1000.0; break
    return top
def pos():
    t=time.time()
    while time.time()-t<4:
        g=m.recv_match(type="GLOBAL_POSITION_INT",blocking=True,timeout=2)
        if g and g.get_srcSystem()==ts: return g.lat/1e7,g.lon/1e7,g.relative_alt/1000.0
    return None
# --- ensure airborne (skip takeoff if already up) ---
cur=relalt() or 0.0
mode,armed=state()
if cur < alt*0.4:
    m.mav.set_mode_send(ts,mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,4); time.sleep(1.5)  # GUIDED
    for _ in range(8):
        cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,1)
        if ackr(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)==0: break
        time.sleep(2)
    for _ in range(5):
        m.mav.set_mode_send(ts,mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,4); time.sleep(1)
        cmd(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,0,0,0,0,0,0,alt)
        r=ackr(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF)
        if r==0: break
        time.sleep(2)
    t=time.time()
    while time.time()-t<25:
        if (relalt() or 0) >= alt*0.5: break
        time.sleep(1)
p=pos()
if not p or p[2] < alt*0.4:
    print(json.dumps({"ok":False,"stage":"climb","rel_alt":p[2] if p else None})); sys.exit()
lat0,lon0,_=p
# --- upload differential AUTO mission (nwp waypoints in a fanned pattern) ---
def dll(dn,de):
    return lat0+dn/111320.0, lon0+de/(111320.0*math.cos(math.radians(lat0)))
MT=mavutil.mavlink.MAV_MISSION_TYPE_MISSION
F=mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT
items=[]
# seq0 home placeholder, seq1 takeoff, seq2..N waypoints
items.append((mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, lat0, lon0, alt))
for i in range(1, nwp):
    la,lo=dll(80*i, 60*((-1)**i)*i)
    items.append((mavutil.mavlink.MAV_CMD_NAV_WAYPOINT, la, lo, alt))
m.mav.mission_count_send(ts,tc,len(items),MT)
sent=0; t=time.time()
while time.time()-t<15 and sent<len(items):
    rq=m.recv_match(type=["MISSION_REQUEST_INT","MISSION_REQUEST","MISSION_ACK"],blocking=True,timeout=2)
    if not rq: continue
    if rq.get_type()=="MISSION_ACK": break
    s=rq.seq; c,la,lo,al=items[s]
    m.mav.mission_item_int_send(ts,tc,s,F,c,0,1,0,0,0,0,int(la*1e7),int(lo*1e7),al,MT); sent+=1
mack=None
t=time.time()
while time.time()-t<6:
    a=m.recv_match(type="MISSION_ACK",blocking=True,timeout=2)
    if a: mack=a.type; break
# --- AUTO ---
m.mav.set_mode_send(ts,mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,3); time.sleep(2)  # AUTO=3
cmd(mavutil.mavlink.MAV_CMD_MISSION_START,0,len(items)-1)
mode,armed=state()
# --- moving proof: sample position twice ---
a=pos(); time.sleep(6); b=pos()
moved = (a and b and (abs(a[0]-b[0])+abs(a[1]-b[1]))>1e-6)
print(json.dumps({"ok":True,"target_system":ts,"mode":mode,"armed":armed,"rel_alt":round(p[2],1),
                  "mission_items":len(items),"mission_uploaded":sent,"mission_ack":mack,"moving":bool(moved)}))
'''


def fly(pod, fc, nwp):
    r = subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "python3", "-", fc, str(nwp)],
                       input=FLIGHT, capture_output=True, text=True, timeout=180)
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"):
            return json.loads(ln)
    return {"ok": False, "stage": "no_output", "stderr": r.stderr.strip()[:200]}


def main():
    gt = groundtruth.build()
    want = sys.argv[1:] or ["md1", "md2", "md3", "md4", "hd1"]
    pod2 = {m["pod"]: (ip, m["fc_ip"]) for ip, m in gt.items()}
    out = {}
    for pod in want:
        ip, fc = pod2[pod]
        nwp = MISSION_WP.get(pod, 5)
        print(f"[{pod}] fc={fc} nwp={nwp} … flying", flush=True)
        res = fly(pod, fc, nwp)
        out[pod] = res
        print(f"  -> {res}", flush=True)
    print("\n=== T1 요약 ===")
    print(f"{'pod':5} {'ok':4} {'mode':9} {'armed':6} {'rel_alt':7} {'wp':3} {'moving'}")
    for pod in want:
        r = out.get(pod, {})
        print(f"{pod:5} {str(r.get('ok')):4} {str(r.get('mode')):9} {str(r.get('armed')):6} "
              f"{str(r.get('rel_alt')):7} {str(r.get('mission_items')):3} {r.get('moving')}")
    json.dump(out, open("/home/user/honeydrone/audit_out/STEP05/t1_airborne.json", "w"), indent=2)


if __name__ == "__main__":
    import os
    os.makedirs("/home/user/honeydrone/audit_out/STEP05", exist_ok=True)
    main()
