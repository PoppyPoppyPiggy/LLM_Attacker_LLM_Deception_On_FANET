#!/usr/bin/env python3
"""Minimal DVD movement mission — the UAVs must actually move so their GPS trace is real.

Runs INSIDE a companion container and talks to that pod's own flight controller through the
mavlink-routerd TCP server on localhost:5760. It issues only the standard ArduPilot guided
sequence: GUIDED -> arm -> takeoff -> one reposition -> hold. No swarm control, no collision
avoidance, no attack or deception behaviour, and no new flight logic — ArduPilot remains the
authority for where the vehicle goes.

The point is to obtain moving UAV coordinates, not to evaluate flight performance.

Usage (inside the companion):
  dvd_mission_flight.py --alt 30 --east 200 --north 0 --hold 90
"""
import argparse, math, sys, time
from pymavlink import mavutil


def wait_heartbeat(m, timeout=60):
    """Latch target_system from a VEHICLE heartbeat.

    The link also carries the router's and the GCS's own heartbeats; taking the first one
    leaves target_system=0, which ArduPilot answers for ARM but rejects for TAKEOFF.
    """
    t0 = time.time()
    while time.time() - t0 < timeout:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=3)
        if not hb:
            continue
        s = hb.get_srcSystem()
        if hb.get_srcComponent() == mavutil.mavlink.MAV_COMP_ID_AUTOPILOT1 and 1 <= s <= 250 \
                and hb.type != mavutil.mavlink.MAV_TYPE_GCS:
            m.target_system = s
            m.target_component = hb.get_srcComponent()
            return True
    return False


def is_armed(m, timeout=6):
    t0 = time.time()
    while time.time() - t0 < timeout:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
        if hb and hb.get_srcSystem() == m.target_system:
            return bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
    return None


def cmd_long(m, cmd, p1=0, p2=0, p3=0, p4=0, p5=0, p6=0, p7=0):
    m.mav.command_long_send(m.target_system, m.target_component, cmd, 0,
                            p1, p2, p3, p4, p5, p6, p7)


def ack(m, cmd, timeout=8):
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="COMMAND_ACK", blocking=True, timeout=2)
        if msg and msg.command == cmd:
            return msg.result
    return None


def current_pos(m, timeout=10):
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=2)
        if msg:
            return msg.lat / 1e7, msg.lon / 1e7, msg.relative_alt / 1000.0
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alt", type=float, default=30.0)
    ap.add_argument("--east", type=float, default=200.0)
    ap.add_argument("--north", type=float, default=0.0)
    ap.add_argument("--hold", type=float, default=90.0)
    ap.add_argument("--url", default="tcp:127.0.0.1:5760")
    a = ap.parse_args()

    m = mavutil.mavlink_connection(a.url, source_system=250, source_component=190)
    if not wait_heartbeat(m):
        print("FAIL no heartbeat", flush=True); return 2
    print(f"connected sysid={m.target_system}", flush=True)

    # let SITL finish EKF/GPS initialisation before arming
    t0 = time.time()
    while time.time() - t0 < 60:
        p = current_pos(m, timeout=3)
        if p and abs(p[0]) > 0.0001:
            break
    start = current_pos(m, timeout=10)
    if not start:
        print("FAIL no position", flush=True); return 2
    print(f"start lat={start[0]:.7f} lon={start[1]:.7f} rel_alt={start[2]:.1f}", flush=True)

    # GUIDED
    m.set_mode_apm("GUIDED")
    time.sleep(1.5)

    # arm (retry: SITL refuses until the EKF is happy). Skip if already flying.
    armed = bool(is_armed(m))
    if armed:
        print("already armed", flush=True)
    r = None
    for i in range(0 if armed else 30):
        cmd_long(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1)
        r = ack(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, timeout=3)
        if r == mavutil.mavlink.MAV_RESULT_ACCEPTED:
            armed = True; break
        time.sleep(2)
    if not armed:
        print(f"FAIL arm rejected (last result={r})", flush=True); return 3
    print("armed", flush=True)

    # takeoff — ArduPilot returns FAILED if the mode/EKF is not ready yet, so re-assert
    # GUIDED and retry rather than continuing on the ground.
    r = None
    for attempt in range(10):
        m.set_mode_apm("GUIDED"); time.sleep(1.0)
        cmd_long(m, mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, a.alt)
        r = ack(m, mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, timeout=6)
        print(f"takeoff attempt {attempt} ack={r}", flush=True)
        if r == mavutil.mavlink.MAV_RESULT_ACCEPTED:
            break
        time.sleep(3)
    if r != mavutil.mavlink.MAV_RESULT_ACCEPTED:
        print(f"FAIL takeoff rejected (last result={r})", flush=True); return 4
    t0 = time.time()
    while time.time() - t0 < 90:
        p = current_pos(m, timeout=3)
        if p and p[2] >= a.alt * 0.9:
            break
    p = current_pos(m, timeout=5)
    if not p or p[2] < a.alt * 0.5:
        print(f"FAIL not airborne rel_alt={p[2] if p else '?'}", flush=True); return 5
    print(f"airborne rel_alt={p[2]}", flush=True)

    # one reposition, distinct per UAV
    lat0, lon0 = start[0], start[1]
    tlat = lat0 + a.north / 111320.0
    tlon = lon0 + a.east / (111320.0 * math.cos(math.radians(lat0)))
    print(f"target lat={tlat:.7f} lon={tlon:.7f} alt={a.alt}", flush=True)
    deadline = time.time() + a.hold
    last = 0.0
    while time.time() < deadline:
        if time.time() - last > 1.0:
            # SET_POSITION_TARGET_GLOBAL_INT, position-only mask
            m.mav.set_position_target_global_int_send(
                0, m.target_system, m.target_component,
                mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                0b0000111111111000,
                int(tlat * 1e7), int(tlon * 1e7), a.alt,
                0, 0, 0, 0, 0, 0, 0, 0)
            last = time.time()
        m.recv_match(blocking=False)
        time.sleep(0.05)
    p = current_pos(m, timeout=5)
    if p:
        dn = (p[0] - lat0) * 111320.0
        de = (p[1] - lon0) * 111320.0 * math.cos(math.radians(lat0))
        print(f"end lat={p[0]:.7f} lon={p[1]:.7f} rel_alt={p[2]:.1f} "
              f"moved={math.hypot(dn, de):.1f}m", flush=True)
    print("DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
