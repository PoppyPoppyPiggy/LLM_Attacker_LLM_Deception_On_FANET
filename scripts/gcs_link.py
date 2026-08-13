#!/usr/bin/env python3
"""A-22 (E) — the trusted ground-station control link, queried through the running hub.

WHY THE COMPANIONS DIAL OUT
The obvious design — the ground station opens a TCP connection to each companion — needs a
listening port on every companion, and a port that exists on the drones is a port the attacker
can scan. hd1 was identifiable by exactly that once (`[22,554,3000,5760,5761]` against the
mission drones' `[22,554,3000,5760]`). So the direction is reversed: each companion's
mavlink-router DIALS OUT to the ground station (`-p <gcs>:14551`, the same flag on all five).
The attacker's port scan is unchanged, and the link never touches :5760, which is where the
deception plane lives.

WHO OWNS THE PORT — AND WHY IT IS NOT THIS FILE
`scripts/gcs_trusted_hub.py` accepts those five connections and stays up for the whole
experiment. This module used to bind :14551 as well and wait for the routers itself, which
worked only while no hub was running: with the hub up, FANET-F1 accepted nothing and reported
"no trusted link accepted for this aircraft" for all five aircraft on a completely healthy
swarm. One port, one owner. This is now a LOCAL CLIENT of the hub over the container's
loopback — the same path a ground-station operator's client would take — and it asks each
aircraft by target_system so nothing is broadcast.

THAT SEPARATION IS THE POINT. On 2026-08-11 the ground-station probe used :5760 and was told
hd1 held 9 mission items; the aircraft held 8. The honeydrone was doing its job — the probe was
standing in the attacker's shoes. This link puts the ground station back in its own.

The deception itself is NOT changed by this file. Nothing here reads, disables, or works around
the interceptor; it simply does not go through it. The hd1 count=9/items=8 inconsistency stays
recorded as a defender-side blocker.

RUNS INSIDE THE GCS CONTAINER, which has pymavlink (MAVProxy's own dependency) and nothing of
this repository. So the whole probe travels as source on stdin, like every other probe here.
"""
from __future__ import annotations

import argparse
import json
import sys

import fanet_probe as fp

from honeydrone import environment as env

# Everything below the marker runs inside swarm-gcs. It must import nothing from this repo.
#
# IT CONNECTS; IT DOES NOT LISTEN.
# The first version bound :14551 itself and waited for the five routers to dial in. That worked
# only while nothing else owned the port — and since G the hub owns it permanently, so FANET-F1
# accepted zero links and reported "no trusted link accepted for this aircraft" five times over
# on a swarm that was completely healthy. Two components cannot both own one port.
#
# So this is a LOCAL CLIENT of the running hub, over the container's loopback, which the hub's
# allowlist permits. The hub routes a client's frames to the ONE vehicle named by
# target_system, so each aircraft is asked individually and nothing is broadcast. No second
# port, no proxy, no DNAT: the control path is the one the experiment actually uses.
PROBE = r'''
import json, socket, sys, time
from pymavlink import mavutil
from pymavlink.dialects.v20 import ardupilotmega as mav

PORT     = int(sys.argv[1])
TARGETS  = [int(x) for x in sys.argv[2].split(",") if x]
ACCEPT_S = float(sys.argv[3])
ACTION   = sys.argv[4]
PROBE_SYS, PROBE_COMP = 201, 190

out = {"port": PORT, "mode": "hub-client", "accepted": 0, "expected": len(TARGETS),
       "peers": [], "nodes": {}, "error": None}
try:
    sock = socket.create_connection(("127.0.0.1", PORT), timeout=10)
except OSError as e:
    out["error"] = "connect 127.0.0.1:%d failed: %s (is gcs_trusted_hub running?)" % (PORT, e)
    print(json.dumps(out)); sys.exit(1)
sock.settimeout(0.5)
enc = mav.MAVLink(None, srcSystem=PROBE_SYS, srcComponent=PROBE_COMP)
par = mav.MAVLink(None); par.robust_parsing = True
q = []

def send(msg):
    sock.sendall(msg.pack(enc)); enc.seq = (enc.seq + 1) % 256

def recv(types=None, timeout=6.0):
    end = time.time() + timeout
    while True:
        for i, m in enumerate(q):
            if types is None or m.get_type() in types:
                return q.pop(i)
        if time.time() >= end:
            return None
        try:
            chunk = sock.recv(8192)
        except socket.timeout:
            continue
        except OSError:
            return None
        if not chunk:
            return None
        try: q.extend(par.parse_buffer(chunk) or [])
        except mav.MAVError: pass

for tgt in TARGETS:
    e = {"peer_ip": "127.0.0.1", "via": "gcs_trusted_hub", "sysid": None, "mode": None,
         "armed": None, "command_ack": None, "autopilot_version": False,
         "mission_count": None, "mission_items": 0, "first_item_cmd": None,
         "rtt_ms": None, "error": None}
    t = time.time(); hb = None
    while time.time() - t < ACCEPT_S:
        m = recv(["HEARTBEAT"], 3)
        if m is None: continue
        if m.get_srcSystem() == tgt and m.get_srcComponent() == 1:
            hb = m; break
    if hb is None:
        e["error"] = "no HEARTBEAT from sysid %d via the hub in %.0fs" % (tgt, ACCEPT_S)
        out["nodes"][str(tgt)] = e; continue
    out["accepted"] += 1
    e.update(sysid=tgt, mode=hb.custom_mode,
             armed=bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED))

    if ACTION == "inventory":
        t0 = time.time()
        send(mav.MAVLink_command_long_message(
            tgt, 1, mavutil.mavlink.MAV_CMD_REQUEST_MESSAGE, 0,
            mavutil.mavlink.MAVLINK_MSG_ID_AUTOPILOT_VERSION, 0, 0, 0, 0, 0, 0))
        t = time.time()
        while time.time() - t < 8:
            m = recv(["COMMAND_ACK", "AUTOPILOT_VERSION"], 3)
            if m is None: continue
            if m.get_srcSystem() != tgt: continue
            if m.get_type() == "AUTOPILOT_VERSION":
                e["autopilot_version"] = True
            elif m.command == mavutil.mavlink.MAV_CMD_REQUEST_MESSAGE:
                e["command_ack"] = m.result
                e["rtt_ms"] = round((time.time() - t0) * 1000, 1)
            if e["command_ack"] is not None and e["autopilot_version"]: break

        MT = mavutil.mavlink.MAV_MISSION_TYPE_MISSION
        send(mav.MAVLink_mission_request_list_message(tgt, 1, MT))
        t = time.time()
        while time.time() - t < 6:
            m = recv(["MISSION_COUNT"], 3)
            if m is None: continue
            if m.get_srcSystem() != tgt: continue
            e["mission_count"] = m.count; break
        for seq in range(e["mission_count"] or 0):
            send(mav.MAVLink_mission_request_int_message(tgt, 1, seq, MT))
            t, got = time.time(), False
            while time.time() - t < 4:
                it = recv(["MISSION_ITEM_INT", "MISSION_ITEM"], 3)
                if it is None: continue
                if it.get_srcSystem() != tgt: continue
                if it.seq == seq:
                    e["mission_items"] += 1
                    if seq == 0: e["first_item_cmd"] = it.command
                    got = True; break
            if not got: break
        if e["mission_count"]:
            send(mav.MAVLink_mission_ack_message(tgt, 1, 0, MT))
    out["peers"].append("127.0.0.1")
    out["nodes"][str(tgt)] = e
sock.close()
print(json.dumps(out))
'''


def collect(expect: int, accept_s: float = 30.0, action: str = "inventory",
            targets: list[int] | None = None) -> dict:
    """Ask the running hub about each aircraft, from the ground station's own loopback.

    Keyed by sysid, because that is the only identity the link itself carries. The caller maps
    sysid -> infrastructure id through the platform inventory; this function does not, so the
    measurement cannot quietly agree with the config it is supposed to be checking.

    `expect` is kept for the caller's arithmetic; the targets are the aircraft sysids, which
    default to 1..expect.
    """
    ep = env.assert_role_allowed("swarm-gcs", "trusted_gcs")
    tgts = targets or [n.sysid for n in env.platform().values()]
    return fp.run_in(env.gcs_container(), PROBE, str(ep.port),
                     ",".join(str(t) for t in sorted(tgts)), str(accept_s), action,
                     timeout=int(accept_s) * len(tgts) + 180)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect", type=int, default=5)
    ap.add_argument("--accept-seconds", type=float, default=30.0)
    ap.add_argument("--action", choices=["inventory", "observe"], default="inventory")
    args = ap.parse_args()

    r = collect(args.expect, args.accept_seconds, args.action)
    print(json.dumps(r, indent=2))
    return 0 if r.get("accepted") == args.expect else 1


if __name__ == "__main__":
    sys.exit(main())
