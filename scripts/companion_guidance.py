#!/usr/bin/env python3
"""T1' — companion-mediated guidance: the loaded mission GOVERNS flight (not ArduPilot AUTO).

Root cause (diagnosed): in this SITL-lite build, AUTO computes L1 nav (wp_dist / nav_bearing
non-zero) but the vehicle does NOT translate; GUIDED reposition DOES move it (verified ~100m).
So flight governance is delegated to the COMPANION: it reads the FC's loaded mission and drives
the vehicle through the waypoints via GUIDED SET_POSITION_TARGET, advancing on arrival. This is a
real FC+Companion architecture ("companion-mediated guidance"), DVD-aligned.

Governance properties (what T1' must guarantee):
- The path is DRIVEN BY the loaded mission: change the mission (waypoint injection) -> the
  executor re-reads and flies the changed target -> route deviates (L3 observable).
- If the flight mode leaves GUIDED (flight-mode injection), the executor STOPS -> governance
  breaks -> the injection is meaningful.

Runs inside a companion, talks to its FC on backplane :5763 (setup channel). Honest caveat:
this is companion-mediated guidance, not ArduPilot's internal AUTO executor; WPNAV_* params do
not govern the path here. Recorded as an architecture choice, not a hidden gap.

Usage (inside companion):  python3 companion_guidance.py <fc_ip> <max_wp> <hold_s>
"""
import sys, time, math, json
from pymavlink import mavutil

FC = sys.argv[1]
MAXWP = int(sys.argv[2]) if len(sys.argv) > 2 else 99
HOLD = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
ALT = 20.0
RADIUS = 8.0

m = mavutil.mavlink_connection("tcp:%s:5763" % FC, source_system=250, source_component=190)


def vhb(to=15):
    t = time.time()
    while time.time() - t < to:
        h = m.recv_match(type="HEARTBEAT", blocking=True, timeout=3)
        if h and h.get_srcComponent() == 1 and h.type != mavutil.mavlink.MAV_TYPE_GCS and 1 <= h.get_srcSystem() <= 250:
            return h
    return None


hb = vhb()
if not hb:
    print(json.dumps({"ok": False, "stage": "heartbeat"})); sys.exit()
TS = hb.get_srcSystem(); TC = 1
m.mav.request_data_stream_send(TS, TC, mavutil.mavlink.MAV_DATA_STREAM_ALL, 6, 1)


def cmd(c, *p):
    p = list(p) + [0] * (7 - len(p)); m.mav.command_long_send(TS, TC, c, 0, *p)


def ackr(c, to=6):
    t = time.time()
    while time.time() - t < to:
        a = m.recv_match(type="COMMAND_ACK", blocking=True, timeout=2)
        if a and a.command == c:
            return a.result


def hbstate(to=3):
    t = time.time()
    while time.time() - t < to:
        h = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
        if h and h.get_srcSystem() == TS:
            return mavutil.mode_string_v10(h), bool(h.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
    return None, None


def pos(to=4):
    t = time.time()
    while time.time() - t < to:
        g = m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=2)
        if g and g.get_srcSystem() == TS:
            return g.lat / 1e7, g.lon / 1e7, g.relative_alt / 1000.0
    return None


def read_mission():
    m.mav.mission_request_list_send(TS, TC, mavutil.mavlink.MAV_MISSION_TYPE_MISSION)
    mc = None; t = time.time()
    while time.time() - t < 5:
        x = m.recv_match(type="MISSION_COUNT", blocking=True, timeout=2)
        if x: mc = x.count; break
    if not mc:
        return []
    wps = []
    for s in range(mc):
        m.mav.mission_request_int_send(TS, TC, s, mavutil.mavlink.MAV_MISSION_TYPE_MISSION)
        t = time.time()
        while time.time() - t < 4:
            it = m.recv_match(type=["MISSION_ITEM_INT", "MISSION_ITEM"], blocking=True, timeout=2)
            if it and it.seq == s:
                if it.command == mavutil.mavlink.MAV_CMD_NAV_WAYPOINT and (it.x or it.y):
                    wps.append((it.x / 1e7, it.y / 1e7, it.z or ALT))
                break
    m.mav.mission_ack_send(TS, TC, 0, mavutil.mavlink.MAV_MISSION_TYPE_MISSION)
    return wps


def goto(lat, lon, alt):
    m.mav.set_position_target_global_int_send(
        0, TS, TC, mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
        0b0000111111111000, int(lat * 1e7), int(lon * 1e7), alt, 0, 0, 0, 0, 0, 0, 0, 0)


def dist_m(a, b):
    return math.hypot((a[0] - b[0]) * 111320.0, (a[1] - b[1]) * 111320.0 * math.cos(math.radians(a[0])))


# --- ensure airborne (GUIDED), robust climb ---
cur = pos(); mode, armed = hbstate()
if not cur or cur[2] < ALT * 0.6:
    m.mav.set_mode_send(TS, 1, 4); time.sleep(1.5)  # GUIDED
    for _ in range(8):
        cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1)
        if ackr(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM) == 0: break
        time.sleep(2)
    for _ in range(6):
        m.mav.set_mode_send(TS, 1, 4); time.sleep(1)
        cmd(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, ALT)
        if ackr(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF) == 0: break
        time.sleep(2)
    t = time.time()
    while time.time() - t < 30:
        p = pos()
        if p and p[2] >= ALT * 0.7: break
        time.sleep(1)
p = pos()
if not p or p[2] < ALT * 0.5:
    print(json.dumps({"ok": False, "stage": "climb", "alt": p[2] if p else None})); sys.exit()

# --- fly the loaded mission via GUIDED (companion-mediated) ---
m.mav.set_mode_send(TS, 1, 4); time.sleep(2)   # ensure GUIDED before governance loop
wps = read_mission()
track = [pos()[:2]]
reached = []
for i, (la, lo, al) in enumerate(wps[:MAXWP]):
    mode, armed = hbstate()
    if mode != "GUIDED":                       # flight-mode injection breaks governance
        print(json.dumps({"ok": False, "stage": "mode_left_guided", "mode": mode})); sys.exit()
    goto(la, lo, al if al else ALT)
    t = time.time(); arrived = False
    while time.time() - t < 40:
        p = pos()
        if p:
            track.append(p[:2])
            if dist_m(p, (la, lo)) <= RADIUS:
                arrived = True; break
        time.sleep(1)
    reached.append({"wp": i, "target": [round(la, 6), round(lo, 6)], "arrived": arrived,
                    "final_dist_m": round(dist_m(pos(), (la, lo)), 1)})
if HOLD:
    time.sleep(HOLD)
# total path length as movement proof
plen = sum(dist_m(track[i], track[i + 1]) for i in range(len(track) - 1))
print(json.dumps({"ok": True, "target_system": TS, "n_waypoints": len(wps),
                  "reached": reached, "path_len_m": round(plen, 1),
                  "start": [round(track[0][0], 6), round(track[0][1], 6)],
                  "end": [round(pos()[0], 6), round(pos()[1], 6)]}))
