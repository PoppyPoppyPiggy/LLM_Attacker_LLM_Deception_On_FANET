#!/usr/bin/env python3
"""DVD passive trajectory recorder (N1-2) — receive-only per-pod flight-path capture.

Runs INSIDE a pod's companion (has pymavlink) against the OVL-4 router TCP server
(tcp:127.0.0.1:5760). Records the vehicle's GLOBAL_POSITION_INT / LOCAL_POSITION_NED /
VFR_HUD / HEARTBEAT into raw JSONL for later OMNeT++/INET mobility replay. It NEVER sends
MAVLink (no arm/mode/mission/param/command) — DVD/ArduPilot is the trajectory authority;
this only observes. Bounded by a wall-clock duration. Missing fields are null (never faked).

The vehicle-frame filter reuses the OVL-5 verifier logic (exclude GCS/sysid-0/invalid-autopilot,
prefer vehicle frame types) so it records the vehicle, not the GCS or MAVROS.

CLI (exec'd in the companion by the mobility harness):
  trajectory_recorder.py --conn tcp:127.0.0.1:5760 --duration 60 \
      --run-id R --episode-id E --pod-id MD3 --sysid 13
"""
from __future__ import annotations

import argparse
import json
import sys
import time

MAV_AUTOPILOT_INVALID = 8
MAV_TYPE_GCS = 6
PREFERRED_VEHICLE_TYPES = frozenset({1, 2, 3, 4, 10, 11, 12, 13, 14, 15, 19, 20, 21, 29})


def _is_vehicle(hb):
    return (hb.get_srcSystem() not in (0, None)
            and hb.autopilot != MAV_AUTOPILOT_INVALID
            and hb.type != MAV_TYPE_GCS
            and hb.type in PREFERRED_VEHICLE_TYPES)


def record(conn, duration, meta, out_fh):
    from pymavlink import mavutil  # lazy: only in the companion at runtime

    m = mavutil.mavlink_connection(conn)
    start = time.monotonic()
    deadline = start + duration
    sysid = None
    mode = None
    armed = None
    n = 0
    last = {"lat": None, "lon": None, "alt": None, "rel": None,
            "vn": None, "ve": None, "vd": None, "hdg": None,
            "ln": None, "le": None, "ld": None}
    while time.monotonic() < deadline:
        msg = m.recv_match(blocking=True, timeout=1.0)
        if msg is None:
            continue
        t = msg.get_type()
        if t == "HEARTBEAT" and _is_vehicle(msg):
            sysid = msg.get_srcSystem()
            armed = bool(msg.base_mode & 128)
            try:
                mode = mavutil.mode_string_v10(msg)
            except Exception:  # noqa: BLE001
                pass
            continue
        if sysid is not None and msg.get_srcSystem() != sysid:
            continue  # only the selected vehicle
        if t == "GLOBAL_POSITION_INT":
            last.update(lat=msg.lat / 1e7, lon=msg.lon / 1e7,
                        alt=msg.alt / 1000.0, rel=msg.relative_alt / 1000.0,
                        vn=msg.vx / 100.0, ve=msg.vy / 100.0, vd=msg.vz / 100.0,
                        hdg=(msg.hdg / 100.0 if msg.hdg != 65535 else None))
            rec = {**meta, "wall_clock_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "monotonic_elapsed_ms": round((time.monotonic() - start) * 1000, 1),
                   "mavlink_sysid": sysid, "flight_mode": mode, "armed": armed,
                   "latitude_deg": last["lat"], "longitude_deg": last["lon"],
                   "absolute_altitude_m": last["alt"], "relative_altitude_m": last["rel"],
                   "local_north_m": last["ln"], "local_east_m": last["le"], "local_down_m": last["ld"],
                   "vx_mps": last["vn"], "vy_mps": last["ve"], "vz_mps": last["vd"],
                   "heading_deg": last["hdg"], "source_message_type": "GLOBAL_POSITION_INT"}
            out_fh.write(json.dumps(rec) + "\n")
            out_fh.flush()
            n += 1
        elif t == "LOCAL_POSITION_NED":
            last.update(ln=msg.x, le=msg.y, ld=msg.z)
    return n, sysid


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--conn", default="tcp:127.0.0.1:5760")
    p.add_argument("--duration", type=float, default=60.0)
    p.add_argument("--run-id", default=None)
    p.add_argument("--episode-id", default=None)
    p.add_argument("--pod-id", default=None)
    p.add_argument("--sysid", type=int, default=None)
    a = p.parse_args(argv)
    meta = {"run_id": a.run_id, "episode_id": a.episode_id, "pod_id": a.pod_id,
            "configured_sysid": a.sysid}
    try:
        n, sysid = record(a.conn, a.duration, meta, sys.stdout)
    except Exception as e:  # noqa: BLE001 (never leak a traceback into the stream)
        sys.stderr.write("trajectory_recorder error: %r\n" % e)
        return 1
    sys.stderr.write(json.dumps({"records": n, "observed_sysid": sysid,
                                 "pod_id": a.pod_id}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
