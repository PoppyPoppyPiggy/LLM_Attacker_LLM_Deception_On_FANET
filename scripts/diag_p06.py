#!/usr/bin/env python3
"""P-06 — AUTO horizontal movement probe (ALGORITHMS.md P-06, GATE). `make diag-p06 POD=md2`

Answers ONE question: does upstream DVD's flight-state sequence actually move the airframe
horizontally, and by how many metres?

WHAT CHANGED AFTER THE FIRST ATTEMPT
The first version re-implemented the MAVLink sequence itself and measured 0 m. That was not a
mobility finding — it was a violation of DESIGN §7 (corrected 2026-08-07) and of R1: DVD
already implements the five flight states as `stages/` scripts, so takeoff and flight are
OBTAINED BY RUNNING THOSE SCRIPTS, not by writing our own sequence. Re-implementing it also
weakened the VALIDITY §2-1 node-fidelity argument, which rests on running the real service.

  Arm & Takeoff     -> stages/arm-and-takeoff.py   (GUIDED -> arm -> MAV_CMD_NAV_TAKEOFF)
  Autopilot Flight  -> stages/autopilot-flight.py  (NAV_WAYPOINT mission -> set_mode_auto)

The second stage is what the old DESIGN text described in isolation; it only works on an
ALREADY AIRBORNE vehicle, which is why the standalone version could never arm
("Arm: AUTO mode not armable").

PER-POD TARGETING WITHOUT TOUCHING SCRIPT LOGIC
upstream is a single drone and its scripts hardcode `udp:0.0.0.0:14550` — on this swarm that
socket carries all five vehicles at once (measured: srcSystem {1,2,3,4,5}). The OVL-4 overlay
(PATCH_MANIFEST DVD-P0-006) already exposes `DVD_STAGE_MAVLINK` and `DVD_MISSION_FILE`, so the
pod is chosen by pointing the connection at ONE companion's ingress. No new patch, and the
control flow inside the scripts is untouched — only target selection, as DESIGN §7 requires.

WHO TRIGGERS IT
The harness, acting as the GCS operator. DESIGN §7: flight-state transitions are NOT attacker
actions and must never enter config/attacker_actions.yaml. Flight is background; the attacker
works on top of it.

MEASUREMENT
Position is read from the FC backplane tcp:<fc>:5763 — out-of-band, not the attack path, not
the scripts' own report. Termination is LAND (force-disarm is forbidden, CLAUDE.md §1-6).
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import shlex
import subprocess
import sys
import time

import yaml

from _paths import LOGS, SWARM_NODES_YAML, rel

try:
    from pymavlink import mavutil
except ImportError as e:
    raise SystemExit(f"FAILED: pymavlink unavailable ({e}). Run `make venv`.") from e

GCS = "swarm-gcs"          # HARDCODED: harness/GCS-operator container (swarm_nodes.yaml gcs.id)
FC_PORT = 5763             # HARDCODED: SITL serial2 TCP = out-of-band verification channel
COMPANION_PORT = 5760      # HARDCODED: companion mavlink-router ingress (protocol)
STAGES = "/opt/dvd-stages"  # mount of dvd/overlay/ground-control-station/stages
MISSIONS = "/opt/dvd-missions"
POLL_S = 120               # HARDCODED: observation window after the flight stage
MODE_LAND = 9              # HARDCODED: ArduCopter custom mode LAND
MOVE_THRESHOLD_M = 5.0     # HARDCODED: above GPS noise, far below a mission leg


def _docker(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    if subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
        return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)
    cmd = "docker " + " ".join(shlex.quote(a) for a in args)
    return subprocess.run(["sg", "docker", "-c", cmd], capture_output=True, text=True,
                          timeout=timeout)


def haversine_m(a_lat, a_lon, b_lat, b_lon) -> float:
    """Horizontal great-circle distance. Altitude is excluded on purpose: 'it took off' and
    'it travelled' are precisely the two outcomes this probe must tell apart."""
    R = 6371000.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = math.radians(b_lat - a_lat), math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(h)))


def fc_link(ip: str):
    m = mavutil.mavlink_connection(f"tcp:{ip}:{FC_PORT}", source_system=250)
    if m.wait_heartbeat(timeout=20) is None:
        raise SystemExit(f"FAILED: no HEARTBEAT on verification channel {ip}:{FC_PORT}")
    m.mav.request_data_stream_send(m.target_system, m.target_component,
                                   mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
    return m


def position(m, timeout=8):
    t0 = time.time()
    while time.time() - t0 < timeout:
        msg = m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=3)
        if msg and msg.get_srcSystem() == m.target_system:
            return msg.lat / 1e7, msg.lon / 1e7, msg.relative_alt / 1000.0
    return None


def wait_ready(m, timeout=90) -> dict:
    """GPS fix + a real position before anything is treated as a baseline. Sampling before EKF
    convergence would measure every later distance from a fictional origin."""
    t0, fix, sats = time.time(), 0, 0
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


def write_mission(pod: str, lat: float, lon: float, alt: float, legs) -> str:
    """Per-pod waypoint file in upstream's own 'lat,lon,alt' format, written under logs/missions
    (bind-mounted read-only into the GCS). Choosing WHICH waypoints is target selection, not a
    change to how autopilot-flight.py uploads them."""
    d = LOGS / "missions"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{pod}.txt"
    rows = []
    for dn, de in legs:
        rows.append(f"{lat + dn / 111320.0:.7f},"
                    f"{lon + de / (111320.0 * math.cos(math.radians(lat))):.7f},{alt}")
    p.write_text("\n".join(rows) + "\n")
    return f"{MISSIONS}/{pod}.txt"


def run_stage(script: str, conn: str, mission: str | None = None) -> dict:
    """Invoke an upstream stage script inside the GCS with the target selected by env."""
    env = ["-e", f"DVD_STAGE_MAVLINK={conn}"]
    if mission:
        env += ["-e", f"DVD_MISSION_FILE={mission}"]
    r = _docker(["exec", *env, GCS, "python3", f"{STAGES}/{script}"])
    return {"script": script, "conn": conn, "rc": r.returncode,
            "stdout": r.stdout.strip().splitlines()[-6:],
            "stderr": r.stderr.strip().splitlines()[-4:]}


def run_once(pod: str, fc_ip: str, comp_ip: str, home, run_idx: int) -> dict:
    rec: dict = {"run": run_idx}
    m = fc_link(fc_ip)
    rec["readiness"] = wait_ready(m)
    if not rec["readiness"]["ready"]:
        rec["result"] = f"FAILED: FC not position-ready — {rec['readiness']}"
        m.close()
        return rec

    base = position(m)
    if base is None:
        rec["result"] = "FAILED: no GLOBAL_POSITION_INT before flight"
        m.close()
        return rec
    b_lat, b_lon, _ = base
    rec["home_observed"] = {"lat": b_lat, "lon": b_lon}

    conn = f"tcp:{comp_ip}:{COMPANION_PORT}"
    # A square ~200 m on a side at 30 m. Not tuned to any radio range — the link model is
    # undecided (S3); this probe only asks whether the airframe translates at all.
    mission = write_mission(pod, b_lat, b_lon, 30.0, [(200, 0), (200, 200), (0, 200), (0, 0)])

    rec["stage_takeoff"] = run_stage("arm-and-takeoff.py", conn)
    rec["stage_flight"] = run_stage("autopilot-flight.py", conn, mission)

    samples, max_h, max_alt = [], 0.0, 0.0
    t0 = time.time()
    while time.time() - t0 < POLL_S:
        p = position(m, timeout=4)
        if p is None:
            continue
        lat, lon, alt = p
        d = haversine_m(b_lat, b_lon, lat, lon)
        max_h, max_alt = max(max_h, d), max(max_alt, alt)
        samples.append({"t": round(time.time() - t0, 1), "horiz_m": round(d, 1),
                        "rel_alt": round(alt, 1)})

    rec["samples_n"] = len(samples)
    rec["track"] = samples[::10]          # decimated for the evidence file
    rec["max_horizontal_m"] = round(max_h, 1)
    rec["max_rel_alt_m"] = round(max_alt, 1)

    m.mav.command_long_send(m.target_system, m.target_component,
                            mavutil.mavlink.MAV_CMD_DO_SET_MODE, 0,
                            mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, MODE_LAND,
                            0, 0, 0, 0, 0)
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
    bp = cfg["networks"]["backplane_prefix"]
    fc_ip = f"{bp}.{node['index']}.2"
    comp_ip = f"10.31.100.{10 + node['index']}"

    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    LOGS.mkdir(exist_ok=True)
    ev = LOGS / f"p06-{a.pod}-{datetime.datetime.now():%Y%m%dT%H%M%S}.json"

    runs = []
    for i in range(1, a.repeat + 1):
        print(f"--- run {i}/{a.repeat} pod={a.pod} fc={fc_ip}:{FC_PORT} target={comp_ip} ---")
        r = run_once(a.pod, fc_ip, comp_ip, None, i)
        runs.append(r)
        for k in ("stage_takeoff", "stage_flight"):
            s = r.get(k)
            if s:
                print(f"  {s['script']:24} rc={s['rc']} {s['stdout'][-1] if s['stdout'] else ''}")
        print(f"  max_horizontal_m={r.get('max_horizontal_m')} "
              f"max_rel_alt_m={r.get('max_rel_alt_m')} samples={r.get('samples_n')}")
        if str(r.get("result", "")).startswith("FAILED"):
            print(f"  {r['result']}")
        if i < a.repeat:
            subprocess.run(["bash", "scripts/swarm_boot.sh", a.pod],
                           capture_output=True, text=True, timeout=300)

    ev.write_text(json.dumps({"ts": ts, "pod": a.pod, "fc": fc_ip, "target": comp_ip,
                              "runs": runs}, indent=2))

    hs = [r.get("max_horizontal_m", 0.0) for r in runs]
    alts = [r.get("max_rel_alt_m", 0.0) for r in runs]
    tk = [r.get("stage_takeoff", {}).get("rc") for r in runs]
    fl = [r.get("stage_flight", {}).get("rc") for r in runs]
    moved = [h for h in hs if h >= MOVE_THRESHOLD_M]

    print()
    print(f"VERIFY target=diag-p06 ts={ts}")
    print(f"pod={a.pod} method=upstream stages/ scripts (NOT re-implemented)")
    print(f"target_selection=DVD_STAGE_MAVLINK={comp_ip}:{COMPANION_PORT} "
          f"(OVL-4 DVD-P0-006; script logic untouched)")
    print(f"position_source=backplane tcp:{fc_ip}:{FC_PORT} (verification, not attack path)")
    print(f"arm-and-takeoff.py rc={tk}")
    print(f"autopilot-flight.py rc={fl}")
    print(f"max_horizontal_m={hs}")
    print(f"max_rel_alt_m={alts}")
    print(f"runs_with_movement(>={MOVE_THRESHOLD_M}m)={len(moved)}/{len(runs)}")
    print(f"EVIDENCE={rel(ev)}")
    if any(rc != 0 for rc in tk + fl if rc is not None):
        print("FINDING=a stage script exited non-zero, so the flight sequence did not complete.")
        print("        This is a STAGE failure, not evidence about mobility. See stdout/stderr")
        print("        in the evidence file for the overlay's reason= enum.")
        print("RESULT=FAIL")
        return 1
    if not moved:
        print("FINDING=stages completed but horizontal movement ~0 m. The prior contrary")
        print("        record stands and DESIGN §7's mobility premise does not hold.")
        print("        STOP and report; do not retry with a different mission shape.")
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
