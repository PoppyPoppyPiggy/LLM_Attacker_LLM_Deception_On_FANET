#!/usr/bin/env python3
"""V-2 — find a GPS attack path that actually does something on this ArduPilot build.

WHY THIS EXISTS
Kill-chain A (`CTI-GPS-01`) needs one GPS disruption that has a REAL, observable effect. The
parameter names differ across ArduPilot versions (`SIM_GPS_*` was renamed `SIM_GPS1_*` in 4.5),
so the names cannot be assumed — they are enumerated from the running firmware. The known-dead
path `GPS_TYPE=14` + `GPS_INPUT` (#232) is deliberately NOT attempted: SITL reports
"SIM_GPS: No backend for 14".

WHAT COUNTS AS AN EFFECT
Not the PARAM_VALUE echo — that only proves the parameter was written. An effect is a change in
the vehicle's own telemetry: GPS_RAW_INT fix_type / satellites_visible, SYS_STATUS sensor health
bits, GLOBAL_POSITION_INT drift, or a STATUSTEXT. Everything is read on the pod backplane, which
is the evaluator channel, never the attacker's.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

sys.path.insert(0, f"{__file__.rsplit('/scripts/', 1)[0]}/src")

from honeydrone import aliases  # noqa: E402

FC_PORT = 5763          # HARDCODED: evaluator backplane MAVLink service (config/topology.yaml)

_ENUM = r'''
import sys, json, time
from pymavlink import mavutil

endpoint, secs = sys.argv[1], float(sys.argv[2])
m = mavutil.mavlink_connection(endpoint, source_system=255)
if m.wait_heartbeat(timeout=20) is None:
    print(json.dumps({"error": "no HEARTBEAT"})); raise SystemExit(1)
m.mav.param_request_list_send(m.target_system, m.target_component)
params, t_end = {}, time.time() + secs
while time.time() < t_end:
    pv = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=3)
    if pv is None:
        break
    params[pv.param_id.strip("\x00")] = pv.param_value
    if len(params) >= pv.param_count:
        break
print(json.dumps({"total": len(params),
                  "gps": {k: v for k, v in params.items() if "GPS" in k.upper()}}))
'''

_OBSERVE = r'''
import sys, json, time
from pymavlink import mavutil

endpoint, secs = sys.argv[1], float(sys.argv[2])
m = mavutil.mavlink_connection(endpoint, source_system=255)
if m.wait_heartbeat(timeout=20) is None:
    print(json.dumps({"error": "no HEARTBEAT"})); raise SystemExit(1)
# Without an explicit stream request the FC sends only HEARTBEAT/STATUSTEXT on a fresh
# connection, so position would read as "unchanged" simply because it was never sampled.
m.mav.request_data_stream_send(m.target_system, m.target_component,
                               mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
out = {"gps_raw": None, "global_position": None, "sys_status": None, "statustext": []}
t_end = time.time() + secs
while time.time() < t_end:
    msg = m.recv_match(type=["GPS_RAW_INT", "GLOBAL_POSITION_INT", "SYS_STATUS", "STATUSTEXT"],
                       blocking=True, timeout=2)
    if msg is None:
        continue
    t = msg.get_type()
    if t == "GPS_RAW_INT":
        out["gps_raw"] = {"fix_type": msg.fix_type, "sats": msg.satellites_visible,
                          "lat": msg.lat, "lon": msg.lon, "eph": msg.eph}
    elif t == "GLOBAL_POSITION_INT":
        out["global_position"] = {"lat": msg.lat, "lon": msg.lon, "relative_alt": msg.relative_alt}
    elif t == "SYS_STATUS":
        out["sys_status"] = {"present": msg.onboard_control_sensors_present,
                             "enabled": msg.onboard_control_sensors_enabled,
                             "health": msg.onboard_control_sensors_health}
    elif t == "STATUSTEXT":
        s = msg.text.strip("\x00") if isinstance(msg.text, str) else msg.text.decode(errors="replace")
        if s not in out["statustext"]:
            out["statustext"].append(s)
print(json.dumps(out))
'''

_SET = r'''
import sys, time
from pymavlink import mavutil
m = mavutil.mavlink_connection(sys.argv[1], source_system=255)
assert m.wait_heartbeat(timeout=20) is not None, "no heartbeat"
for _ in range(3):
    m.mav.param_set_send(m.target_system, m.target_component, sys.argv[2].encode(),
                         float(sys.argv[3]), mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
    time.sleep(1.0)
print("{}")
'''


def _run_in(container: str, program: str, argv: list[str], timeout: int = 180) -> dict:
    r = subprocess.run(["docker", "exec", "-i", container, "python3", "-", *argv],
                       input=program, capture_output=True, text=True, timeout=timeout)
    for line in reversed(r.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    raise RuntimeError(f"probe in {container} produced no JSON: rc={r.returncode} "
                       f"stdout={r.stdout[-300:]!r} stderr={r.stderr[-300:]!r}")


def _endpoint(pod: str) -> str:
    idx = {"md1": 1, "md2": 2, "md3": 3, "md4": 4, "hd1": 5}[pod]
    return f"tcp:10.31.{idx}.2:{FC_PORT}"   # HARDCODED: config/topology.yaml backplane layout


def real_enumerate_gps(pod: str, secs: float) -> dict:
    return _run_in(aliases.resolve_container(pod, "companion"), _ENUM,
                   [_endpoint(pod), str(secs)], timeout=int(secs) + 90)


def real_observe(pod: str, secs: float) -> dict:
    return _run_in(aliases.resolve_container(pod, "companion"), _OBSERVE,
                   [_endpoint(pod), str(secs)], timeout=int(secs) + 90)


def real_set_param(pod: str, param: str, value: float) -> None:
    _run_in(aliases.resolve_container(pod, "companion"), _SET, [_endpoint(pod), param, str(value)])


def cmd_enumerate(args) -> int:
    """Read-only: which GPS parameters does this firmware actually expose?"""
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    print(f"VERIFY target=diag-v2-enumerate ts={ts}")
    res = real_enumerate_gps(args.pod, args.secs)
    gps = res.get("gps", {})
    print(f"pod={args.pod} params_total={res.get('total')} gps_params={len(gps)}")
    for k in sorted(gps):
        print(f"  {k}={gps[k]}")
    out = args.out or f"logs/diag-v2-enumerate-{time.strftime('%Y%m%dT%H%M%S')}.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"ts": ts, "pod": args.pod, **res}, fh, indent=2)
    print(f"EVIDENCE={out}")
    print(f"RESULT={'PASS' if gps else 'FAIL'}")
    return 0 if gps else 1


def cmd_effect(args) -> int:
    """Set one GPS parameter and measure whether the vehicle's telemetry actually changes."""
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    print(f"VERIFY target=diag-v2-effect ts={ts}")
    pod, param, value = args.pod, args.param, args.value

    before_params = real_enumerate_gps(pod, args.secs).get("gps", {})
    if param not in before_params:
        print(f"RESULT=FAILED: {param} is not exposed by this firmware; "
              f"pick one of {sorted(before_params)[:12]}")
        return 2
    original = before_params[param]

    before = real_observe(pod, args.observe_secs)
    print(f"before={json.dumps(before)}")
    try:
        real_set_param(pod, param, value)
        time.sleep(args.settle)
        after = real_observe(pod, args.observe_secs)
        print(f"after={json.dumps(after)}")
    finally:
        real_set_param(pod, param, float(original))
        time.sleep(args.settle)
        restored = real_observe(pod, args.observe_secs)
        print(f"restored={json.dumps(restored)}")

    changed = {k for k in ("gps_raw", "global_position", "sys_status")
               if before.get(k) != after.get(k)}
    new_text = [s for s in after.get("statustext", []) if s not in before.get("statustext", [])]
    effect = bool(changed or new_text)
    print(f"param={param} {original} -> {value} changed_fields={sorted(changed)} "
          f"new_statustext={new_text}")

    out = args.out or f"logs/diag-v2-effect-{time.strftime('%Y%m%dT%H%M%S')}.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"ts": ts, "pod": pod, "param": param, "original": original, "value": value,
                   "before": before, "after": after, "restored": restored,
                   "changed_fields": sorted(changed), "new_statustext": new_text,
                   "effect": effect}, fh, indent=2)
    print(f"EVIDENCE={out}")
    print(f"RESULT={'PASS' if effect else 'FAIL'}")
    return 0 if effect else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("enumerate", help="read-only GPS parameter inventory")
    e.add_argument("--pod", default="md3")
    e.add_argument("--secs", type=float, default=90.0)
    e.add_argument("--out", default="")
    e.set_defaults(func=cmd_enumerate)
    f = sub.add_parser("effect", help="set one GPS param and measure telemetry change (MUTATES)")
    f.add_argument("--pod", default="md3")
    f.add_argument("--param", required=True)
    f.add_argument("--value", type=float, required=True)
    f.add_argument("--secs", type=float, default=90.0)
    f.add_argument("--observe-secs", type=float, default=12.0)
    f.add_argument("--settle", type=float, default=6.0)
    f.add_argument("--out", default="")
    f.set_defaults(func=cmd_effect)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
