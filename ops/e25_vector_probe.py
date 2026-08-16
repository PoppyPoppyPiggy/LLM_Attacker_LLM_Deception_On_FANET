#!/usr/bin/env python3
"""Which DVD attack vectors have a live surface on THIS stack. Read-only.

Observes what the flight controller actually streams and answers. No state change: no SET_MODE,
no arm, no DO_SET_HOME, no parameter write. A vector that needs a state change is reported as
"needs an episode-scoped test", never as supported on the strength of a constant in our code.
"""
import json, sys, time, pathlib, collections
sys.path[:0] = ["scripts", "src"]
import fanet_probe as fp                                       # noqa: E402
from pymavlink import mavutil                                  # noqa: E402

OUT = pathlib.Path("logs/operator/e25-audit"); OUT.mkdir(parents=True, exist_ok=True)
say = lambda *a: print(*a, flush=True)

WANT = {
    "ATTITUDE":            ("Attitude-Spoofing",        30),
    "GPS_RAW_INT":         ("GPS-Spoofing / Injection", 24),
    "GLOBAL_POSITION_INT": ("GPS-Offset-Glitching",     33),
    "HOME_POSITION":       ("RTH-Point-Override",      242),
    "SYS_STATUS":          ("Battery-Spoofing",          1),
    "BATTERY_STATUS":      ("Battery-Spoofing",        147),
    "EKF_STATUS_REPORT":   ("Critical-Error-Spoofing", 193),
    "STATUSTEXT":          ("Emergency-Status-Spoofing",253),
    "HEARTBEAT":           ("Flight-Mode-Injection",     0),
    "MISSION_COUNT":       ("Mission-Extraction",       44),
    "PARAM_VALUE":         ("Parameter-Extraction",     22),
}

out = {}
for node in sys.argv[1:] or ["hd1", "md1"]:
    ip = fp.fc_ip(node)
    say(f"\n=== {node}  tcp:{ip}:5762 (independent FC state verification path) ===")
    m = mavutil.mavlink_connection(f"tcp:{ip}:5762", source_system=202)
    hb = m.wait_heartbeat(timeout=20)
    TS, TC = m.target_system, 1
    seen = collections.Counter(); sample = {}
    # ask for everything the autopilot is willing to stream, then just listen
    try:
        m.mav.request_data_stream_send(TS, TC, mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
    except Exception:
        pass
    for mid in (30, 24, 33, 242, 147, 193):
        try:
            m.mav.command_long_send(TS, TC, mavutil.mavlink.MAV_CMD_REQUEST_MESSAGE,
                                    0, mid, 0, 0, 0, 0, 0, 0)
        except Exception:
            pass
    end = time.time() + 12
    while time.time() < end:
        msg = m.recv_match(blocking=True, timeout=0.5)
        if not msg:
            continue
        t = msg.get_type()
        seen[t] += 1
        if t in WANT and t not in sample:
            d = msg.to_dict()
            sample[t] = {k: v for k, v in list(d.items())[:7] if k != "mavpackettype"}
    node_res = {}
    for t, (vector, mid) in WANT.items():
        node_res[t] = {"dvd_vector": vector, "msgid": mid, "observed": seen.get(t, 0),
                       "sample": sample.get(t)}
        flag = "LIVE  " if seen.get(t) else "absent"
        say(f"  {flag} {t:22s} msgid={mid:<4d} n={seen.get(t,0):<4d} {vector}")
        if sample.get(t):
            say(f"         {json.dumps(sample[t], default=str)[:150]}")
    node_res["_all_message_types_seen"] = dict(seen)
    out[node] = node_res
    say(f"  flight mode (HEARTBEAT.custom_mode) = {getattr(hb,'custom_mode','n/a')}, "
        f"base_mode={getattr(hb,'base_mode','n/a')}")

(OUT / "vector_probe.json").write_text(json.dumps(out, indent=2, default=str))
say("\nwritten: logs/operator/e25-audit/vector_probe.json")
