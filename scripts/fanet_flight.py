#!/usr/bin/env python3
"""FANET-F3 — do the five aircraft actually fly? `make fanet-f3`

    mission upload -> arm -> takeoff -> AUTO -> mission start -> sequence advances
                   -> the aircraft actually moves -> LAND -> disarmed

WHAT COUNTS AS FLIGHT, AND WHAT DOES NOT
An accepted command is not a flight. `MAV_RESULT_ACCEPTED` and `MISSION_ACK` were both present
in the P-06 runs that never moved a metre, so every criterion here is a state the vehicle
reached, read back from its own telemetry:

    armed            HEARTBEAT base_mode carries MAV_MODE_FLAG_SAFETY_ARMED
    target altitude  GLOBAL_POSITION_INT relative_alt >= 70% of the commanded altitude
    AUTO             HEARTBEAT custom_mode == AUTO, while armed
    sequence moved   MISSION_CURRENT seq > 0    <- the exact thing P-06 could not achieve
    really moved     GLOBAL_POSITION_INT horizontal distance from the mission-start fix
    link alive       HEARTBEAT throughout, with no gap longer than HEARTBEAT_GAP_S
    landed           relative_alt back under LANDED_ALT_M
    disarmed         HEARTBEAT base_mode with the armed flag clear

WHY P-06 FAILED AND WHAT CHANGED HERE
P-06 flew upstream's Stage 4, which uploads NAV_WAYPOINT items only and calls set_mode(AUTO).
ArduCopter will not start a mission on mode change alone, and a mission with no NAV_TAKEOFF at
seq 0 cannot lift the aircraft in AUTO at all — so the vehicle hovered at seq 0 and horizontal
travel was 0.1 m. Two things are different in this unit, and neither is an invention of ours:
`scripts/mission_load.py` already builds seq 0 as NAV_TAKEOFF, and MAV_CMD_MISSION_START is the
command ArduPilot documents for starting a loaded mission. The second one was NOT added on our
own initiative — CAPABILITY §2 recorded it as a user decision, and this unit exists because
that decision was made.

CHANNEL. Everything here runs over the FC backplane (:5763), the channel the repo already uses
for setup and verification. It is reachable only from the host, never from the attack path, so
these results cannot be produced or altered by anything on the attacker's side of the fence —
and on hd1 they are not the honeydrone's answer but the aircraft's.

REUSE, NOT REIMPLEMENTATION. The upload is `scripts/mission_load.py` and the arm/takeoff is
`scripts/fly_pod.py`, both invoked as they stand. Rewriting either here would fork the two
pieces of this sequence that already work, and fly_pod's arm-retry/takeoff-retry loop is the
part P-06 spent two attempts getting right.

NO FORCE-DISARM (CLAUDE.md §6). The aircraft is brought down with LAND and disarms itself; if
it has not disarmed after landing, a NORMAL disarm is sent. The 21196 magic number appears
nowhere in this file.

THIS UNIT CHANGES VEHICLE STATE. It uploads a mission and it flies. Mission counts before and
after are recorded per node, and so is the final position, because a node that ends the run
somewhere other than where it started has changed the swarm's geometry.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import subprocess
import sys
import time

import fanet_probe as fp

from pymavlink import mavutil

SITL_CONTROL = 5763        # HARDCODED: ArduPilot SITL serial2 TCP — the control channel
PROBE_SYS = 250            # HARDCODED: our source_system on the control channel
PROBE_COMP = 190           # HARDCODED: our source_component (matches fly_pod.py)
TAKEOFF_ALT_M = 20.0       # matches the altitude scripts/mission_load.py writes into the mission
ALT_REACHED_FRAC = 0.7     # HARDCODED: fly_pod.py's own airborne criterion, reused
MISSION_WINDOW_S = 150     # HARDCODED: budget for the mission to advance and the vehicle to move
LAND_WINDOW_S = 120        # HARDCODED: budget for descent + auto-disarm
HEARTBEAT_GAP_S = 3.0      # HARDCODED: >2 missed beats at 1 Hz counts as a link interruption
LANDED_ALT_M = 1.0         # HARDCODED: on the ground, allowing for baro drift
MOVED_M = 5.0              # HARDCODED: horizontal travel that cannot be GPS noise (P-06 saw 0.1)
MODE_AUTO = 3              # HARDCODED: ArduCopter custom_mode AUTO
MODE_LAND = 9              # HARDCODED: ArduCopter custom_mode LAND

FC_IP = {"md1": "10.31.1.2", "md2": "10.31.2.2", "md3": "10.31.3.2",
         "md4": "10.31.4.2", "hd1": "10.31.5.2"}      # pod backplane FC addresses


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


class Vehicle:
    """One aircraft on its control channel. Reads state; never infers it from a command ack."""

    def __init__(self, pod: str):
        self.pod = pod
        self.ip = FC_IP[pod]
        self.m = mavutil.mavlink_connection(f"tcp:{self.ip}:{SITL_CONTROL}",
                                            source_system=PROBE_SYS,
                                            source_component=PROBE_COMP)
        self.sysid: int | None = None
        self.comp = 1
        self.last_hb = 0.0
        self.max_hb_gap = 0.0
        self.hb_count = 0

    def close(self):
        try:
            self.m.close()
        except Exception:
            pass

    def _note_hb(self, ts: float):
        if self.last_hb:
            self.max_hb_gap = max(self.max_hb_gap, ts - self.last_hb)
        self.last_hb = ts
        self.hb_count += 1

    def wait_vehicle_heartbeat(self, timeout=20):
        t = time.time()
        while time.time() - t < timeout:
            h = self.m.recv_match(type="HEARTBEAT", blocking=True, timeout=3)
            if h is None:
                continue
            if h.get_srcComponent() != 1 or h.type == mavutil.mavlink.MAV_TYPE_GCS:
                continue
            if not 1 <= h.get_srcSystem() <= 250:
                continue
            self.sysid = h.get_srcSystem()
            self._note_hb(time.time())
            return h
        return None

    def streams(self, rate=4):
        self.m.mav.request_data_stream_send(self.sysid, self.comp,
                                            mavutil.mavlink.MAV_DATA_STREAM_ALL, rate, 1)

    def command(self, cmd, *params):
        p = list(params) + [0] * (7 - len(params))
        self.m.mav.command_long_send(self.sysid, self.comp, cmd, 0, *p)

    def ack(self, cmd, timeout=8):
        """Wait for one command's ack, counting heartbeats while we wait.

        Not counting them here made the link look broken by our own doing: this loop can sit
        for the whole timeout, and every beat that arrives in it used to be discarded, so the
        gap the report attributed to the aircraft was really the gap in our reading of it.
        """
        t = time.time()
        while time.time() - t < timeout:
            a = self.m.recv_match(type=["COMMAND_ACK", "HEARTBEAT"], blocking=True, timeout=2)
            if a is None:
                continue
            if a.get_type() == "HEARTBEAT":
                if a.get_srcSystem() == self.sysid and a.get_srcComponent() == 1:
                    self._note_hb(time.time())
                continue
            if a.command == cmd:
                return a.result
        return None

    def reset_hb(self):
        """Start the link-continuity measurement here. Everything before the mission is setup,
        and a gap inside setup is not 'the link dropped during flight'."""
        self.last_hb = 0.0
        self.max_hb_gap = 0.0
        self.hb_count = 0

    def pump(self, secs: float, state: dict) -> dict:
        """Read telemetry for `secs`, updating `state` in place. This is the only place flight
        facts enter the record — nothing below writes a state it did not see here."""
        end = time.time() + secs
        while time.time() < end:
            msg = self.m.recv_match(blocking=True, timeout=1)
            if msg is None:
                continue
            t = msg.get_type()
            if t == "HEARTBEAT" and msg.get_srcSystem() == self.sysid \
                    and msg.get_srcComponent() == 1:
                self._note_hb(time.time())
                state["armed"] = bool(msg.base_mode
                                      & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
                state["mode"] = msg.custom_mode
                state["modes_seen"].add(msg.custom_mode)
            elif t == "GLOBAL_POSITION_INT" and msg.get_srcSystem() == self.sysid:
                state["rel_alt"] = msg.relative_alt / 1000.0
                state["max_rel_alt"] = max(state["max_rel_alt"], state["rel_alt"])
                state["pos"] = (msg.lat / 1e7, msg.lon / 1e7)
                if state["origin"] is None:
                    state["origin"] = state["pos"]
                state["max_horiz_m"] = max(state["max_horiz_m"],
                                           haversine_m(state["origin"], state["pos"]))
            elif t == "MISSION_CURRENT" and msg.get_srcSystem() == self.sysid:
                state["seq"] = msg.seq
                state["max_seq"] = max(state["max_seq"], msg.seq)
        return state

    def mission_count(self, timeout=6):
        self.m.mav.mission_request_list_send(self.sysid, self.comp,
                                             mavutil.mavlink.MAV_MISSION_TYPE_MISSION)
        t = time.time()
        while time.time() - t < timeout:
            x = self.m.recv_match(type="MISSION_COUNT", blocking=True, timeout=2)
            if x:
                self.m.mav.mission_ack_send(self.sysid, self.comp, 0,
                                            mavutil.mavlink.MAV_MISSION_TYPE_MISSION)
                return x.count
        return None


def with_vehicle(pod: str, fn):
    """Open the control channel, do one thing, close it again.

    Short-lived on purpose: the SITL serial TCP port takes a single client, so anything that
    keeps it open blocks the next stage rather than merely sharing it.
    """
    v = Vehicle(pod)
    try:
        if v.wait_vehicle_heartbeat() is None:
            return None
        v.streams()
        return fn(v)
    finally:
        v.close()


def run_stage(script: str, *argv: str, timeout: int = 200) -> dict:
    """Invoke one of the repo's existing single-purpose stages and keep its verdict line."""
    r = subprocess.run([str(fp.REPO / ".venv/bin/python"), str(fp.REPO / "scripts" / script),
                        *argv], capture_output=True, text=True, timeout=timeout)
    result = next((l.strip() for l in r.stdout.splitlines() if l.startswith("RESULT=")), "")
    payload = {}
    for line in r.stdout.splitlines():
        if line.startswith("result="):
            try:
                payload = json.loads(line[len("result="):])
            except json.JSONDecodeError:
                pass
    return {"script": script, "rc": r.returncode, "result": result, "detail": payload,
            "stderr": r.stderr.strip()[:200]}


def fly(pod: str, alt: float = TAKEOFF_ALT_M) -> dict:
    """The whole sequence for one aircraft. Returns the criteria table, pass or fail."""
    out: dict = {"pod": pod, "fc": FC_IP[pod], "alt_target": alt, "stages": {}, "criteria": {},
                 "started": fp.now_iso()}

    # 1. mission upload — the repo's own uploader, whose seq 0 is NAV_TAKEOFF.
    #
    # THE SUB-STAGES RUN WITH NO CONNECTION OF OURS OPEN. ArduPilot's SITL serial TCP port
    # serves ONE client: holding a socket here while fly_pod.py connects starved it of its own
    # heartbeat, and it reported `stage=heartbeat` — a live aircraft looking dead because the
    # measuring instrument was standing on the wire. So each stage gets the channel to itself,
    # and this unit opens its connection only once both have finished with it.
    out["stages"]["mission_upload"] = run_stage("mission_load.py", pod)
    out["mission_count_before"] = with_vehicle(pod, lambda v: v.mission_count())

    # 2+3. arm and takeoff — fly_pod.py's retry loop, unchanged.
    out["stages"]["arm_takeoff"] = run_stage("fly_pod.py", pod, str(alt))

    v = Vehicle(pod)
    try:
        hb = v.wait_vehicle_heartbeat()
        if hb is None:
            out["error"] = "no vehicle HEARTBEAT on the control channel"
            out["criteria"] = {k: False for k in
                               ("mission_uploaded", "armed", "alt_reached", "auto_mode",
                                "sequence_advanced", "moved_horizontally",
                                "heartbeat_maintained", "landed", "disarmed")}
            return out
        out["sysid"] = v.sysid
        v.streams()

        state = {"armed": None, "mode": None, "modes_seen": set(), "rel_alt": 0.0,
                 "max_rel_alt": 0.0, "pos": None, "origin": None, "max_horiz_m": 0.0,
                 "seq": None, "max_seq": 0}
        v.pump(4, state)
        out["after_takeoff"] = {"armed": state["armed"], "rel_alt": round(state["rel_alt"], 2),
                                "max_rel_alt": round(state["max_rel_alt"], 2)}

        # 4. AUTO. Requested while armed and airborne, which is the order ArduCopter accepts.
        v.m.mav.set_mode_send(v.sysid, mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
                              MODE_AUTO)
        v.pump(3, state)
        out["auto_requested_mode_now"] = state["mode"]

        # 5. MISSION_START. The command P-06 identified as missing; see the module docstring.
        v.command(mavutil.mavlink.MAV_CMD_MISSION_START, 0, 0)
        out["mission_start_ack"] = v.ack(mavutil.mavlink.MAV_CMD_MISSION_START)

        # 6+7. Watch. The origin for horizontal travel is re-based to the position the mission
        # actually starts from, so the takeoff climb cannot be credited as travel.
        state["origin"] = state["pos"]
        state["max_horiz_m"] = 0.0
        v.reset_hb()
        t0 = time.time()
        while time.time() - t0 < MISSION_WINDOW_S:
            v.pump(5, state)
            if state["max_seq"] > 0 and state["max_horiz_m"] >= MOVED_M:
                break
        out["flight"] = {"max_seq": state["max_seq"], "max_horiz_m": round(state["max_horiz_m"], 1),
                         "max_rel_alt": round(state["max_rel_alt"], 2),
                         "modes_seen": sorted(state["modes_seen"]),
                         "hb_count": v.hb_count, "max_hb_gap_s": round(v.max_hb_gap, 2)}

        # 8. LAND, then confirm the vehicle is down and disarmed. No force-disarm.
        v.m.mav.set_mode_send(v.sysid, mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
                              MODE_LAND)
        t0 = time.time()
        while time.time() - t0 < LAND_WINDOW_S:
            v.pump(5, state)
            if state["rel_alt"] <= LANDED_ALT_M and state["armed"] is False:
                break
        if state["armed"]:
            # Normal disarm (param2 = 0). ArduCopter refuses this in flight, which is the
            # protection we want: it can only succeed on an aircraft that is already down.
            v.command(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0)
            out["disarm_ack"] = v.ack(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)
            v.pump(6, state)

        out["landing"] = {"rel_alt": round(state["rel_alt"], 2), "armed": state["armed"],
                          "mode": state["mode"]}
        out["mission_count_after"] = v.mission_count()
        out["final_position"] = state["pos"]
        out["displacement_from_mission_start_m"] = round(state["max_horiz_m"], 1)

        ok_upload = out["stages"]["mission_upload"]["result"] == "RESULT=PASS"
        out["criteria"] = {
            "mission_uploaded": ok_upload,
            "armed": out["after_takeoff"]["armed"] is True,
            "alt_reached": out["after_takeoff"]["max_rel_alt"] >= alt * ALT_REACHED_FRAC,
            "auto_mode": MODE_AUTO in state["modes_seen"],
            "sequence_advanced": state["max_seq"] > 0,
            "moved_horizontally": state["max_horiz_m"] >= MOVED_M,
            "heartbeat_maintained": v.max_hb_gap <= HEARTBEAT_GAP_S and v.hb_count > 0,
            "landed": state["rel_alt"] <= LANDED_ALT_M,
            "disarmed": state["armed"] is False,
        }
        return out
    finally:
        v.close()
        out["ended"] = fp.now_iso()


def show(r: dict) -> bool:
    c = r.get("criteria", {})
    ok = bool(c) and all(c.values())
    f = r.get("flight", {})
    print(f"  {r['pod']:<4} sysid={r.get('sysid')} "
          f"alt_max={f.get('max_rel_alt')}m seq_max={f.get('max_seq')} "
          f"horiz={f.get('max_horiz_m')}m hb={f.get('hb_count')} "
          f"gap={f.get('max_hb_gap_s')}s land={r.get('landing', {}).get('rel_alt')}m "
          f"armed_end={r.get('landing', {}).get('armed')}")
    fails = [k for k, val in c.items() if not val]
    print(f"       {'PASS' if ok else 'FAIL'}"
          + (f"  unmet: {fails}" if fails else "")
          + (f"  ERROR: {r['error']}" if r.get("error") else ""))
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["single", "sequential", "concurrent", "all"],
                    default="all")
    ap.add_argument("--pod", default="md1", help="the aircraft used by the single phase")
    ap.add_argument("--alt", type=float, default=TAKEOFF_ALT_M)
    args = ap.parse_args()

    pods = [n["id"] for n in fp.nodes()]
    ts, st = fp.now_iso(), fp.stamp()
    report: dict = {"ts": ts, "unit": "FANET-F3", "alt_target": args.alt, "phases": {}}
    print(f"FANET-F3 flight  ts={ts}  pods={pods}  alt_target={args.alt}m  channel=:{SITL_CONTROL}")

    # --- single ---------------------------------------------------------------------------
    single_ok = None
    if args.phase in ("single", "all"):
        print(f"\n[single] {args.pod}")
        r = fly(args.pod, args.alt)
        single_ok = show(r)
        report["phases"]["single"] = {"pod": args.pod, "ok": single_ok, "result": r}

    # --- sequential -------------------------------------------------------------------------
    seq_ok = None
    if args.phase == "sequential" or (args.phase == "all" and single_ok):
        print(f"\n[sequential] all five, one at a time")
        rows = []
        for p in pods:
            rows.append(fly(p, args.alt))
        oks = [show(r) for r in rows]
        seq_ok = all(oks)
        report["phases"]["sequential"] = {"ok": seq_ok, "results": rows}
    elif args.phase == "all":
        print("\n[sequential] SKIPPED — the single-aircraft phase did not pass, and a "
              "five-aircraft run would only reproduce the same failure five times.")

    # --- concurrent -------------------------------------------------------------------------
    # Gated deliberately: five aircraft failing together is nearly impossible to diagnose, and
    # the sequential phase is what tells us whether a concurrent failure is about concurrency.
    if args.phase == "concurrent" or (args.phase == "all" and seq_ok):
        print(f"\n[concurrent] all five at once")
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(pods)) as ex:
            rows = list(ex.map(lambda p: fly(p, args.alt), pods))
        oks = [show(r) for r in rows]
        report["phases"]["concurrent"] = {"ok": all(oks), "results": rows}
    elif args.phase == "all":
        print("\n[concurrent] SKIPPED — the sequential phase must pass first.")

    done = [(k, v["ok"]) for k, v in report["phases"].items()]
    v = fp.verdict(done) if done else "FAIL"
    report["verdict"] = v
    report["phases_run"] = dict(done)
    ev = fp.write_evidence(f"fanet-f3-{st}", report)

    print(f"\nVERIFY target=fanet-f3 ts={ts}")
    for k, ok in done:
        print(f"  {'PASS' if ok else 'FAIL'}  {k}")
    for k in ("single", "sequential", "concurrent"):
        if k not in report["phases"]:
            print(f"  NOT_RUN  {k}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
    print(f"RESULT=FANET-F3:{v}")
    return 0 if v == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
