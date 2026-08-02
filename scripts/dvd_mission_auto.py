#!/usr/bin/env python3
"""Upload a designed mission to THIS pod's FC, fly it in AUTO, and MEASURE the baseline.

Runs INSIDE a companion, talks to the pod's FC via mavlink-routerd TCP on localhost:5760.
Latches a VEHICLE heartbeat (not the router sys255). Standard MAVLink mission handshake:
MISSION_COUNT -> per-seq MISSION_REQUEST(_INT) -> MISSION_ITEM_INT -> MISSION_ACK, then AUTO.

Emits one JSON object on stdout with the measured baseline (two clocks: wall + seq axis).
No swarm/attack/deception logic. ArduPilot remains flight authority.

Usage (inside companion):
  dvd_mission_auto.py --file /tmp/wp.txt --alt 3 --measure 120
"""
import argparse, json, math, sys, time
from pymavlink import mavutil


def read_waypoints(path):
    wps = []
    for line in open(path):
        line = line.strip()
        if not line:
            continue
        lat, lon, alt = map(float, line.split(","))
        wps.append((lat, lon, alt))
    return wps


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
            return True
    return False


def cmd_long(m, cmd, *p):
    p = list(p) + [0] * (7 - len(p))
    m.mav.command_long_send(m.target_system, m.target_component, cmd, 0, *p)


def ack(m, cmd, timeout=8):
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="COMMAND_ACK", blocking=True, timeout=2)
        if msg and msg.command == cmd:
            return msg.result
    return None


def pos(m, timeout=10):
    # mesh routes other pods' telemetry through this link; filter to our sysid.
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=2)
        if msg and msg.get_srcSystem() == m.target_system:
            return msg.lat / 1e7, msg.lon / 1e7, msg.relative_alt / 1000.0
    return None


def is_armed(m, timeout=6):
    t0 = time.time()
    while time.time() - t0 < timeout:
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
        if hb and hb.get_srcSystem() == m.target_system:
            return bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
    return None


def upload_mission(m, wps, timeout=40):
    m.waypoint_clear_all_send()
    time.sleep(0.5)
    m.mav.mission_count_send(m.target_system, m.target_component, len(wps))
    t0 = time.time()
    sent = set()
    while time.time() - t0 < timeout and len(sent) < len(wps):
        req = m.recv_match(type=["MISSION_REQUEST", "MISSION_REQUEST_INT"],
                           blocking=True, timeout=3)
        if req is None:
            continue
        i = req.seq
        lat, lon, alt = wps[i]
        m.mav.mission_item_int_send(
            m.target_system, m.target_component, i,
            mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
            mavutil.mavlink.MAV_CMD_NAV_WAYPOINT, 0, 0, 0, 0, 0, 0,
            int(lat * 1e7), int(lon * 1e7), alt)
        sent.add(i)
    # ack
    t0 = time.time()
    while time.time() - t0 < 10:
        a = m.recv_match(type="MISSION_ACK", blocking=True, timeout=2)
        if a is not None:
            return a.type == mavutil.mavlink.MAV_MISSION_ACCEPTED, a.type, len(sent)
    return False, None, len(sent)


def mindist_to_circuit(lat, lon, wps, lat0):
    best = 1e9
    for wlat, wlon, _ in wps:
        dn = (lat - wlat) * 111320.0
        de = (lon - wlon) * 111320.0 * math.cos(math.radians(lat0))
        d = math.hypot(dn, de)
        if d < best:
            best = d
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--alt", type=float, default=3.0)
    ap.add_argument("--measure", type=float, default=120.0)
    ap.add_argument("--url", default="tcp:127.0.0.1:5760")
    a = ap.parse_args()
    wps = read_waypoints(a.file)

    m = mavutil.mavlink_connection(a.url, source_system=250, source_component=190)
    rec = {"file": a.file, "planned_count": len(wps), "alt_target": a.alt, "t_wall_start": time.time()}
    if not wait_heartbeat(m):
        rec["error"] = "no heartbeat"; print(json.dumps(rec)); return 2
    rec["sysid"] = m.target_system

    # settle EKF/GPS
    t0 = time.time()
    while time.time() - t0 < 60:
        p = pos(m, timeout=3)
        if p and abs(p[0]) > 0.0001:
            break
    start = pos(m, timeout=10)
    if not start:
        rec["error"] = "no position"; print(json.dumps(rec)); return 2
    lat0 = start[0]

    # upload
    ok, atype, nsent = upload_mission(m, wps)
    rec["upload_ok"] = ok; rec["ack_type"] = atype; rec["items_sent"] = nsent
    if not ok:
        rec["error"] = "mission upload failed"; print(json.dumps(rec)); return 3

    # GUIDED -> arm -> takeoff
    m.set_mode_apm("GUIDED"); time.sleep(1.5)
    armed = bool(is_armed(m))
    for _ in range(0 if armed else 30):
        cmd_long(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1)
        if ack(m, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 3) == mavutil.mavlink.MAV_RESULT_ACCEPTED:
            armed = True; break
        time.sleep(2)
    if not armed:
        rec["error"] = "arm rejected"; print(json.dumps(rec)); return 3
    rec["armed"] = True

    r = None
    for _ in range(10):
        m.set_mode_apm("GUIDED"); time.sleep(1.0)
        cmd_long(m, mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, a.alt)
        r = ack(m, mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 6)
        if r == mavutil.mavlink.MAV_RESULT_ACCEPTED:
            break
        time.sleep(3)
    if r != mavutil.mavlink.MAV_RESULT_ACCEPTED:
        rec["error"] = "takeoff rejected"; print(json.dumps(rec)); return 4
    t0 = time.time()
    while time.time() - t0 < 60:
        p = pos(m, timeout=3)
        if p and p[2] >= a.alt * 0.85:
            break
    rec["takeoff_alt"] = round((pos(m, 5) or (0, 0, -1))[2], 2)

    # AUTO
    m.set_mode_apm("AUTO"); time.sleep(1.0)

    # measure window
    t0 = time.time()
    seq_series = []          # (t, seq)
    alt_series = []          # rel_alt
    dev_series = []          # deviation from circuit (m)
    gpi_times = []           # GLOBAL_POSITION_INT arrival times
    vfr_times = []           # VFR_HUD arrival times
    mode_changes = []
    last_mode = "AUTO"
    while time.time() - t0 < a.measure:
        msg = m.recv_match(blocking=True, timeout=1)
        if not msg:
            continue
        if msg.get_srcSystem() != m.target_system:
            continue
        tt = time.time() - t0
        typ = msg.get_type()
        if typ == "MISSION_CURRENT":
            seq_series.append((round(tt, 2), msg.seq))
        elif typ == "GLOBAL_POSITION_INT":
            gpi_times.append(tt)
            la, lo, al = msg.lat / 1e7, msg.lon / 1e7, msg.relative_alt / 1000.0
            alt_series.append(al)
            dev_series.append((tt, mindist_to_circuit(la, lo, wps, lat0)))
        elif typ == "VFR_HUD":
            vfr_times.append(tt)
        elif typ == "HEARTBEAT" and msg.get_srcSystem() == m.target_system:
            try:
                mn = mavutil.mode_string_v10(msg)
            except Exception:
                mn = str(msg.custom_mode)
            if mn != last_mode:
                mode_changes.append((round(tt, 2), mn)); last_mode = mn

    def stats(xs):
        if not xs:
            return None
        return {"n": len(xs), "min": round(min(xs), 3), "max": round(max(xs), 3),
                "mean": round(sum(xs) / len(xs), 3)}

    def period(ts):
        if len(ts) < 3:
            return None
        d = [ts[i + 1] - ts[i] for i in range(len(ts) - 1)]
        return {"n": len(ts), "mean_period_s": round(sum(d) / len(d), 4),
                "hz": round((len(d)) / (ts[-1] - ts[0]), 3) if ts[-1] > ts[0] else None}

    seqs = [s for _, s in seq_series]
    rec["seq_first"] = seqs[0] if seqs else None
    rec["seq_last"] = seqs[-1] if seqs else None
    rec["seq_distinct"] = sorted(set(seqs))
    rec["seq_max_reached"] = max(seqs) if seqs else None
    # advance rate: distinct seq transitions per second
    trans = 0
    for i in range(1, len(seq_series)):
        if seq_series[i][1] != seq_series[i - 1][1]:
            trans += 1
    dur = seq_series[-1][0] - seq_series[0][0] if len(seq_series) > 1 else 0
    rec["seq_advance_per_s"] = round(trans / dur, 4) if dur > 0 else None
    rec["seq_transitions"] = trans
    rec["measure_dur_s"] = round(time.time() - t0, 1)
    rec["alt_hold"] = stats(alt_series)
    # Trajectory deviation: raw (includes takeoff->circuit transit) and settled
    # (steady-state circuit following, i.e. after the vehicle first arrives within 3 m
    # of the planned circuit). The settled band is the real baseline for compromise gating.
    devs = [d for _, d in dev_series]
    rec["trajectory_dev_m_raw"] = stats(devs)
    arrived_t = None
    for tt2, d in dev_series:
        if d < 3.0:
            arrived_t = tt2
            break
    settled = [d for tt2, d in dev_series if arrived_t is not None and tt2 >= arrived_t]
    rec["arrived_t_s"] = round(arrived_t, 1) if arrived_t is not None else None
    rec["trajectory_dev_m_settled"] = stats(settled)
    rec["gpi_telemetry"] = period(sorted(gpi_times))
    rec["vfr_telemetry"] = period(sorted(vfr_times))
    rec["mode_changes"] = mode_changes
    rec["final_mode"] = last_mode
    rec["t_wall_end"] = time.time()
    print(json.dumps(rec))
    return 0


if __name__ == "__main__":
    sys.exit(main())
