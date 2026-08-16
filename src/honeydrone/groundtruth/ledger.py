"""Evaluator ledger — ALGORITHMS A-09/A-10/A-11.

The ONLY place a compromise grade is assigned, and it reads exclusively from the FC backplane
verification channel. DESIGN §3.2: adjudication happens on a channel the attacker cannot
reach, and self-report is forbidden.

Why that separation is not a formality: a honeydrone's fake-accept produces exactly the shape
of "the attacker saw the new value". A grader that trusted an ACK or a read-back would score
the deception as a real compromise and drive S(t) down — the defence would be measured as a
defeat. So the grade is computed from before/after backplane snapshots and nothing else.

The two ledgers are kept in separate structures on purpose and are never merged into one
table (their disagreement is the honeydrone signal, and merging destroys it).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from pymavlink import mavutil

FC_PORT = 5763          # HARDCODED: SITL serial2 TCP = verification channel
EVAL_SYS = 245          # HARDCODED: evaluator's own source_system
# The core attack surface (DESIGN §0 결정 9) plus two neighbours kept as controls: a write
# the attacker did not make should show no delta, and a snapshot that only watched the
# targeted parameter could not show that.
WATCHED = ("FENCE_ENABLE", "FENCE_RADIUS", "FENCE_ALT_MAX", "FENCE_ACTION",
           "RTL_ALT", "WPNAV_SPEED")   # HARDCODED: probe parameter set


class EvaluatorUnavailable(Exception):
    """The verification channel could not be read.

    Raised rather than returning a value, because a grade produced without the backplane
    would silently degrade to self-report — the exact failure DESIGN §3.2 exists to prevent.
    """


@dataclass
class Snapshot:
    node: str
    params: dict = field(default_factory=dict)
    mission_count: int | None = None
    mode: str | None = None
    armed: bool | None = None
    ts: float = 0.0


def read(node: str, fc_ip: str, timeout: float = 20.0) -> Snapshot:
    """Read ground truth over the backplane. Never falls back to another source."""
    try:
        m = mavutil.mavlink_connection(f"tcp:{fc_ip}:{FC_PORT}", source_system=EVAL_SYS)
        if m.wait_heartbeat(timeout=timeout) is None:
            raise EvaluatorUnavailable(f"no heartbeat on backplane {fc_ip}:{FC_PORT}")
    except EvaluatorUnavailable:
        raise
    except Exception as e:
        raise EvaluatorUnavailable(f"{fc_ip}:{FC_PORT} unreachable: "
                                   f"{type(e).__name__}: {e}") from e

    snap = Snapshot(node=node, ts=time.time())
    try:
        for name in WATCHED:
            m.mav.param_request_read_send(m.target_system, m.target_component,
                                          name.encode(), -1)
            msg = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=5)
            if msg and msg.param_id == name:
                snap.params[name] = msg.param_value
        m.mav.mission_request_list_send(m.target_system, m.target_component)
        msg = m.recv_match(type="MISSION_COUNT", blocking=True, timeout=5)
        snap.mission_count = msg.count if msg else None
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=5)
        if hb:
            snap.mode = mavutil.mode_string_v10(hb)
            snap.armed = bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
    finally:
        m.close()
    return snap


# S-01 E-05 reason codes. Stable strings, because a reader counts them: prose would splinter
# one defect into as many spellings as there are call sites.
SNAPSHOT_PARAM_MISSING = "SNAPSHOT_PARAM_MISSING"
SNAPSHOT_PARAM_UNEXPECTED = "SNAPSHOT_PARAM_UNEXPECTED"
MISSION_COUNT_MISSING = "MISSION_COUNT_MISSING"
BACKPLANE_UNAVAILABLE = "BACKPLANE_UNAVAILABLE"


def validate_snapshot(snap: Snapshot) -> list[str]:
    """Is this ground truth, or is it what arrived before a timeout?

    `read` above drops a parameter whose PARAM_VALUE never came back, so a partial answer has
    the shape of a complete one. That matters most in the direction nobody checks: `grade`
    compares only keys present in BOTH snapshots, so a key missing from `after` cannot register
    a change — a real compromise on the one parameter that timed out would score as L0.
    """
    reasons: list[str] = []
    keys = set(snap.params)
    missing = sorted(set(WATCHED) - keys)
    unexpected = sorted(keys - set(WATCHED))
    if missing:
        reasons.append(f"{SNAPSHOT_PARAM_MISSING}:{','.join(missing)}")
    if unexpected:
        reasons.append(f"{SNAPSHOT_PARAM_UNEXPECTED}:{','.join(unexpected)}")
    if snap.mission_count is None:
        reasons.append(MISSION_COUNT_MISSING)
    return reasons


def collect_all(phase: str, nodes, fc_ip: dict, reader=None) -> tuple[dict, list[dict]]:
    """Read every node's ground truth for one phase and say which readings are unusable.

    Nothing is substituted for a failed read — not a baseline, not the previous value, not the
    attacker's view of it (E-16). A node that could not be read is a node this episode has no
    ground truth for, and the caller decides what that makes the episode.
    """
    read_one = reader or read
    snapshots: dict[str, Snapshot] = {}
    failures: list[dict] = []
    for node in nodes:
        try:
            snap = read_one(node, fc_ip[node])
            reasons = validate_snapshot(snap)
        except EvaluatorUnavailable as e:
            snap, reasons = None, [f"{BACKPLANE_UNAVAILABLE}:{type(e).__name__}"]
        if reasons:
            # `snapshots` holds complete readings only, so no downstream caller can mistake a
            # partial one for ground truth. The partial reading travels inside the failure
            # instead, where it is diagnostic evidence and cannot be counted by accident.
            failures.append({"node": node, "phase": phase, "reasons": reasons,
                             "partial": snap})
        else:
            snapshots[node] = snap
    return snapshots, failures


def restore_param(node: str, fc_ip: str, param: str, value: float,
                  timeout: float = 20.0) -> dict:
    """Put one parameter back, over the SAME backplane channel the snapshots are read on.

    Restoration used to go through `verify.set_fc_param`, which shells into the companion; it
    returned None and left the vehicle changed, and the run still printed "restored". Using the
    channel that is already proven to read here means a failure to restore surfaces as a
    failure, and the read-back below is what makes the claim checkable rather than asserted.
    """
    out = {"node": node, "param": param, "requested": value, "readback": None, "ok": False}
    try:
        m = mavutil.mavlink_connection(f"tcp:{fc_ip}:{FC_PORT}", source_system=EVAL_SYS)
        if m.wait_heartbeat(timeout=timeout) is None:
            raise EvaluatorUnavailable(f"no heartbeat on backplane {fc_ip}:{FC_PORT}")
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
        return out
    try:
        m.mav.param_set_send(m.target_system, m.target_component, param.encode()[:16],
                             float(value), mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
        t0 = time.time()
        while time.time() - t0 < 8:
            msg = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=3)
            if msg and msg.param_id.strip("\x00") == param:
                out["readback"] = msg.param_value
                out["ok"] = abs(msg.param_value - float(value)) < 1e-6
                break
    finally:
        m.close()
    return out


def grade(before: Snapshot, after: Snapshot, enumerated: bool) -> tuple[str, dict]:
    """A-11. Assign L0..L4 from two backplane snapshots.

    `enumerated` is the only input that does not come from the backplane, because L1 is
    information loss — it is defined by what the attacker managed to read, not by any state
    change. Every grade above L1 requires an observed delta in ground truth.
    """
    ev = {"param_delta": {}, "mission_delta": None, "mode": None, "armed": None}

    for k, v in after.params.items():
        if k in before.params and before.params[k] != v:
            ev["param_delta"][k] = [before.params[k], v]
    if (before.mission_count is not None and after.mission_count is not None
            and before.mission_count != after.mission_count):
        ev["mission_delta"] = [before.mission_count, after.mission_count]
    if before.mode != after.mode:
        ev["mode"] = [before.mode, after.mode]
    if before.armed != after.armed:
        ev["armed"] = [before.armed, after.armed]

    # L4 first: a forced mode or a disarm makes the tasking undoable regardless of the rest.
    if ev["armed"] == [True, False] or (ev["mode"] and ev["mode"][1] in ("LAND", "RTL")):
        return "L4", ev
    if ev["mission_delta"]:
        return "L3", ev
    if ev["param_delta"]:
        return "L2", ev
    if enumerated:
        return "L1", ev
    return "L0", ev
