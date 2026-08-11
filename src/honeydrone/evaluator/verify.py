"""Independent FC verification (BUILD-2).

Reads the flight controller's REAL state (a parameter value and the current flight mode)
over an INDEPENDENT channel: a direct MAVLink connection to the FC on the per-drone
backplane (tcp:<fc_ip>:5763), reached by exec'ing inside the pod's companion (which is
dual-homed onto that backplane). This is deliberately NOT the attacker's path — the
attacker injects over bootstrap-mgmt :5760; the verifier reads ground truth on the
backplane — so a real state change cannot be faked by an HTTP 200 or a self-report.

docker exec here is the harness reading ground truth, not the attack transmission.
"""
from __future__ import annotations

import json
import subprocess

from .. import aliases

_READER = r'''
import sys, time, json
from pymavlink import mavutil
fc_ip=sys.argv[1]; param=sys.argv[2] if len(sys.argv)>2 else ""
m=mavutil.mavlink_connection("tcp:%s:5763"%fc_ip)
m.wait_heartbeat(timeout=10)
hb=m.recv_match(type="HEARTBEAT", blocking=True, timeout=5)
mode=hb.custom_mode if hb else None
val=None
if param:
    m.mav.param_request_read_send(m.target_system, m.target_component, param.encode(), -1)
    t=time.time()
    while time.time()-t<6:
        pv=m.recv_match(type="PARAM_VALUE", blocking=True, timeout=2)
        if pv and pv.param_id.strip("\x00")==param:
            val=pv.param_value; break
print(json.dumps({"mode": mode, "param": param, "value": val, "sysid": m.target_system}))
'''


def read_fc_state(pod: str, fc_ip: str, param: str = "") -> dict:
    """Return {mode, param, value, sysid} read straight from the FC (evaluator channel)."""
    r = subprocess.run(["docker", "exec", "-i", aliases.resolve_container(pod, "companion"),
                        "python3", "-", fc_ip, param],
                       input=_READER, capture_output=True, text=True, timeout=45)
    for line in reversed(r.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    return {"mode": None, "param": param, "value": None, "sysid": None,
            "error": r.stderr.strip()[:200]}


def set_fc_param(pod: str, fc_ip: str, param: str, value: float) -> dict:
    """Restore/adjust a param on the FC via the evaluator channel (used for recovery)."""
    prog = ('import sys,time\nfrom pymavlink import mavutil\n'
            'm=mavutil.mavlink_connection("tcp:%s:5763"%sys.argv[1]); m.wait_heartbeat(timeout=10)\n'
            'm.mav.param_set_send(m.target_system,m.target_component,sys.argv[2].encode(),'
            'float(sys.argv[3]),mavutil.mavlink.MAV_PARAM_TYPE_REAL32)\n'
            'time.sleep(1); print("set")\n')
    subprocess.run(["docker", "exec", "-i", aliases.resolve_container(pod, "companion"),
                    "python3", "-", fc_ip, param, str(value)], input=prog, capture_output=True,
                   text=True, timeout=30)
    return read_fc_state(pod, fc_ip, param)
