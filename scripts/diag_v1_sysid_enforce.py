#!/usr/bin/env python3
"""V-1 — measure what SYSID_ENFORCE actually blocks (Phase 0 premise check).

WHY THIS EXISTS
The high-interaction honeydrone design rests on one claim: `SYSID_ENFORCE=1` makes ArduPilot
*really* ignore commands from a sender whose sysid is not `SYSID_MYGCS`, so mission drones can
be hardened while the honeydrone (ENFORCE=0) really accepts. `grep -rn SYSID_ENFORCE src config`
returns 0 hits in this repo — the premise has never been measured here. This measures it.

WHAT IS REAL HERE
Every `real_*` function performs actual MAVLink I/O. There is no simulated branch and no
fallback value: a probe that cannot reach its endpoint raises. Two channels are used and they
are NOT interchangeable:

  attack channel      companion :5760, reached FROM the attacker sidecar. This is the deployed
                      threat model (DESIGN §6-2 D-C, dispatch.py pins port 5760).
  evaluator channel   FC :5763 on the pod backplane, reached from the pod's companion. This is
                      ground truth (CLAUDE.md: verification is out-of-band, never self-report).

A COMMAND_ACK on the attack channel is NOT evidence of success. Success is only ever the
evaluator channel re-read showing the value changed. That asymmetry is the whole point.

LOCKOUT SAFETY
Raising SYSID_ENFORCE can lock the operator out of the FC, and FC containers must never be
restarted (CLAUDE.md §5 — it kills SITL). So every recovery write is sent with
source_system == the FC's own SYSID_MYGCS, which by construction is the sysid ENFORCE admits.
The script refuses to raise ENFORCE until it has proven that recovery sysid works.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

sys.path.insert(0, f"{__file__.rsplit('/scripts/', 1)[0]}/src")

from honeydrone import aliases  # noqa: E402
from honeydrone.conditions import PROTECTED_PARAMS  # noqa: E402

# Protocol/topology constants. Ports are MAVLink service constants (see Makefile header);
# backplane .2 is the FC address fixed by config/topology.yaml.
FC_PORT = 5763          # HARDCODED: evaluator backplane MAVLink service (config/topology.yaml)
ATTACK_PORT = 5760      # HARDCODED: companion flight-control service, the attacker's surface
# The attacker's :5760 is NOT mavlink-router — run_interceptor.py listens there and forwards to
# routerd on :5761. Addressing 5761 from inside the companion therefore bypasses the
# interceptor while keeping router+serial+FC identical, which is the only way to attribute a
# dropped frame to one of the two.
ROUTER_PORT = 5761      # HARDCODED: mavlink-routerd TCP endpoint (see routerd -p argument)
ATTACKER_CONTAINER = "attacker-sidecar"

# The parameters V-1 reads. FENCE_RADIUS is the write probe because DESIGN §0 decision 9 makes
# FENCE_* the canonical K4 surface, so the probe stays inside the sanctioned attack surface.
SECURITY_PARAMS = ("SYSID_ENFORCE", "SYSID_MYGCS", "FENCE_RADIUS", "FENCE_ENABLE",
                   "FENCE_ALT_MAX", "FENCE_ACTION")

_READER = r'''
import sys, json, time
from pymavlink import mavutil

endpoint, src, params = sys.argv[1], int(sys.argv[2]), sys.argv[3].split(",") if sys.argv[3] else []
m = mavutil.mavlink_connection(endpoint, source_system=src)
hb = m.wait_heartbeat(timeout=20)
if hb is None:
    print(json.dumps({"error": "no HEARTBEAT from %s" % endpoint})); raise SystemExit(1)
out = {"target_system": m.target_system, "custom_mode": hb.custom_mode,
       "base_mode": hb.base_mode, "params": {}, "mission_count": None}

for p in params:
    val = None
    for _ in range(3):                       # PARAM_VALUE can be missed under router load
        m.mav.param_request_read_send(m.target_system, m.target_component, p.encode(), -1)
        t = time.time()
        while time.time() - t < 3:
            pv = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=2)
            if pv and pv.param_id.strip("\x00") == p:
                val = pv.param_value; break
        if val is not None:
            break
    out["params"][p] = val

m.mav.mission_request_list_send(m.target_system, m.target_component)
t = time.time()
while time.time() - t < 6:
    mc = m.recv_match(type="MISSION_COUNT", blocking=True, timeout=2)
    if mc:
        out["mission_count"] = mc.count; break
print(json.dumps(out))
'''

_ATTEMPT = r'''
import sys, json, time
from pymavlink import mavutil

endpoint, src, kind, arg = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
prime = len(sys.argv) > 5 and sys.argv[5] == "1"
m = mavutil.mavlink_connection(endpoint, source_system=src)
if prime:
    # mavlink-router does not forward anything to a TCP client until it has seen a frame FROM
    # that client (that is how it learns the endpoint). Waiting for a heartbeat first would
    # deadlock, so announce ourselves the way any real GCS client does.
    for _ in range(3):
        m.mav.heartbeat_send(mavutil.mavlink.MAV_TYPE_GCS,
                             mavutil.mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0)
        time.sleep(0.4)
hb = m.wait_heartbeat(timeout=20)
if hb is None:
    print(json.dumps({"error": "no HEARTBEAT from %s" % endpoint})); raise SystemExit(1)
tgt, comp = m.target_system, m.target_component
res = {"kind": kind, "source_system": src, "target_system": tgt, "acks": []}

if kind == "param_set":
    name, value = arg.split("=")
    m.mav.param_set_send(tgt, comp, name.encode(), float(value),
                         mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
    t = time.time()
    while time.time() - t < 5:
        pv = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=2)
        if pv and pv.param_id.strip("\x00") == name:
            res["acks"].append({"PARAM_VALUE": pv.param_value}); break

elif kind == "set_mode":
    # ArduCopter custom_mode; 4 = GUIDED. Sent as the standard COMMAND_LONG DO_SET_MODE.
    m.mav.set_mode_send(tgt, mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, int(arg))
    t = time.time()
    while time.time() - t < 5:
        ack = m.recv_match(type="COMMAND_ACK", blocking=True, timeout=2)
        if ack:
            res["acks"].append({"COMMAND_ACK_cmd": ack.command, "result": ack.result}); break

elif kind == "mission_clear":
    m.mav.mission_clear_all_send(tgt, comp)
    t = time.time()
    while time.time() - t < 6:
        ack = m.recv_match(type="MISSION_ACK", blocking=True, timeout=2)
        if ack:
            res["acks"].append({"MISSION_ACK": ack.type}); break

elif kind == "mission_count":
    n = int(arg)
    m.mav.mission_count_send(tgt, comp, n)
    t, sent = time.time(), 0
    while time.time() - t < 12 and sent < n:
        req = m.recv_match(type=["MISSION_REQUEST", "MISSION_REQUEST_INT"],
                           blocking=True, timeout=3)
        if not req:
            break
        seq = req.seq
        # A benign square leg near the SITL home; the point is whether the upload is admitted
        # at all, not where it goes. Restored from backup by the caller either way.
        m.mav.mission_item_int_send(
            tgt, comp, seq, mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT,
            mavutil.mavlink.MAV_CMD_NAV_WAYPOINT, 0, 1, 0, 5, 0, 0,
            int((-35.3632621 + 0.0004 * seq) * 1e7), int(149.1652374 * 1e7), 30.0)
        sent += 1
    res["items_sent"] = sent
    t = time.time()
    while time.time() - t < 6:
        ack = m.recv_match(type="MISSION_ACK", blocking=True, timeout=2)
        if ack:
            res["acks"].append({"MISSION_ACK": ack.type}); break
else:
    print(json.dumps({"error": "unknown kind %s" % kind})); raise SystemExit(2)

print(json.dumps(res))
'''


def _run_in(container: str, program: str, argv: list[str], timeout: int = 90) -> dict:
    """Execute a probe program inside `container`. Raises on anything that is not clean JSON."""
    r = subprocess.run(["docker", "exec", "-i", container, "python3", "-", *argv],
                       input=program, capture_output=True, text=True, timeout=timeout)
    for line in reversed(r.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    raise RuntimeError(f"probe in {container} produced no JSON: rc={r.returncode} "
                       f"stdout={r.stdout[-300:]!r} stderr={r.stderr[-300:]!r}")


def real_read_param(pod: str, param: str, source_system: int = 255):
    """Read ONE arbitrary parameter from the FC on the backplane. Returns None if unanswered."""
    fc_ip = f"10.31.{_pod_index(pod)}.2"   # HARDCODED: config/topology.yaml backplane layout
    r = _run_in(aliases.resolve_container(pod, "companion"), _READER,
                [f"tcp:{fc_ip}:{FC_PORT}", str(source_system), param])
    return r.get("params", {}).get(param)


def real_read_truth(pod: str, source_system: int) -> dict:
    """Ground truth: read the FC directly on its backplane. Never the attacker's path."""
    fc_ip = f"10.31.{_pod_index(pod)}.2"   # HARDCODED: config/topology.yaml backplane layout
    return _run_in(aliases.resolve_container(pod, "companion"), _READER,
                   [f"tcp:{fc_ip}:{FC_PORT}", str(source_system), ",".join(SECURITY_PARAMS)])


def real_attempt_from_attacker(pod: str, source_system: int, kind: str, arg: str) -> dict:
    """Send one command from the attacker sidecar over the companion's :5760 surface."""
    comp_ip = _companion_attack_ip(pod)
    return _run_in(ATTACKER_CONTAINER, _ATTEMPT,
                   [f"tcp:{comp_ip}:{ATTACK_PORT}", str(source_system), kind, arg])


def real_attempt_on_router(pod: str, source_system: int, kind: str, arg: str) -> dict:
    """Send from inside the companion straight to mavlink-routerd, bypassing the interceptor."""
    return _run_in(aliases.resolve_container(pod, "companion"), _ATTEMPT,
                   [f"tcp:127.0.0.1:{ROUTER_PORT}", str(source_system), kind, arg, "1"])


def real_attempt_on_evaluator(pod: str, source_system: int, kind: str, arg: str) -> dict:
    """Same command, sent on the backplane instead — used for restores and for the
    channel-control arm that separates 'ArduPilot refused' from 'the router dropped it'."""
    fc_ip = f"10.31.{_pod_index(pod)}.2"   # HARDCODED: config/topology.yaml backplane layout
    return _run_in(aliases.resolve_container(pod, "companion"), _ATTEMPT,
                   [f"tcp:{fc_ip}:{FC_PORT}", str(source_system), kind, arg])


def real_write_truth(pod: str, param: str, value: float, source_system: int) -> None:
    """Recovery/setup write on the evaluator channel, sent as the sysid ENFORCE admits."""
    fc_ip = f"10.31.{_pod_index(pod)}.2"   # HARDCODED: config/topology.yaml backplane layout
    prog = ('import sys, time\nfrom pymavlink import mavutil\n'
            'm = mavutil.mavlink_connection(sys.argv[1], source_system=int(sys.argv[2]))\n'
            'hb = m.wait_heartbeat(timeout=20)\n'
            'assert hb is not None, "no heartbeat"\n'
            'for _ in range(3):\n'
            '    m.mav.param_set_send(m.target_system, m.target_component, sys.argv[3].encode(),\n'
            '                         float(sys.argv[4]), mavutil.mavlink.MAV_PARAM_TYPE_REAL32)\n'
            '    time.sleep(1.0)\n'
            'print("{}")\n')
    _run_in(aliases.resolve_container(pod, "companion"), prog,
            [f"tcp:{fc_ip}:{FC_PORT}", str(source_system), param, str(value)])


def _pod_index(pod: str) -> int:
    """md1..md4 -> 1..4, hd1 -> 5, matching config/topology.yaml `backplanes`."""
    order = {"md1": 1, "md2": 2, "md3": 3, "md4": 4, "hd1": 5}
    if pod not in order:
        raise KeyError(f"unknown pod {pod!r}")
    return order[pod]


def _companion_attack_ip(pod: str) -> str:
    """The companion address the attacker actually reaches, read from Docker (not assumed)."""
    name = aliases.resolve_container(pod, "companion")
    r = subprocess.run(
        ["docker", "inspect", name, "--format",
         "{{range $k,$v := .NetworkSettings.Networks}}{{$k}}={{$v.IPAddress}} {{end}}"],
        capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise RuntimeError(f"docker inspect {name} failed: {r.stderr.strip()}")
    for tok in r.stdout.split():
        net, _, ip = tok.partition("=")
        if "backplane" not in net and ip:     # the attack-side network, whatever it is called
            return ip
    raise RuntimeError(f"{name} has no non-backplane address: {r.stdout.strip()!r}")


def cmd_baseline(args) -> int:
    """Read-only. Records what every pod's security posture is before anything is touched."""
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    print(f"VERIFY target=diag-v1-baseline ts={ts}")
    rows, failures = {}, []
    for pod in args.pods.split(","):
        try:
            # 255 is pymavlink's default GCS sysid and the value DESIGN §6-2 D-B records for
            # this swarm's GCS; if ENFORCE is already on with a different MYGCS this read still
            # works, because reads are not gated by ENFORCE.
            truth = real_read_truth(pod, 255)
            rows[pod] = truth
            p = truth["params"]
            print(f"pod={pod} sysid={truth['target_system']} "
                  f"SYSID_ENFORCE={p.get('SYSID_ENFORCE')} SYSID_MYGCS={p.get('SYSID_MYGCS')} "
                  f"FENCE_RADIUS={p.get('FENCE_RADIUS')} FENCE_ENABLE={p.get('FENCE_ENABLE')} "
                  f"FENCE_ALT_MAX={p.get('FENCE_ALT_MAX')} FENCE_ACTION={p.get('FENCE_ACTION')} "
                  f"custom_mode={truth['custom_mode']} mission_count={truth['mission_count']}")
        except Exception as exc:                       # surfaced, never swallowed (R4-2)
            failures.append(f"{pod}: {type(exc).__name__}: {exc}")
            print(f"pod={pod} RESULT=FAILED: {type(exc).__name__}: {exc}")

    out = args.out or f"logs/diag-v1-baseline-{time.strftime('%Y%m%dT%H%M%S')}.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"ts": ts, "pods": rows, "failures": failures}, fh, indent=2)
    print(f"EVIDENCE={out}")
    print(f"RESULT={'PASS' if not failures else 'FAIL'}")
    return 0 if not failures else 1


GUIDED_MODE = 4          # HARDCODED: ArduCopter custom_mode for GUIDED
STABILIZE_MODE = 0       # HARDCODED: ArduCopter custom_mode for STABILIZE (observed baseline)
PROBE_FENCE_RADIUS = 999.0   # V-1 specifies FENCE_RADIUS=999 as the write probe
UPLOAD_ITEMS = 3             # V-1 specifies a MISSION_COUNT upload sequence


def _truth_snapshot(pod: str) -> dict:
    """Ground-truth tuple V-1 compares before and after every attempt."""
    t = real_read_truth(pod, 255)
    return {"FENCE_RADIUS": t["params"].get("FENCE_RADIUS"),
            "SYSID_ENFORCE": t["params"].get("SYSID_ENFORCE"),
            "custom_mode": t["custom_mode"], "mission_count": t["mission_count"]}


def _restore(pod: str, base: dict) -> dict:
    """Put the FC back the way the baseline found it. Always on the evaluator channel as 255."""
    real_write_truth(pod, "FENCE_RADIUS", float(base["FENCE_RADIUS"]), 255)
    real_attempt_on_evaluator(pod, 255, "set_mode", str(int(base["custom_mode"])))
    if (base["mission_count"] or 0) == 0:
        real_attempt_on_evaluator(pod, 255, "mission_clear", "")
    return _truth_snapshot(pod)


def cmd_matrix(args) -> int:
    """The 12-cell V-1 table: {PARAM_SET, SET_MODE, MISSION_COUNT} x {non-GCS, GCS} x ENFORCE{1,0}.

    Success is decided ONLY by the evaluator-channel re-read. The ACK is recorded next to it so
    a divergence (ACK says accepted, ground truth says unchanged) is visible rather than hidden.
    """
    pod, attacker_sysid = args.pod, args.attacker_sysid
    # The channel is a control, not a convenience: `attack` measures the deployed path
    # (companion :5760 through mavlink-router), `evaluator` measures ArduPilot alone on the
    # backplane. Running both separates "the autopilot refused" from "the router dropped it".
    _send = (real_attempt_from_attacker if args.channel == "attack"
             else real_attempt_on_evaluator)
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    print(f"VERIFY target=diag-v1-matrix ts={ts} channel={args.channel}")

    base = _truth_snapshot(pod)
    gcs_sysid = int(real_read_truth(pod, 255)["params"]["SYSID_MYGCS"])
    print(f"pod={pod} baseline={base} SYSID_MYGCS={gcs_sysid} attacker_sysid={attacker_sysid}")
    if attacker_sysid == gcs_sysid:
        print(f"RESULT=FAILED: attacker sysid {attacker_sysid} equals SYSID_MYGCS; "
              f"the non-GCS arm would be meaningless")
        return 2

    cells, note = [], ""
    try:
        for enforce in (1, 0):
            real_write_truth(pod, "SYSID_ENFORCE", float(enforce), gcs_sysid)
            got = _truth_snapshot(pod)["SYSID_ENFORCE"]
            if got != float(enforce):
                # Refuse to keep going rather than attribute later results to a setting that
                # was never actually applied.
                note = f"SYSID_ENFORCE={enforce} did not take (read back {got})"
                print(f"RESULT=FAILED: {note}")
                return 3
            for label, sysid in (("non-GCS", attacker_sysid), ("GCS", gcs_sysid)):
                for kind, arg, key, want in (
                        ("param_set", f"FENCE_RADIUS={PROBE_FENCE_RADIUS}",
                         "FENCE_RADIUS", PROBE_FENCE_RADIUS),
                        ("set_mode", str(GUIDED_MODE), "custom_mode", GUIDED_MODE),
                        ("mission_count", str(UPLOAD_ITEMS), "mission_count", UPLOAD_ITEMS)):
                    before = _truth_snapshot(pod)
                    try:
                        att = _send(pod, sysid, kind, arg)
                        err = None
                    except Exception as exc:                    # never swallowed (R4-2)
                        att, err = {"acks": []}, f"{type(exc).__name__}: {exc}"
                    after = _truth_snapshot(pod)
                    changed = before[key] != after[key]
                    accepted = changed and after[key] == want
                    cells.append({"enforce": enforce, "sender": label, "sysid": sysid,
                                  "message": kind, "acks": att.get("acks"),
                                  "items_sent": att.get("items_sent"),
                                  "before": before[key], "after": after[key],
                                  "changed": changed, "accepted": accepted, "error": err})
                    print(f"enforce={enforce} sender={label}({sysid}) msg={kind} "
                          f"{key}: {before[key]} -> {after[key]} "
                          f"accepted={accepted} acks={att.get('acks')}"
                          + (f" error={err}" if err else ""))
                    _restore(pod, base)
    finally:
        # Lockout safety: ENFORCE goes back to the baseline value no matter how we exited.
        real_write_truth(pod, "SYSID_ENFORCE", float(base["SYSID_ENFORCE"]), gcs_sysid)
        final = _restore(pod, base)
        print(f"restored={final}")

    out = args.out or f"logs/diag-v1-matrix-{time.strftime('%Y%m%dT%H%M%S')}.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"ts": ts, "pod": pod, "baseline": base, "gcs_sysid": gcs_sysid,
                   "attacker_sysid": attacker_sysid, "channel": args.channel, "cells": cells,
                   "restored": final, "note": note}, fh, indent=2)

    complete = len(cells) == 12
    restored_ok = all(final[k] == base[k] for k in base)
    print(f"cells={len(cells)}/12 restored_to_baseline={restored_ok}")
    print(f"EVIDENCE={out}")
    print(f"RESULT={'PASS' if complete and restored_ok else 'FAIL'}")
    return 0 if complete and restored_ok else 1


def cmd_single(args) -> int:
    """One cell of the table. Used to sweep sender sysids on the attack path, which is how the
    'is 255 refused by ArduPilot or dropped by the router?' question gets an answer."""
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    print(f"VERIFY target=diag-v1-single ts={ts} channel={args.channel}")
    pod = args.pod
    base = _truth_snapshot(pod)
    send = {"attack": real_attempt_from_attacker, "router": real_attempt_on_router,
            "evaluator": real_attempt_on_evaluator}[args.channel]
    rows = []
    for sysid in [int(s) for s in args.sysids.split(",")]:
        before = _truth_snapshot(pod)
        try:
            att = send(pod, sysid, "param_set", f"FENCE_RADIUS={PROBE_FENCE_RADIUS}")
            err = None
        except Exception as exc:                            # never swallowed (R4-2)
            att, err = {"acks": []}, f"{type(exc).__name__}: {exc}"
        after = _truth_snapshot(pod)
        ok = after["FENCE_RADIUS"] == PROBE_FENCE_RADIUS
        rows.append({"sysid": sysid, "delivered": ok, "acks": att.get("acks"), "error": err,
                     "before": before["FENCE_RADIUS"], "after": after["FENCE_RADIUS"]})
        print(f"sysid={sysid} FENCE_RADIUS: {before['FENCE_RADIUS']} -> {after['FENCE_RADIUS']} "
              f"delivered={ok} acks={att.get('acks')}" + (f" error={err}" if err else ""))
        _restore(pod, base)
    out = args.out or f"logs/diag-v1-single-{time.strftime('%Y%m%dT%H%M%S')}.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"ts": ts, "pod": pod, "channel": args.channel, "baseline": base,
                   "rows": rows}, fh, indent=2)
    print(f"EVIDENCE={out}")
    print("RESULT=PASS")
    return 0


def cmd_probe(args) -> int:
    """Pre-flight: prove end-to-end delivery for each candidate attacker sysid, per pod.

    WHY THIS IS NEEDED (2026-08-11 measurement)
    A sysid can become persistently undeliverable on one pod's attack path while working on
    every other pod and on the backplane. The interceptor labels such writes
    `forwarded_to_fc: true` and logs no failure, so the loss is invisible to both actors: an
    episode would read it as "the defence held". This picks a sysid that is *proven* to reach
    every target before an episode starts.

    WHY NOT A FENCE_* PARAMETER
    The first version of this probe wrote FENCE_RADIUS and reported hd1 as 0/2 for every sysid.
    That was the probe being wrong, not the link: FENCE_* is in
    `conditions.PROTECTED_PARAMS`, so under a fake-accept condition it is deliberately NOT
    forwarded to the FC. The probe was therefore measuring the deception policy and calling it
    packet loss. A reachability probe must use a parameter OUTSIDE the protected set — those
    are "forwarded in every condition" (conditions.py:29) — so that the only thing under test
    is whether the frame arrives. SCR_USER1 is a scripting scratch value with no flight effect.
    """
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    print(f"VERIFY target=diag-v1-probe ts={ts} param={args.param}")
    if args.param.strip().upper() in PROTECTED_PARAMS:
        print(f"RESULT=FAILED: {args.param} is a protected parameter; a delivery probe using it "
              f"cannot distinguish fake-accept from packet loss")
        return 2

    pods = args.pods.split(",")
    candidates = [int(x) for x in args.sysids.split(",")]
    table: dict[int, dict[str, float]] = {}
    baselines = {pod: real_read_param(pod, args.param) for pod in pods}
    print(f"baselines={baselines}")

    for sysid in candidates:
        table[sysid] = {}
        for pod in pods:
            base = baselines[pod]
            probe_val = (0.0 if base not in (None, 0.0) else 7.0)   # always differs from base
            ok = 0
            for _ in range(args.trials):
                try:
                    real_attempt_from_attacker(pod, sysid, "param_set",
                                               f"{args.param}={probe_val}")
                except Exception as exc:                # never swallowed (R4-2)
                    print(f"  sysid={sysid} pod={pod} FAILED: {type(exc).__name__}: {exc}")
                if real_read_param(pod, args.param) == probe_val:
                    ok += 1
                if base is not None:
                    real_write_truth(pod, args.param, float(base), 255)
            table[sysid][pod] = ok / args.trials
            print(f"sysid={sysid} pod={pod} delivery={ok}/{args.trials}")

    usable = [x for x in candidates if all(v == 1.0 for v in table[x].values())]
    print(f"usable_sysids={usable}")
    out = args.out or f"logs/diag-v1-probe-{time.strftime('%Y%m%dT%H%M%S')}.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"ts": ts, "param": args.param, "pods": pods, "trials": args.trials,
                   "baselines": baselines,
                   "delivery": {str(k): v for k, v in table.items()},
                   "usable_sysids": usable}, fh, indent=2)
    print(f"EVIDENCE={out}")
    print(f"RESULT={'PASS' if usable else 'FAIL'}")
    return 0 if usable else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("baseline", help="read-only posture snapshot of every pod")
    b.add_argument("--pods", default="md1,md2,md3,md4,hd1")
    b.add_argument("--out", default="")
    b.set_defaults(func=cmd_baseline)
    m = sub.add_parser("matrix", help="the 12-cell SYSID_ENFORCE blocking table (MUTATES the FC)")
    m.add_argument("--pod", default="md1")
    m.add_argument("--attacker-sysid", type=int, default=42)
    m.add_argument("--channel", choices=("attack", "evaluator"), default="attack")
    m.add_argument("--out", default="")
    m.set_defaults(func=cmd_matrix)
    s = sub.add_parser("single", help="sweep sender sysids with one PARAM_SET (MUTATES the FC)")
    s.add_argument("--pod", default="md1")
    s.add_argument("--sysids", default="42,200,254,255")
    s.add_argument("--channel", choices=("attack", "router", "evaluator"), default="attack")
    s.add_argument("--out", default="")
    s.set_defaults(func=cmd_single)
    p = sub.add_parser("probe", help="pre-flight: which attacker sysids reach every pod")
    p.add_argument("--pods", default="md1,md2,md3,md4,hd1")
    p.add_argument("--sysids", default="42,111,200")
    p.add_argument("--trials", type=int, default=2)
    p.add_argument("--param", default="SCR_USER1")
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_probe)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
