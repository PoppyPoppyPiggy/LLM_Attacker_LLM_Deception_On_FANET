#!/usr/bin/env python3
# OVL-3 OVERLAY of ground-control-station/stages/arm-and-takeoff.py
# Upstream baseline commit: d757a31aa7da091c1ee1d649efcd0b3d6ba28580
# Shadows: ground-control-station/stages/arm-and-takeoff.py
#
# SCOPE: OVL-3 Timeout Hardening + OVL-4 Endpoint Isolation. Every wait is
# bounded, observable, classifiable (exit code -> reason), and recoverable
# (script always exits). The GPS silent-bypass is removed. OVL-4: the default
# connection is the dedicated Stage-Control endpoint (udpin:127.0.0.1:14551,
# MAVProxy fan-out), never MAVProxy's own 14550 socket; DVD_STAGE_MAVLINK overrides.
import os
import sys
import time

from pymavlink import mavutil

# ---- exit-code contract (route maps these to TIMEOUT/504 or FAIL/422) ----
E_HEARTBEAT = 20
E_GPS = 21
E_GUIDED = 22
E_EKF = 23
E_ARM = 24


def _t(name, default):
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return float(default)


# Pilot-tunable initial timeouts (seconds). NOT paper constants.
T_HEARTBEAT = _t("DVD_WAIT_HEARTBEAT_TIMEOUT", 30)
T_GPS = _t("DVD_WAIT_GPS_TIMEOUT", 60)
T_MODE = _t("DVD_WAIT_MODE_TIMEOUT", 10)
T_EKF = _t("DVD_WAIT_EKF_TIMEOUT", 45)
T_ARM = _t("DVD_WAIT_ARM_TIMEOUT", 15)
STRICT_GPS = os.environ.get("DVD_STRICT_GPS", "1") not in ("0", "false", "False", "no")
CONN = os.environ.get("DVD_STAGE_MAVLINK", "udpin:127.0.0.1:14551")

_RECV = 1.0  # inner bounded recv so an outer deadline is never defeated by a blocking call


def timeout(code, reason):
    # enum reason only (never a traceback); stdout is captured by the route for logging
    print("TIMEOUT reason=%s timeout applied" % reason)
    sys.exit(code)


def wait_heartbeat(master, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        hb = master.recv_match(type="HEARTBEAT", blocking=True, timeout=_RECV)
        if hb is not None:
            return hb
    return None


def wait_gps(master, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        msg = master.recv_match(type="GPS_RAW_INT", blocking=True, timeout=_RECV)
        if msg is not None and msg.fix_type >= 3:
            return True
    return False


def wait_mode(master, mode, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        hb = master.recv_match(type="HEARTBEAT", blocking=True, timeout=_RECV)
        if hb is not None and hb.custom_mode == mode:
            return True
    return False


def wait_ekf(master, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        msg = master.recv_match(type="EKF_STATUS_REPORT", blocking=True, timeout=_RECV)
        if msg is not None and (msg.flags & mavutil.mavlink.EKF_POS_HORIZ_ABS):
            return True
    return False


def wait_armed(master, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        hb = master.recv_match(type="HEARTBEAT", blocking=True, timeout=_RECV)
        if hb is not None and (hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED):
            return True
    return False


def main():
    master = mavutil.mavlink_connection(CONN)

    hb = wait_heartbeat(master, T_HEARTBEAT)
    if hb is None:
        timeout(E_HEARTBEAT, "WAIT_HEARTBEAT_TIMEOUT")
    print("Heartbeat from system (system %u component %u)"
          % (master.target_system, master.target_component))

    master.waypoint_clear_all_send()
    print("Clearing waypoints...")

    # GPS: bounded, NO silent bypass (upstream returned True on timeout).
    if not wait_gps(master, T_GPS):
        if STRICT_GPS:
            timeout(E_GPS, "WAIT_GPS_TIMEOUT")
        print("WARN: GPS not ready; DVD_STRICT_GPS disabled, continuing")
    else:
        print("GPS fix acquired")

    master.mav.set_mode_send(master.target_system,
                             mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
                             mavutil.mavlink.COPTER_MODE_GUIDED)
    if not wait_mode(master, mavutil.mavlink.COPTER_MODE_GUIDED, T_MODE):
        timeout(E_GUIDED, "WAIT_GUIDED_TIMEOUT")
    print("GUIDED mode set")

    if not wait_ekf(master, T_EKF):
        timeout(E_EKF, "WAIT_EKF_TIMEOUT")
    print("EKF status OK")

    master.arducopter_arm()
    print("Arming motors")
    if not wait_armed(master, T_ARM):
        timeout(E_ARM, "WAIT_ARM_TIMEOUT")
    print("Drone is armed")

    # Takeoff: send the command. Do NOT print a hardcoded "Takeoff complete".
    # The OVL-2 route's environment verifier is authoritative for altitude gain.
    master.mav.command_long_send(
        master.target_system, master.target_component,
        mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, 0, 2.75)
    print("Takeoff command sent (altitude verified by the route)")
    sys.exit(0)


if __name__ == "__main__":
    main()
