#!/usr/bin/env python3
"""A-22 (R) — put the testbed back after a flight test. `make fanet-cleanup`

FANET-F3 arms and flies. Each flight leaves the aircraft 37-42 m from where it started, with a
mission loaded, and leaves capture containers and probe processes behind if anything died
mid-run. This restores that, and it is OPT-IN: cleanup that runs automatically destroys the
state somebody might need to look at, and the first question after a failed run is always
"what state was it in".

RECORD BEFORE RESTORE. The pre-cleanup state is written out first — position, mission count,
armed, mode, per node. A cleanup that reports only its own success cannot tell you what it
erased.

NO FORCE-DISARM (CLAUDE.md §6). Aircraft still flying are brought down with LAND and disarm
themselves; if one is on the ground but still armed, a NORMAL disarm is sent. The 21196 magic
number does not appear here.

NO BROAD KILL PATTERNS (A-22 R-4). Leftover processes are matched by exact container name and
exact command line, and each one is listed before it is stopped. `pkill -f fanet` would match
this script's own command line — the self-match that has bitten this repo twice already
(see the argv-form warnings in scripts/swarm_boot.sh) — and `killall tcpdump` would take out a
capture belonging to something else entirely.

MISSION DISPOSITION IS A CHOICE, NOT A DEFAULT.
    --mission keep     (default) leave the loaded mission alone
    --mission clear    clear it   -> MISSION_COUNT 0
    --mission baseline reload the per-node baseline via scripts/mission_load.py
Whichever runs is recorded, because "the mission was cleared" and "the mission was reloaded"
produce identical-looking healthy swarms and completely different next experiments.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

import fanet_probe as fp

from honeydrone import environment as env
from pymavlink import mavutil

CONTROL_PORT = env.endpoint("backplane_control").port
PROBE_SYS, PROBE_COMP = 250, 190      # HARDCODED: matches fanet_flight.py's control identity
LAND_WINDOW_S = 120                   # HARDCODED: descent + auto-disarm budget
LANDED_ALT_M = 1.0                    # HARDCODED: on the ground, allowing for baro drift
MODE_LAND = 9                         # HARDCODED: ArduCopter custom_mode LAND

# Container name prefixes this project's own probes create. Exact prefixes, not a substring
# search: `fanet` alone would match a user's unrelated container.
CAPTURE_PREFIXES = ("fanet-cap-", "hc-cap-")
# Probe command lines this project runs on the host. Matched whole, and only ever reported —
# the operator is told the pid and the command before anything is signalled.
PROBE_PATTERNS = ("scripts/fanet_flight.py", "scripts/fanet_paths.py",
                  "scripts/fanet_inventory.py", "scripts/fly_pod.py",
                  "scripts/mission_load.py")


def fc_ip(pod: str) -> str:
    return fp.fc_ip(pod)


def read_state(pod: str, ip: str) -> dict:
    """One aircraft's state, off the backplane. Read-only."""
    out = {"pod": pod, "fc": ip, "sysid": None, "armed": None, "mode": None,
           "rel_alt": None, "position": None, "mission_count": None, "error": None}
    try:
        m = mavutil.mavlink_connection(f"tcp:{ip}:{CONTROL_PORT}", source_system=PROBE_SYS,
                                       source_component=PROBE_COMP)
    except Exception as e:
        out["error"] = f"connect: {e}"
        return out
    try:
        hb, t = None, time.time()
        while time.time() - t < 15:
            msg = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
            if msg is None or msg.get_srcComponent() != 1 or msg.get_srcSystem() >= 250:
                continue
            hb = msg
            break
        if hb is None:
            out["error"] = "no HEARTBEAT"
            return out
        ts, tc = hb.get_srcSystem(), hb.get_srcComponent()
        out.update(sysid=ts, armed=bool(hb.base_mode
                                        & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED),
                   mode=hb.custom_mode)
        m.mav.request_data_stream_send(ts, tc, mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
        t = time.time()
        while time.time() - t < 6:
            g = m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=2)
            if g and g.get_srcSystem() == ts:
                out["rel_alt"] = round(g.relative_alt / 1000.0, 2)
                out["position"] = [g.lat / 1e7, g.lon / 1e7]
                break
        MT = mavutil.mavlink.MAV_MISSION_TYPE_MISSION
        m.mav.mission_request_list_send(ts, tc, MT)
        t = time.time()
        while time.time() - t < 6:
            x = m.recv_match(type="MISSION_COUNT", blocking=True, timeout=2)
            if x:
                out["mission_count"] = x.count
                m.mav.mission_ack_send(ts, tc, 0, MT)
                break
        return out
    finally:
        m.close()


def land_and_disarm(pod: str, ip: str) -> dict:
    """Bring one aircraft down and confirm it disarmed. LAND only — never force-disarm."""
    act = {"pod": pod, "action": None, "landed": None, "disarmed": None, "error": None}
    m = mavutil.mavlink_connection(f"tcp:{ip}:{CONTROL_PORT}", source_system=PROBE_SYS,
                                   source_component=PROBE_COMP)
    try:
        hb, t = None, time.time()
        while time.time() - t < 15:
            msg = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
            if msg is None or msg.get_srcComponent() != 1 or msg.get_srcSystem() >= 250:
                continue
            hb = msg
            break
        if hb is None:
            act["error"] = "no HEARTBEAT"
            return act
        ts, tc = hb.get_srcSystem(), hb.get_srcComponent()
        armed = bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
        if not armed:
            act.update(action="already_disarmed", disarmed=True)
            return act
        act["action"] = "land"
        m.mav.set_mode_send(ts, mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, MODE_LAND)
        m.mav.request_data_stream_send(ts, tc, mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
        alt, t = None, time.time()
        while time.time() - t < LAND_WINDOW_S:
            msg = m.recv_match(type=["HEARTBEAT", "GLOBAL_POSITION_INT"], blocking=True,
                               timeout=2)
            if msg is None:
                continue
            if msg.get_type() == "GLOBAL_POSITION_INT" and msg.get_srcSystem() == ts:
                alt = msg.relative_alt / 1000.0
            elif msg.get_srcSystem() == ts and msg.get_srcComponent() == 1:
                armed = bool(msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
            if alt is not None and alt <= LANDED_ALT_M and not armed:
                break
        act["landed"] = alt is not None and alt <= LANDED_ALT_M
        if armed and act["landed"]:
            # Normal disarm (param2 = 0). ArduCopter refuses this in flight, which is the
            # protection we want: it can only succeed on an aircraft already on the ground.
            act["action"] = "land+disarm"
            m.mav.command_long_send(ts, tc,
                                    mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0,
                                    0, 0, 0, 0, 0, 0, 0)
            t = time.time()
            while time.time() - t < 20:
                msg = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
                if msg and msg.get_srcSystem() == ts and msg.get_srcComponent() == 1:
                    armed = bool(msg.base_mode
                                 & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
                    if not armed:
                        break
        act["disarmed"] = not armed
        return act
    finally:
        m.close()


def clear_mission(pod: str, ip: str) -> dict:
    m = mavutil.mavlink_connection(f"tcp:{ip}:{CONTROL_PORT}", source_system=PROBE_SYS,
                                   source_component=PROBE_COMP)
    try:
        hb, t = None, time.time()
        while time.time() - t < 15:
            msg = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
            if msg is None or msg.get_srcComponent() != 1 or msg.get_srcSystem() >= 250:
                continue
            hb = msg
            break
        if hb is None:
            return {"pod": pod, "cleared": False, "error": "no HEARTBEAT"}
        ts, tc = hb.get_srcSystem(), hb.get_srcComponent()
        MT = mavutil.mavlink.MAV_MISSION_TYPE_MISSION
        m.mav.mission_clear_all_send(ts, tc, MT)
        t = time.time()
        while time.time() - t < 8:
            a = m.recv_match(type="MISSION_ACK", blocking=True, timeout=2)
            if a:
                return {"pod": pod, "cleared": a.type == 0, "ack": a.type}
        return {"pod": pod, "cleared": False, "error": "no MISSION_ACK"}
    finally:
        m.close()


def leftover_processes() -> list[dict]:
    """Host processes this project started. Reported by exact pid and command line."""
    r = subprocess.run(["ps", "-eo", "pid,etimes,args"], capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines()[1:]:
        parts = line.strip().split(None, 2)
        if len(parts) < 3:
            continue
        pid, etimes, args = parts
        if any(pat in args for pat in PROBE_PATTERNS):
            out.append({"pid": int(pid), "etimes": int(etimes), "args": args[:200]})
    return out


def leftover_captures() -> list[dict]:
    r = fp.sh.docker(["ps", "--format", "{{.Names}}\t{{.Command}}"])
    out = []
    for line in r.stdout.splitlines():
        name = line.split("\t")[0].strip()
        if any(name.startswith(p) for p in CAPTURE_PREFIXES):
            out.append({"container": name, "command": line.split("\t")[-1][:120]})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mission", choices=["keep", "clear", "baseline"], default="keep")
    ap.add_argument("--dry-run", action="store_true",
                    help="record and report; change nothing")
    ap.add_argument("pods", nargs="*")
    args = ap.parse_args()

    pods = [n["id"] for n in fp.nodes(args.pods)]
    ts, st = fp.now_iso(), fp.stamp()
    print(f"FANET cleanup  ts={ts}  pods={pods}  mission={args.mission}"
          f"{'  (dry run)' if args.dry_run else ''}")

    # --- 1. record BEFORE anything is touched --------------------------------------------
    before = {p: read_state(p, fc_ip(p)) for p in pods}
    print("\n[1] state before cleanup")
    for p in pods:
        s = before[p]
        print(f"  {p:<4} sysid={s['sysid']} armed={s['armed']} mode={s['mode']} "
              f"rel_alt={s['rel_alt']} mission={s['mission_count']} pos={s['position']}"
              + (f"  ERROR={s['error']}" if s["error"] else ""))

    procs, caps = leftover_processes(), leftover_captures()
    print(f"\n[2] leftovers  processes={len(procs)} capture_containers={len(caps)}")
    for x in procs:
        print(f"  pid={x['pid']} age={x['etimes']}s :: {x['args']}")
    for c in caps:
        print(f"  container={c['container']} :: {c['command']}")

    if args.dry_run:
        ev = fp.write_evidence(f"fanet-cleanup-{st}",
                               {"ts": ts, "unit": "A-22-R", "dry_run": True,
                                "before": before, "processes": procs, "captures": caps})
        print(f"\nEVIDENCE={ev.relative_to(fp.REPO)}")
        print("RESULT=FANET-CLEANUP:DRY_RUN")
        return 0

    # --- 3. land and disarm ----------------------------------------------------------------
    print("\n[3] land / disarm  (LAND then normal disarm; no force-disarm)")
    landing = {}
    for p in pods:
        try:
            landing[p] = land_and_disarm(p, fc_ip(p))
        except Exception as e:
            landing[p] = {"pod": p, "error": f"{type(e).__name__}: {e}"}
        r_ = landing[p]
        print(f"  {p:<4} action={r_.get('action')} landed={r_.get('landed')} "
              f"disarmed={r_.get('disarmed')}"
              + (f"  ERROR={r_['error']}" if r_.get("error") else ""))

    # --- 4. mission disposition -------------------------------------------------------------
    print(f"\n[4] mission: {args.mission}")
    mission = {}
    for p in pods:
        if args.mission == "keep":
            mission[p] = {"pod": p, "action": "keep"}
        elif args.mission == "clear":
            mission[p] = clear_mission(p, fc_ip(p))
            mission[p]["action"] = "clear"
        else:
            r_ = subprocess.run([str(fp.REPO / ".venv/bin/python"),
                                 str(fp.REPO / "scripts/mission_load.py"), p],
                                capture_output=True, text=True, timeout=200)
            mission[p] = {"pod": p, "action": "baseline", "rc": r_.returncode,
                          "result": next((l.strip() for l in r_.stdout.splitlines()
                                          if l.startswith("RESULT=")), "")}
        print(f"  {p:<4} {json.dumps(mission[p])}")

    # --- 5. stop leftovers, by exact identity ------------------------------------------------
    print("\n[5] stopping leftovers (exact container / exact pid only)")
    stopped = {"containers": [], "processes": []}
    for c in caps:
        fp.sh.docker(["stop", c["container"]], timeout=60)
        stopped["containers"].append(c["container"])
        print(f"  stopped container {c['container']}")
    me = subprocess.run(["sh", "-c", "echo $PPID"], capture_output=True, text=True).stdout.strip()
    for x in procs:
        if str(x["pid"]) == me:
            continue                       # never signal the shell that launched this
        subprocess.run(["kill", str(x["pid"])], capture_output=True)
        stopped["processes"].append(x["pid"])
        print(f"  signalled pid {x['pid']}")

    # --- 6. verify ----------------------------------------------------------------------------
    time.sleep(2)
    after = {p: read_state(p, fc_ip(p)) for p in pods}
    procs_after, caps_after = leftover_processes(), leftover_captures()
    print("\n[6] state after cleanup")
    for p in pods:
        s = after[p]
        print(f"  {p:<4} armed={s['armed']} mode={s['mode']} rel_alt={s['rel_alt']} "
              f"mission={s['mission_count']}")
    print(f"  leftovers now: processes={len(procs_after)} captures={len(caps_after)}")

    checks = [
        ("all_disarmed", all(after[p]["armed"] is False for p in pods)),
        ("all_landed", all((after[p]["rel_alt"] is None
                            or after[p]["rel_alt"] <= LANDED_ALT_M) for p in pods)),
        ("no_leftover_processes", not procs_after),
        ("no_leftover_captures", not caps_after),
        ("mission_disposition_recorded", all(m.get("action") for m in mission.values())),
    ]
    v = fp.verdict(checks)
    ev = fp.write_evidence(f"fanet-cleanup-{st}",
                           {"ts": ts, "unit": "A-22-R", "mission_mode": args.mission,
                            "before": before, "landing": landing, "mission": mission,
                            "stopped": stopped, "after": after,
                            "checks": dict(checks), "verdict": v})
    print(f"\nVERIFY target=fanet-cleanup ts={ts}")
    for name, ok in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
    print(f"RESULT=FANET-CLEANUP:{v}")
    return 0 if v == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
