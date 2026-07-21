#!/usr/bin/env python3
# OVL-3 OVERLAY of ground-control-station/stages/return-to-land.py
# Upstream baseline commit: d757a31aa7da091c1ee1d649efcd0b3d6ba28580
# Shadows: ground-control-station/stages/return-to-land.py
#
# SCOPE: OVL-3 Timeout Hardening + OVL-4 Endpoint Isolation. Bounded heartbeat +
# bounded RTL-mode confirmation. Fixes the upstream hardcoded RTL-altitude print
# (RTL_ALT is in cm). Full landing/disarm confirmation is left to the OVL-2 route
# verifier. OVL-4: default connection is the dedicated Stage-Control endpoint
# (udpin:127.0.0.1:14551); DVD_STAGE_MAVLINK overrides.
import os
import sys
import time

from pymavlink import mavutil

E_HEARTBEAT = 20
E_RTL = 40


def _t(name, default):
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return float(default)


T_HEARTBEAT = _t("DVD_WAIT_HEARTBEAT_TIMEOUT", 30)
T_RTL = _t("DVD_WAIT_RTL_TIMEOUT", 20)
RTL_ALT_CM = int(_t("DVD_RTL_ALT_CM", 275))
CONN = os.environ.get("DVD_STAGE_MAVLINK", "udpin:127.0.0.1:14551")
_RECV = 1.0


def timeout(code, reason):
    print("TIMEOUT reason=%s" % reason)
    sys.exit(code)


def wait_heartbeat(master, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        hb = master.recv_match(type="HEARTBEAT", blocking=True, timeout=_RECV)
        if hb is not None:
            return hb
    return None


def wait_mode(master, mode, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        hb = master.recv_match(type="HEARTBEAT", blocking=True, timeout=_RECV)
        if hb is not None and hb.custom_mode == mode:
            return True
    return False


def main():
    master = mavutil.mavlink_connection(CONN)
    if wait_heartbeat(master, T_HEARTBEAT) is None:
        timeout(E_HEARTBEAT, "WAIT_HEARTBEAT_TIMEOUT")
    print("Connected to drone")

    master.mav.param_set_send(
        master.target_system, master.target_component,
        b"RTL_ALT", RTL_ALT_CM, mavutil.mavlink.MAV_PARAM_TYPE_INT32)
    time.sleep(1)
    # Honest message (upstream printed a hardcoded wrong altitude string):
    print("RTL altitude set to %d cm (%.2f m)" % (RTL_ALT_CM, RTL_ALT_CM / 100.0))

    master.mav.set_mode_send(
        master.target_system,
        mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
        mavutil.mavlink.COPTER_MODE_RTL)
    if not wait_mode(master, mavutil.mavlink.COPTER_MODE_RTL, T_RTL):
        timeout(E_RTL, "WAIT_RTL_TIMEOUT")
    print("Returning to Launch (RTL mode confirmed)")
    sys.exit(0)


if __name__ == "__main__":
    main()
