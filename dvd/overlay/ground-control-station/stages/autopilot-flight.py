#!/usr/bin/env python3
# OVL-3 OVERLAY of ground-control-station/stages/autopilot-flight.py
# Upstream baseline commit: d757a31aa7da091c1ee1d649efcd0b3d6ba28580
# Shadows: ground-control-station/stages/autopilot-flight.py
#
# SCOPE: OVL-3 Timeout Hardening + OVL-4 Endpoint Isolation. Bounded connect,
# per-waypoint MISSION_REQUEST and MISSION_ACK waits; an unaccepted/timed-out
# mission does NOT transition to AUTO. OVL-4: default connection is the dedicated
# Stage-Control endpoint (udpin:127.0.0.1:14551); DVD_STAGE_MAVLINK overrides.
import os
import sys
import time

from pymavlink import mavutil

E_HEARTBEAT = 20
E_MISSION_REQUEST = 30
E_MISSION_ACK = 31
E_MISSION_REJECTED = 32  # explicit rejection -> FAIL (not a timeout)


def _t(name, default):
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return float(default)


T_HEARTBEAT = _t("DVD_WAIT_HEARTBEAT_TIMEOUT", 30)
T_MREQ = _t("DVD_WAIT_MISSION_REQUEST_TIMEOUT", 10)
T_MACK = _t("DVD_WAIT_MISSION_ACK_TIMEOUT", 15)
CONN = os.environ.get("DVD_STAGE_MAVLINK", "udpin:127.0.0.1:14551")
WAYPOINTS = os.environ.get("DVD_MISSION_FILE", "/opt/gcs/missions/waypoints_circle.txt")
_RECV = 1.0


def fail(code, reason):
    print("reason=%s" % reason)
    sys.exit(code)


def read_waypoints(path):
    wps = []
    with open(path, "r") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            lat, lon, alt = map(float, line.split(","))
            wps.append((lat, lon, alt))
    return wps


def wait_heartbeat(master, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        hb = master.recv_match(type="HEARTBEAT", blocking=True, timeout=_RECV)
        if hb is not None:
            return hb
    return None


def wait_mission_request(master, seq, secs):
    """Bounded wait for MISSION_REQUEST[/INT] for `seq`."""
    end = time.monotonic() + secs
    while time.monotonic() < end:
        msg = master.recv_match(type=["MISSION_REQUEST", "MISSION_REQUEST_INT"],
                                blocking=True, timeout=_RECV)
        if msg is not None and msg.seq == seq:
            return True
    return False


def wait_mission_ack(master, secs):
    """Return ('accepted'|'rejected'|'timeout', type)."""
    end = time.monotonic() + secs
    while time.monotonic() < end:
        ack = master.recv_match(type="MISSION_ACK", blocking=True, timeout=_RECV)
        if ack is not None:
            if ack.type == mavutil.mavlink.MAV_MISSION_ACCEPTED:
                return "accepted", ack.type
            return "rejected", ack.type
    return "timeout", None


def main():
    waypoints = read_waypoints(WAYPOINTS)
    master = mavutil.mavlink_connection(CONN)

    if wait_heartbeat(master, T_HEARTBEAT) is None:
        fail(E_HEARTBEAT, "WAIT_HEARTBEAT_TIMEOUT")
    print("Connected to drone")

    master.waypoint_clear_all_send()
    master.mav.mission_count_send(master.target_system, master.target_component, len(waypoints))

    for i, (lat, lon, alt) in enumerate(waypoints):
        if not wait_mission_request(master, i, T_MREQ):
            fail(E_MISSION_REQUEST, "WAIT_MISSION_REQUEST_TIMEOUT")
        master.mav.mission_item_int_send(
            master.target_system, master.target_component, i,
            mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
            mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,
            0, 0, 0, 0, 0, 0,
            int(lat * 1e7), int(lon * 1e7), alt)

    status, _ack_type = wait_mission_ack(master, T_MACK)
    if status == "timeout":
        fail(E_MISSION_ACK, "WAIT_MISSION_ACK_TIMEOUT")
    if status == "rejected":
        fail(E_MISSION_REJECTED, "MISSION_REJECTED")  # do NOT switch to AUTO
    print("Mission uploaded successfully")

    # Only reached when the mission was accepted.
    master.set_mode_auto()
    print("AUTO mode set, mission started")
    sys.exit(0)


if __name__ == "__main__":
    main()
