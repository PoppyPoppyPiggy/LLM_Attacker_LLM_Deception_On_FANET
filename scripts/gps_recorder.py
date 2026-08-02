#!/usr/bin/env python3
"""Record per-SYSID UAV position from the shared MAVLink receiver. Runs inside swarm-gcs.

Source is the flight controllers' own GLOBAL_POSITION_INT, forwarded verbatim by each
companion's mavlink-routerd — priority-1 GPS source. LOCAL_POSITION_NED is captured
alongside it as an independent cross-check of the geodetic conversion. Nothing here
generates or interpolates a coordinate.

Each line: one position sample with the host wall-clock instant it was received, so it can
be aligned with the mission-agent epoch (which is also host wall-clock).

Usage: gps_recorder.py <out.jsonl> <seconds>
"""
import json, sys, time
from pymavlink import mavutil


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/gps_trace.jsonl"
    secs = float(sys.argv[2]) if len(sys.argv) > 2 else 300.0
    m = mavutil.mavlink_connection("udpin:0.0.0.0:14560")
    f = open(out_path, "w")
    local = {}
    t0 = time.time()
    n = 0
    while time.time() - t0 < secs:
        msg = m.recv_match(blocking=True, timeout=2)
        if not msg:
            continue
        t = msg.get_type()
        s = msg.get_srcSystem()
        if t == "LOCAL_POSITION_NED":
            local[s] = {"n": msg.x, "e": msg.y, "d": msg.z, "time_boot_ms": msg.time_boot_ms}
            continue
        if t != "GLOBAL_POSITION_INT":
            continue
        rec = {
            "recv_wallclock_ns": time.time_ns(),
            "sysid": s,
            "time_boot_ms": msg.time_boot_ms,
            "lat": msg.lat / 1e7,
            "lon": msg.lon / 1e7,
            "alt_m": msg.alt / 1000.0,
            "relative_alt_m": msg.relative_alt / 1000.0,
            "vx": msg.vx / 100.0, "vy": msg.vy / 100.0, "vz": msg.vz / 100.0,
            "hdg": msg.hdg,
            "local_ned": local.get(s),
            "source": "MAVLINK_GLOBAL_POSITION_INT",
        }
        f.write(json.dumps(rec) + "\n")
        n += 1
        if n % 500 == 0:
            f.flush()
    f.flush(); f.close()
    print(f"recorded {n} samples -> {out_path}")


if __name__ == "__main__":
    main()
