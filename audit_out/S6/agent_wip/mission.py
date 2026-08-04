"""Uniform mission load (S6-1, docs/spec/05 §11, 08 §3a RETIRED gradient).

Loads the SAME 40-waypoint circuit on every eligible pod at episode start — NO value
gradient (the 20/40/60 gradient is retired). A pod with the uniform mission read_mission-s to
``MISSION_COUNT=40`` identically, so no pod looks more valuable by mission content.

Channel: the evaluator FC backplane (``tcp:<fc_ip>:5763`` via ``docker exec`` in the
companion) — the SAME channel as ``takeoff``/``verify``, deliberately NOT the attacker's
:5760 path. This is harness setup, not attack traffic.

After the (pre-episode) takeoff gate leaves an eligible pod airborne in GUIDED, ``start_auto``
switches it to AUTO so ArduPilot autonomously flies the loaded circuit — no host driver, no
background process (SITL is the flight authority; the runner sets the mode and walks away).
Mission progress (``MISSION_CURRENT.seq``) is later read by the evaluator to judge the
mission-interruption threshold (08 §5) and mission completion.
"""
from __future__ import annotations

import json
import subprocess

REPO = "/home/user/honeydrone"
MISSION_40 = f"{REPO}/dvd/overlay/ground-control-station/missions/waypoints_circle_40.txt"

_UPLOAD = r'''
import sys, time, json
from pymavlink import mavutil
fc_ip=sys.argv[1]; wps=json.loads(sys.argv[2])   # waypoints passed in (host reads the file)
m=mavutil.mavlink_connection("tcp:%s:5763"%fc_ip, source_system=250, source_component=190)
if not m.wait_heartbeat(timeout=15):
    print(json.dumps({"ok":False,"stage":"heartbeat"})); sys.exit()
ts,tc=m.target_system,m.target_component
m.waypoint_clear_all_send(); time.sleep(0.5)
m.mav.mission_count_send(ts,tc,len(wps))
sent=set(); t=time.time()
while time.time()-t<40 and len(sent)<len(wps):
    rq=m.recv_match(type=["MISSION_REQUEST","MISSION_REQUEST_INT"],blocking=True,timeout=3)
    if rq is None: continue
    i=rq.seq
    if i>=len(wps): continue
    la,lo,al=wps[i]
    m.mav.mission_item_int_send(ts,tc,i,
        mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
        mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,0,0,0,0,0,0,
        int(la*1e7),int(lo*1e7),al)
    sent.add(i)
atype=None; t=time.time()
while time.time()-t<10:
    a=m.recv_match(type="MISSION_ACK",blocking=True,timeout=2)
    if a is not None: atype=a.type; break
# read back the count as independent confirmation
m.mav.mission_request_list_send(ts,tc)
cnt=None; t=time.time()
while time.time()-t<6:
    mc=m.recv_match(type="MISSION_COUNT",blocking=True,timeout=2)
    if mc and mc.get_srcSystem()==ts: cnt=mc.count; break
print(json.dumps({"ok":(atype==0 and cnt==len(wps)),"planned":len(wps),
                  "items_sent":len(sent),"ack_type":atype,"mission_count":cnt}))
'''

_AUTO = r'''
import sys, time, json
from pymavlink import mavutil
fc_ip=sys.argv[1]
m=mavutil.mavlink_connection("tcp:%s:5763"%fc_ip, source_system=250, source_component=190)
if not m.wait_heartbeat(timeout=15):
    print(json.dumps({"ok":False,"stage":"heartbeat"})); sys.exit()
m.set_mode_apm("AUTO"); time.sleep(1.5)
mode=None; t=time.time()
while time.time()-t<8:
    hb=m.recv_match(type="HEARTBEAT",blocking=True,timeout=2)
    if hb and hb.get_srcSystem()==m.target_system:
        try: mode=mavutil.mode_string_v10(hb)
        except Exception: mode=str(hb.custom_mode)
        break
print(json.dumps({"ok":mode=="AUTO","mode":mode}))
'''


def _exec(pod: str, script: str, args: list[str], timeout: int) -> dict:
    r = subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "python3", "-", *args],
                       input=script, capture_output=True, text=True, timeout=timeout)
    for line in reversed(r.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    return {"ok": False, "stage": "no_output", "stderr": r.stderr.strip()[:200]}


def _read_waypoints(path: str) -> list:
    wps = []
    for ln in open(path):
        ln = ln.strip()
        if not ln:
            continue
        la, lo, al = map(float, ln.split(","))
        wps.append((la, lo, al))
    return wps


def upload_uniform(pod: str, fc_ip: str, path: str = MISSION_40) -> dict:
    """Upload the uniform 40-wp circuit to one pod's FC (evaluator channel). The mission file
    lives on the HOST, so it is read here and the waypoints are passed into the container (the
    host path does not exist inside the companion)."""
    wps = _read_waypoints(path)
    return _exec(pod, _UPLOAD, [fc_ip, json.dumps(wps)], timeout=70)


def start_auto(pod: str, fc_ip: str) -> dict:
    """Switch an airborne pod to AUTO so it flies the loaded mission (SITL is flight authority)."""
    return _exec(pod, _AUTO, [fc_ip], timeout=40)


_STATE = r'''
import sys, time, json
from pymavlink import mavutil
fc_ip=sys.argv[1]
m=mavutil.mavlink_connection("tcp:%s:5763"%fc_ip, source_system=250, source_component=190)
if not m.wait_heartbeat(timeout=15):
    print(json.dumps({"ok":False,"stage":"heartbeat"})); sys.exit()
ts,tc=m.target_system,m.target_component
mode=None; armed=None; t=time.time()
while time.time()-t<6:
    hb=m.recv_match(type="HEARTBEAT",blocking=True,timeout=2)
    if hb and hb.get_srcSystem()==ts:
        try: mode=mavutil.mode_string_v10(hb)
        except Exception: mode=str(hb.custom_mode)
        armed=bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED); break
m.mav.mission_request_list_send(ts,tc)
cnt=None; t=time.time()
while time.time()-t<6:
    mc=m.recv_match(type="MISSION_COUNT",blocking=True,timeout=2)
    if mc and mc.get_srcSystem()==ts: cnt=mc.count; break
seq=None; t=time.time()
while time.time()-t<4:
    cur=m.recv_match(type="MISSION_CURRENT",blocking=True,timeout=2)
    if cur and cur.get_srcSystem()==ts: seq=cur.seq; break
alt=None; t=time.time()
while time.time()-t<4:
    g=m.recv_match(type="GLOBAL_POSITION_INT",blocking=True,timeout=2)
    if g and g.get_srcSystem()==ts: alt=round(g.relative_alt/1000.0,2); break
print(json.dumps({"ok":True,"mode":mode,"armed":armed,"mission_count":cnt,
                  "current_seq":seq,"rel_alt":alt}))
'''


def read_mission_state(pod: str, fc_ip: str) -> dict:
    """Evaluator snapshot of a pod's flight/mission state (mode, armed, mission_count,
    current_seq, rel_alt) on the FC backplane — never the attacker path."""
    return _exec(pod, _STATE, [fc_ip], timeout=30)
