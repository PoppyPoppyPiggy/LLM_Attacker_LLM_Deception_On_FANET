#!/usr/bin/env python3
"""DVD pod control/status helper. Runs INSIDE a companion, talks to that pod's FC via
mavlink-routerd TCP on localhost:5760. Latches a VEHICLE heartbeat (not the router sys255).

Subcommands:
  status                 print sysid/mode/armed/rel_alt/mission_count/current_seq (JSON line)
  land                   set LAND, wait descent, disarm (safe normalize)
  rtl                    set RTL, wait descent, disarm
  disarm                 force disarm now
  setmode MODE           set flight mode

No swarm/attack/deception logic. ArduPilot remains flight authority.
"""
import argparse, json, sys, time
from pymavlink import mavutil


def wait_heartbeat(m, timeout=60):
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
            return hb
    return None


def get_hb(m, timeout=6):
    t0 = time.time()
    while time.time() - t0 < timeout:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
        if hb and hb.get_srcSystem() == m.target_system:
            return hb
    return None


def mode_name(m, hb):
    try:
        return mavutil.mode_string_v10(hb)
    except Exception:
        return str(hb.custom_mode)


def pos(m, timeout=6):
    # The FANET mesh routes other pods' telemetry through this link; filter to our sysid.
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=2)
        if msg and msg.get_srcSystem() == m.target_system:
            return msg.lat / 1e7, msg.lon / 1e7, msg.relative_alt / 1000.0
    return None


def mission_count(m, timeout=6):
    m.mav.mission_request_list_send(m.target_system, m.target_component)
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="MISSION_COUNT", blocking=True, timeout=2)
        if msg and msg.get_srcSystem() == m.target_system:
            return msg.count
    return None


def current_seq(m, timeout=4):
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="MISSION_CURRENT", blocking=True, timeout=2)
        if msg and msg.get_srcSystem() == m.target_system:
            return msg.seq
    return None


def cmd_long(m, cmd, *p):
    p = list(p) + [0] * (7 - len(p))
    m.mav.command_long_send(m.target_system, m.target_component, cmd, 0, *p)


def ack(m, cmd, timeout=6):
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="COMMAND_ACK", blocking=True, timeout=2)
        if msg and msg.command == cmd:
            return msg.result
    return None


def is_armed(hb):
    return bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)


def do_status(m):
    hb = get_hb(m)
    p = pos(m)
    mc = mission_count(m)
    cs = current_seq(m)
    out = {
        "sysid": m.target_system,
        "mode": mode_name(m, hb) if hb else None,
        "armed": is_armed(hb) if hb else None,
        "rel_alt": round(p[2], 2) if p else None,
        "lat": round(p[0], 7) if p else None,
        "lon": round(p[1], 7) if p else None,
        "mission_count": mc,
        "current_seq": cs,
    }
    print(json.dumps(out), flush=True)
    return 0


def wait_descend_disarm(m, mode):
    m.set_mode_apm(mode)
    print(f"set {mode}", flush=True)
    t0 = time.time()
    while time.time() - t0 < 180:
        p = pos(m, timeout=3)
        if p:
            print(f"  rel_alt={p[2]:.1f}", flush=True)
            if p[2] < 0.4:
                break
        time.sleep(2)
    # ensure disarm
    for _ in range(15):
        hb = get_hb(m, timeout=3)
        if hb and not is_armed(hb):
            print("disarmed", flush=True)
            return 0
        cmd_long(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0, 0)
        ack(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, timeout=2)
        time.sleep(2)
    # force disarm (param2=21196)
    cmd_long(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0, 21196)
    r = ack(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, timeout=3)
    print(f"force disarm result={r}", flush=True)
    hb = get_hb(m, timeout=4)
    return 0 if (hb and not is_armed(hb)) else 6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "land", "rtl", "disarm", "setmode", "clearmission"])
    ap.add_argument("arg", nargs="?", default=None)
    ap.add_argument("--url", default="tcp:127.0.0.1:5760")
    a = ap.parse_args()
    m = mavutil.mavlink_connection(a.url, source_system=250, source_component=190)
    if not wait_heartbeat(m):
        print(json.dumps({"error": "no heartbeat"}), flush=True)
        return 2
    if a.cmd == "status":
        return do_status(m)
    if a.cmd == "land":
        return wait_descend_disarm(m, "LAND")
    if a.cmd == "rtl":
        return wait_descend_disarm(m, "RTL")
    if a.cmd == "disarm":
        cmd_long(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0, 21196)
        r = ack(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, timeout=4)
        print(f"disarm result={r}", flush=True)
        return 0
    if a.cmd == "setmode":
        m.set_mode_apm(a.arg)
        print(f"set {a.arg}", flush=True)
        return 0
    if a.cmd == "clearmission":
        m.waypoint_clear_all_send()
        time.sleep(0.5)
        mc = mission_count(m)
        print(f"mission_count={mc}", flush=True)
        return 0 if mc == 0 else 6


if __name__ == "__main__":
    sys.exit(main())
