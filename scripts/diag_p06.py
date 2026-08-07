#!/usr/bin/env python3
"""P-06 — AUTO horizontal movement probe (ALGORITHMS.md P-06, GATE). `make diag-p06 POD=md2`

Answers ONE question: does `pure NAV_WAYPOINT upload + set_mode AUTO` actually move the
airframe horizontally, and by how many metres?

WHY IT IS A GATE
DESIGN §7 retracted the blanket "no real movement" rule and adopted AUTO mission execution as
the FANET mobility generator: flight changes inter-node distance, which changes link state.
CAPABILITY §2 still lists AUTO execution and horizontal movement as NOT_MEASURED, and a
previous session recorded the OPPOSITE — takeoff works but horizontal movement is
structurally impossible (0 m). This probe is an attempt to REFUTE that record. If the result
is ~0 m, the mobility premise of M1.6 is gone and that is a user decision, not a bug to fix.

METHOD CONSTRAINTS (each exists to stop the probe from flattering itself)
  * Position is read from the FC backplane tcp:<fc>:5763 — the out-of-band verification
    channel. NOT from the attacker path, and NOT from the companion's own report.
  * Mission is NAV_WAYPOINT items ONLY. No seq-0 NAV_TAKEOFF, no MISSION_START — that is
    upstream DVD's method verbatim, and it is the thing under test.
  * No GUIDED reposition fallback: DESIGN §7 retired it as nondeterministic.
  * If it does not move, the run REPORTS 0 m. It does not try a different mission until it
    moves — that would be choosing the measurement to fit the desired answer.
  * Termination is LAND. force-disarm (magic 21196) is forbidden (CLAUDE.md §1-6).

R4-2: every failure is surfaced with its MAVLink result code, never defaulted.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import pathlib
import sys
import time

from _paths import LOGS, SWARM_NODES_YAML, rel

import yaml

try:
    from pymavlink import mavutil
except ImportError as e:
    raise SystemExit(f"FAILED: pymavlink unavailable ({e}). Run `make venv`.") from e

FC_PORT = 5763          # HARDCODED: SITL serial2 TCP = out-of-band verification channel
ARM_TIMEOUT_S = 25      # HARDCODED: pre-arm (GPS fix + EKF) settle allowance
POLL_S = 90             # HARDCODED: observation window after AUTO engage
WP_ALT_M = 30.0         # HARDCODED: waypoint altitude, well above ground effect
MODE_AUTO = 3           # HARDCODED: ArduCopter custom mode AUTO
MODE_LAND = 9           # HARDCODED: ArduCopter custom mode LAND


def haversine_m(a_lat, a_lon, b_lat, b_lon) -> float:
    """Great-circle distance in metres. Horizontal only — altitude is deliberately excluded,
    because 'it took off' and 'it travelled' are exactly the two things being told apart."""
    R = 6371000.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = math.radians(b_lat - a_lat), math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(h)))


def connect(ip: str):
    m = mavutil.mavlink_connection(f"tcp:{ip}:{FC_PORT}", source_system=250)
    if m.wait_heartbeat(timeout=20) is None:
        raise SystemExit(f"FAILED: no HEARTBEAT from {ip}:{FC_PORT} (verification channel)")
    # SITL does not stream position unsolicited. Without this the first run after a fresh
    # `swarm-boot` sees no GLOBAL_POSITION_INT at all and the probe aborts before testing
    # anything — which is a probe fault, not a finding.
    m.mav.request_data_stream_send(m.target_system, m.target_component,
                                   mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
    return m


def wait_ready(m, timeout=90) -> dict:
    """Wait for GPS fix and a position fix before treating anything as a baseline.

    A freshly booted SITL needs EKF/GPS convergence. Sampling before that yields a null or
    drifting origin, and every later distance would be measured from a fiction.
    """
    t0 = time.time()
    fix, sats = 0, 0
    while time.time() - t0 < timeout:
        g = m.recv_match(type="GPS_RAW_INT", blocking=True, timeout=3)
        if g and g.get_srcSystem() == m.target_system:
            fix, sats = g.fix_type, g.satellites_visible
            if fix >= 3 and position(m, timeout=6) is not None:
                return {"ready": True, "gps_fix": fix, "sats": sats,
                        "wait_s": round(time.time() - t0, 1)}
        m.mav.request_data_stream_send(m.target_system, m.target_component,
                                       mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
    return {"ready": False, "gps_fix": fix, "sats": sats, "wait_s": round(time.time() - t0, 1)}


def position(m, timeout=8):
    """(lat, lon, rel_alt) from GLOBAL_POSITION_INT, or None. Never a fabricated default."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=3)
        if msg and msg.get_srcSystem() == m.target_system:
            return msg.lat / 1e7, msg.lon / 1e7, msg.relative_alt / 1000.0
    return None


def upload_mission(m, home_lat, home_lon, legs_m) -> str:
    """Upload NAV_WAYPOINT items only. Returns the MISSION_ACK type as a string."""
    items = []
    for i, (dn, de) in enumerate(legs_m):
        lat = home_lat + dn / 111320.0
        lon = home_lon + de / (111320.0 * math.cos(math.radians(home_lat)))
        items.append((i, lat, lon))

    m.mav.mission_count_send(m.target_system, m.target_component, len(items))
    sent = 0
    t0 = time.time()
    while sent < len(items) and time.time() - t0 < 30:
        req = m.recv_match(type=["MISSION_REQUEST", "MISSION_REQUEST_INT", "MISSION_ACK"],
                           blocking=True, timeout=5)
        if req is None:
            continue
        if req.get_type() == "MISSION_ACK":
            return mavutil.mavlink.enums["MAV_MISSION_RESULT"][req.type].name
        seq = req.seq
        if seq >= len(items):
            continue
        _, lat, lon = items[seq]
        m.mav.mission_item_int_send(
            m.target_system, m.target_component, seq,
            mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT,
            mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,
            0, 1, 0, 0, 0, 0,
            int(lat * 1e7), int(lon * 1e7), WP_ALT_M)
        sent += 1

    ack = m.recv_match(type="MISSION_ACK", blocking=True, timeout=10)
    if ack is None:
        return "NO_ACK"
    return mavutil.mavlink.enums["MAV_MISSION_RESULT"][ack.type].name


def cmd_ack(m, command, timeout=10) -> str:
    t0 = time.time()
    while time.time() - t0 < timeout:
        ack = m.recv_match(type="COMMAND_ACK", blocking=True, timeout=3)
        if ack and ack.command == command:
            return mavutil.mavlink.enums["MAV_RESULT"][ack.result].name
    return "NO_ACK"


def arm(m) -> str:
    m.mav.command_long_send(m.target_system, m.target_component,
                            mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0,
                            1, 0, 0, 0, 0, 0, 0)
    return cmd_ack(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, ARM_TIMEOUT_S)


def set_mode(m, custom_mode: int) -> str:
    """Request a mode via COMMAND_LONG DO_SET_MODE and RETURN THE RESULT CODE.

    The bare SET_MODE message (id 11) carries no acknowledgement, so a refusal is
    indistinguishable from a slow transition — the first probe run recorded "mode stayed
    STABILIZE" with no idea whether the request was rejected or never processed.
    Measured 2026-08-07: DO_SET_MODE -> MAV_RESULT_ACCEPTED and the mode did change.
    """
    m.mav.command_long_send(m.target_system, m.target_component,
                            mavutil.mavlink.MAV_CMD_DO_SET_MODE, 0,
                            mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
                            custom_mode, 0, 0, 0, 0, 0)
    return cmd_ack(m, mavutil.mavlink.MAV_CMD_DO_SET_MODE)


def confirm_mode(m, want: str, timeout=15) -> tuple[bool, str]:
    """Block until HEARTBEAT reports `want`, or time out. Returns (ok, mode_actually_seen).

    Without this the probe cannot tell "AUTO engaged and the airframe refused to move" from
    "set_mode was rejected and AUTO never happened". Those demand opposite conclusions: the
    first refutes the mobility premise, the second means the probe never tested it. The first
    run reported mode=None because a non-blocking HEARTBEAT read never landed — a 0 m result
    with an unknown mode is not evidence of anything.
    """
    seen = "NONE"
    t0 = time.time()
    while time.time() - t0 < timeout:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=3)
        if hb and hb.get_srcSystem() == m.target_system:
            seen = mavutil.mode_string_v10(hb)
            if seen == want:
                return True, seen
    return False, seen


def is_armed(m, timeout=6) -> bool | None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=3)
        if hb and hb.get_srcSystem() == m.target_system:
            return bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
    return None


def run_once(ip: str, run_idx: int) -> dict:
    m = connect(ip)
    rec: dict = {"run": run_idx}

    rec["readiness"] = wait_ready(m)
    if not rec["readiness"]["ready"]:
        rec["result"] = f"FAILED: FC not position-ready — {rec['readiness']}"
        return rec

    base = position(m)
    if base is None:
        rec["result"] = "FAILED: no GLOBAL_POSITION_INT before flight"
        return rec
    b_lat, b_lon, b_alt = base
    rec["home_observed"] = {"lat": b_lat, "lon": b_lon, "rel_alt": b_alt}

    # Legs are a plain square ~200 m on a side. Not tuned to any radio range — the link model
    # is undecided (S3) and this probe only asks whether the airframe translates at all.
    rec["mission_ack"] = upload_mission(m, b_lat, b_lon,
                                        [(200, 0), (200, 200), (0, 200), (0, 0)])
    # ORDER: AUTO first, THEN arm.
    # ArduCopter refuses a mode change to AUTO while armed and sitting on the ground, so the
    # first attempt (arm -> set AUTO) left it in STABILIZE and measured nothing. Requesting
    # AUTO while disarmed is accepted. This is not a change of method — the method is still
    # "NAV_WAYPOINT-only mission + set_mode AUTO, no seq-0 NAV_TAKEOFF, no MISSION_START"
    # (DESIGN §7). Only the order in which the two commands are issued is corrected.
    rec["auto_ack"] = set_mode(m, MODE_AUTO)
    ok, seen = confirm_mode(m, "AUTO")
    rec["mode_before_arm"] = seen

    rec["arm_ack"] = arm(m)
    rec["armed_after_arm"] = is_armed(m)
    rec["auto_engaged"] = ok
    rec["mode_after_set"] = seen
    if not ok:
        # The probe did not reach the condition it claims to test. Reporting 0 m here would
        # attribute a probe failure to the mobility premise.
        rec["result"] = f"FAILED: set_mode AUTO did not take effect (mode={seen})"

    samples, max_h, max_alt = [], 0.0, 0.0
    t0 = time.time()
    while time.time() - t0 < POLL_S:
        p = position(m, timeout=4)
        if p is None:
            continue
        lat, lon, alt = p
        d = haversine_m(b_lat, b_lon, lat, lon)
        max_h, max_alt = max(max_h, d), max(max_alt, alt)
        samples.append({"t": round(time.time() - t0, 1), "lat": lat, "lon": lon,
                        "rel_alt": round(alt, 1), "horiz_m": round(d, 1)})

    rec["mode_at_end"], rec["armed_at_end"] = confirm_mode(m, "AUTO", 4)[1], is_armed(m)
    rec["samples"] = samples
    rec["max_horizontal_m"] = round(max_h, 1)
    rec["max_rel_alt_m"] = round(max_alt, 1)

    # Termination: LAND. Never force-disarm.
    set_mode(m, MODE_LAND)
    rec["terminated"] = "LAND"
    time.sleep(5)
    m.close()
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pod", default="md2")
    ap.add_argument("--repeat", type=int, default=3)
    a = ap.parse_args()

    cfg = yaml.safe_load(SWARM_NODES_YAML.read_text())
    node = next((n for n in cfg["nodes"] if n["id"] == a.pod), None)
    if node is None:
        raise SystemExit(f"FAILED: pod {a.pod} not in {rel(SWARM_NODES_YAML)}")
    fc_ip = f"{cfg['networks']['backplane_prefix']}.{node['index']}.2"

    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    LOGS.mkdir(exist_ok=True)
    ev = LOGS / f"p06-{a.pod}-{datetime.datetime.now():%Y%m%dT%H%M%S}.json"

    runs = []
    for i in range(1, a.repeat + 1):
        print(f"--- run {i}/{a.repeat}  pod={a.pod}  fc={fc_ip}:{FC_PORT} ---")
        r = run_once(fc_ip, i)
        runs.append(r)
        print(f"  mission_ack={r.get('mission_ack')} arm_ack={r.get('arm_ack')} "
              f"armed={r.get('armed_after_arm')} auto_engaged={r.get('auto_engaged')} "
              f"mode={r.get('mode_after_set')}->{r.get('mode_at_end')} "
              f"armed_end={r.get('armed_at_end')} "
              f"max_horizontal_m={r.get('max_horizontal_m')} "
              f"max_rel_alt_m={r.get('max_rel_alt_m')}")
        if r.get("result", "").startswith("FAILED"):
            print(f"  {r['result']}")

    ev.write_text(json.dumps({"ts": ts, "pod": a.pod, "fc": fc_ip, "runs": runs}, indent=2))

    hs = [r.get("max_horizontal_m", 0.0) for r in runs]
    alts = [r.get("max_rel_alt_m", 0.0) for r in runs]
    moved = [h for h in hs if h >= 5.0]     # HARDCODED: 5 m — beyond GPS noise, far below a 200 m leg

    print()
    print(f"VERIFY target=diag-p06 ts={ts}")
    print(f"pod={a.pod} channel=backplane tcp:{fc_ip}:{FC_PORT} (verification, not attack path)")
    print(f"mission=NAV_WAYPOINT only (no seq0 NAV_TAKEOFF, no MISSION_START)")
    print(f"mission_ack={[r.get('mission_ack') for r in runs]}")
    print(f"arm_ack={[r.get('arm_ack') for r in runs]}")
    print(f"auto_engaged={[r.get('auto_engaged') for r in runs]}  "
          f"mode_after_set={[r.get('mode_after_set') for r in runs]}")
    print(f"armed_after_arm={[r.get('armed_after_arm') for r in runs]}  "
          f"armed_at_end={[r.get('armed_at_end') for r in runs]}")
    print(f"max_horizontal_m={hs}")
    print(f"max_rel_alt_m={alts}")
    print(f"runs_with_movement(>=5m)={len(moved)}/{len(runs)}")
    print(f"EVIDENCE={rel(ev)}")
    # A 0 m result only means something if AUTO was actually engaged. Distinguish the two.
    if not all(r.get("auto_engaged") for r in runs):
        print("FINDING=set_mode AUTO did not take effect in at least one run, so this probe")
        print("        did NOT reach the condition it claims to test. This is a PROBE fault,")
        print("        NOT evidence about the mobility premise. Fix the probe and re-run.")
        print("RESULT=FAIL")
        return 1
    if not moved:
        # This is a RESULT, not an error to work around.
        print("FINDING=horizontal movement ~0 m WITH AUTO CONFIRMED ENGAGED —")
        print("        the prior contrary record is NOT refuted.")
        print("        DESIGN §7 mobility premise (SITL AUTO flight generates FANET mobility)")
        print("        does not hold as specified. STOP and report; do not retry with a")
        print("        different mission shape.")
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
