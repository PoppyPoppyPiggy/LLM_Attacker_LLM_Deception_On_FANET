#!/usr/bin/env python3
"""probe_dvd_mavlink_state.py — independent, read-only MAVLink state probe (Track A1 audit).

Connects to a MAVLink endpoint and reports environment ground-truth as JSON.
Does NOT arm, change modes, upload missions, or modify anything. Time-bounded
(<= ~20s total); never blocks indefinitely on a missing heartbeat.

Intended to run INSIDE a container that has pymavlink (e.g. companion or GCS):
  python3 probe_dvd_mavlink_state.py [connection]
Default connection: tcp:10.13.0.3:5760  (companion mavlink-routerd TCP server)
Fallbacks can be passed as extra args and are tried in order.
"""
import json
import sys
import time

DEFAULTS = ["tcp:10.13.0.3:5760", "tcp:10.13.0.2:5760", "tcp:127.0.0.1:5760"]
OVERALL_TIMEOUT = 20.0


def blank():
    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "connection_tried": None,
        "connected": False,
        "heartbeat": False,
        "system_id": None,
        "component_id": None,
        "armed": None,
        "base_mode": None,
        "custom_mode": None,
        "mode_name": None,
        "gps_fix_type": None,
        "satellites_visible": None,
        "ekf_flags": None,
        "ekf_pos_horiz_abs": None,
        "latitude": None,
        "longitude": None,
        "relative_altitude_m": None,
        "absolute_altitude_m": None,
        "heading_deg": None,
        "battery_voltage_v": None,
        "battery_remaining_pct": None,
        "mission_count": None,
        "mission_current": None,
        "statustext": [],
        "errors": [],
    }


def probe(conn, deadline, out):
    from pymavlink import mavutil

    out["connection_tried"] = conn
    try:
        m = mavutil.mavlink_connection(conn)
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"connect {conn}: {e!r}")
        return False

    # bounded heartbeat wait
    hb = None
    while time.time() < deadline:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=1)
        if hb is not None:
            break
    if hb is None:
        out["errors"].append(f"no HEARTBEAT on {conn} within budget")
        return False

    from pymavlink import mavutil as mv
    out["connected"] = True
    out["heartbeat"] = True
    out["system_id"] = m.target_system
    out["component_id"] = m.target_component
    out["base_mode"] = hb.base_mode
    out["custom_mode"] = hb.custom_mode
    out["armed"] = bool(hb.base_mode & mv.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
    try:
        out["mode_name"] = mv.mode_string_v10(hb)
    except Exception:  # noqa: BLE001
        out["mode_name"] = None

    # collect a few messages within the remaining budget (non-blocking-ish)
    while time.time() < deadline:
        msg = m.recv_match(blocking=True, timeout=1)
        if msg is None:
            continue
        t = msg.get_type()
        if t == "GPS_RAW_INT":
            out["gps_fix_type"] = msg.fix_type
            out["satellites_visible"] = msg.satellites_visible
        elif t == "EKF_STATUS_REPORT":
            out["ekf_flags"] = msg.flags
            out["ekf_pos_horiz_abs"] = bool(msg.flags & mv.mavlink.EKF_POS_HORIZ_ABS)
        elif t == "GLOBAL_POSITION_INT":
            out["latitude"] = msg.lat / 1e7
            out["longitude"] = msg.lon / 1e7
            out["relative_altitude_m"] = msg.relative_alt / 1000.0
            out["absolute_altitude_m"] = msg.alt / 1000.0
            out["heading_deg"] = msg.hdg / 100.0 if msg.hdg != 65535 else None
        elif t == "SYS_STATUS":
            out["battery_voltage_v"] = msg.voltage_battery / 1000.0 if msg.voltage_battery != 65535 else None
            out["battery_remaining_pct"] = msg.battery_remaining if msg.battery_remaining != -1 else None
        elif t == "MISSION_CURRENT":
            out["mission_current"] = msg.seq
        elif t == "STATUSTEXT":
            txt = getattr(msg, "text", "")
            if isinstance(txt, bytes):
                txt = txt.decode(errors="ignore")
            if txt and txt not in out["statustext"]:
                out["statustext"].append(txt)
        # stop early once we have the safety-relevant picture
        if (out["gps_fix_type"] is not None and out["ekf_pos_horiz_abs"] is not None
                and out["relative_altitude_m"] is not None):
            break
    return True


def main():
    conns = sys.argv[1:] or DEFAULTS
    out = blank()
    deadline = time.time() + OVERALL_TIMEOUT
    for c in conns:
        if time.time() >= deadline:
            out["errors"].append("overall timeout before trying all connections")
            break
        if probe(c, deadline, out):
            break
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
