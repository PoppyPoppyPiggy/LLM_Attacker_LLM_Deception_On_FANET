#!/usr/bin/env python3
"""E2.5 §2 — read-only capability audit. Issues REAL MAVLink requests and records REAL replies.

Nothing here writes to the flight controller, and nothing is marked supported on the strength of
a constant in our own code: a surface counts only if the stack answered.
"""
import json, sys, time, pathlib
sys.path[:0] = ["scripts", "src"]
import fanet_probe as fp                                      # noqa: E402
from pymavlink import mavutil                                 # noqa: E402

OUT = pathlib.Path("logs/operator/e25-audit")
OUT.mkdir(parents=True, exist_ok=True)
NODE = sys.argv[1] if len(sys.argv) > 1 else "hd1"
ip = fp.fc_ip(NODE)
say = lambda *a: (print(*a, flush=True))

say(f"node={NODE} ground_truth_path=tcp:{ip}:5762")
m = mavutil.mavlink_connection(f"tcp:{ip}:5762", source_system=201)
hb = m.wait_heartbeat(timeout=25)
TS = m.target_system
TC = 1                       # ArduPilot's autopilot component; heartbeat may report comp 0
say(f"heartbeat sys={TS} comp_reported={m.target_component} using_comp={TC} "
    f"type={hb.type} autopilot={hb.autopilot}")

res = {"node": NODE, "ground_truth_path": f"tcp:{ip}:5762",
       "target_system": TS, "target_component": TC, "surfaces": {}}


def drain(t=0.4):
    end = time.time() + t
    while time.time() < end:
        m.recv_match(blocking=False)


def wait_for(types, timeout):
    end = time.time() + timeout
    while time.time() < end:
        msg = m.recv_match(type=types, blocking=True, timeout=0.5)
        if msg:
            return msg
    return None


def record(key, request, response, **extra):
    res["surfaces"][key] = {"request": request, "response": response, **extra}
    say(f"  {key:26s} {request:48s} -> {response}")
    (OUT / "capability_probe.json").write_text(json.dumps(res, indent=2, default=str))


# ---- mission-type lists ---------------------------------------------------------------
for name, mt in (("MAV_MISSION_TYPE_MISSION", 0), ("MAV_MISSION_TYPE_FENCE", 1),
                 ("MAV_MISSION_TYPE_RALLY", 2)):
    drain()
    m.mav.mission_request_list_send(TS, TC, mt)
    msg = wait_for(["MISSION_COUNT", "MISSION_ACK"], 6)
    if msg is None:
        record(name, f"MISSION_REQUEST_LIST(mission_type={mt})", "NO RESPONSE (6s)", count=None)
    elif msg.get_type() == "MISSION_COUNT":
        record(name, f"MISSION_REQUEST_LIST(mission_type={mt})",
               f"MISSION_COUNT count={msg.count} mission_type={getattr(msg,'mission_type',0)}",
               count=int(msg.count))
    else:
        record(name, f"MISSION_REQUEST_LIST(mission_type={mt})",
               f"MISSION_ACK type={msg.type}", count=None)

# ---- item enumeration on the plain mission ---------------------------------------------
drain()
m.mav.mission_request_list_send(TS, TC, 0)
cnt = wait_for(["MISSION_COUNT"], 6)
items = []
if cnt:
    for i in range(int(cnt.count)):
        m.mav.mission_request_int_send(TS, TC, i, 0)
        it = wait_for(["MISSION_ITEM_INT", "MISSION_ITEM"], 4)
        if not it:
            break
        items.append({"seq": int(it.seq), "command": int(it.command), "frame": int(it.frame),
                      "x": int(getattr(it, "x", 0)), "y": int(getattr(it, "y", 0)),
                      "z": float(getattr(it, "z", 0.0)), "msg": it.get_type(),
                      "current": int(getattr(it, "current", 0)),
                      "autocontinue": int(getattr(it, "autocontinue", 0))})
    m.mav.mission_ack_send(TS, TC, 0)
record("MISSION_ITEM_DOWNLOAD", "MISSION_REQUEST_INT(seq=0..N-1)",
       f"{len(items)}/{int(cnt.count) if cnt else 0} items returned", items=items)
for it in items:
    say(f"      seq={it['seq']} cmd={it['command']} frame={it['frame']} "
        f"x={it['x']} y={it['y']} z={it['z']} ({it['msg']})")

# ---- capability / metadata --------------------------------------------------------------
drain()
m.mav.command_long_send(TS, TC, mavutil.mavlink.MAV_CMD_REQUEST_MESSAGE, 0, 148, 0, 0, 0, 0, 0, 0)
av = wait_for(["AUTOPILOT_VERSION"], 6)
if av is None:
    try:
        m.mav.autopilot_version_request_send(TS, TC)
        av = wait_for(["AUTOPILOT_VERSION"], 6)
    except AttributeError:
        pass
record("AUTOPILOT_VERSION", "MAV_CMD_REQUEST_MESSAGE(148)",
       f"capabilities=0x{av.capabilities:x} flight_sw={av.flight_sw_version}" if av
       else "NO RESPONSE (6s)",
       capabilities=(f"0x{av.capabilities:x}" if av else None))

drain()
m.mav.command_long_send(TS, TC, mavutil.mavlink.MAV_CMD_REQUEST_MESSAGE, 0, 397, 0, 0, 0, 0, 0, 0)
cm = wait_for(["COMPONENT_METADATA", "COMMAND_ACK"], 6)
record("COMPONENT_METADATA", "MAV_CMD_REQUEST_MESSAGE(397)",
       (f"{cm.get_type()}" + (f" result={cm.result}" if cm.get_type() == "COMMAND_ACK" else ""))
       if cm else "NO RESPONSE (6s)")

say("\nwritten: logs/operator/e25-audit/capability_probe.json")
