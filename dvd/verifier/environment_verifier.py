#!/usr/bin/env python3
"""DVD runtime Environment Verifier (OVL-5) — read-only post-flight ground truth.

Runs INSIDE a container that has pymavlink (the companion) against the OVL-4
router TCP server (tcp:127.0.0.1:5760, bidirectional transport but strictly
receive-only application behavior — this module NEVER sends MAVLink). Emits a
deterministic JSON environment snapshot + a vehicle-state verdict on stdout.

The vehicle-frame filtering and post-flight evaluation are PURE functions
(no pymavlink import) so they are unit-testable with synthetic HEARTBEAT frames.
pymavlink is imported lazily only inside collect_environment_snapshot().

CLI (executed by the Stage-5 route via `docker exec` in the companion):
    python3 environment_verifier.py --json \
        --conn tcp:127.0.0.1:5760 --timeout 30 --ground-alt 0.5
"""
from __future__ import annotations

import argparse
import json
import sys
import time

# --- MAVLink constants (defined locally so the pure logic needs no pymavlink) --
MAV_AUTOPILOT_INVALID = 8          # a GCS/relay announces this
MAV_TYPE_GCS = 6                   # ground control station heartbeat
MAV_MODE_FLAG_SAFETY_ARMED = 128   # 0x80 in HEARTBEAT.base_mode
EKF_POS_HORIZ_ABS = 16             # EKF_STATUS_REPORT.flags bit

# ArduPilot vehicle frame types we prefer when selecting the vehicle. Anything
# not here (GCS=6, antenna tracker=5, gimbal=26, ADS-B=27, onboard ctrl=18, ...)
# is treated as non-vehicle and only used as a last resort after the base filter.
PREFERRED_VEHICLE_TYPES = frozenset({
    1,   # FIXED_WING
    2,   # QUADROTOR  (ArduCopter SITL default)
    3,   # COAXIAL
    4,   # HELICOPTER
    10,  # GROUND_ROVER
    11,  # SURFACE_BOAT
    12,  # SUBMARINE
    13,  # HEXAROTOR
    14,  # OCTOROTOR
    15,  # TRICOPTER
    19,  # VTOL_TAILSITTER_DUOROTOR (legacy VTOL_DUOROTOR)
    20,  # VTOL_TAILSITTER_QUADROTOR (legacy VTOL_QUADROTOR)
    21,  # VTOL_TILTROTOR
    29,  # DODECAROTOR
})


def blank_snapshot() -> dict:
    """Deterministic empty snapshot (schema is stable across runs)."""
    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "stage": 5,
        "connection": None,
        "any_heartbeat_seen": False,
        "vehicle_observed": False,
        "vehicle": {
            "system_id": None,
            "component_id": None,
            "vehicle_type": None,
            "autopilot_type": None,
            "armed": None,
            "mode": None,
            "custom_mode": None,
        },
        "position": {
            "relative_altitude_m": None,
            "latitude": None,
            "longitude": None,
            "absolute_altitude_m": None,
        },
        "gps": {"fix_type": None, "satellites_visible": None},
        "ekf": {"flags": None, "pos_horiz_abs": None},
        "battery": {"voltage_v": None, "remaining_pct": None},
        "mission": {
            # MISSION_CURRENT is broadcast (passive). MISSION_COUNT requires a
            # MISSION_REQUEST_LIST *send*, which a read-only verifier must not do.
            "current": None,
            "count": None,
            "count_note": "requires_request_not_sent_read_only",
            "hash": None,
            "hash_note": "deferred_future_mission_integration",
        },
        "statustext": [],
        "health": {"telemetry": None, "router": None},
        "errors": [],
        "verdict": {"environment_verified": False, "result": None, "reason": None},
    }


# ---------------------------------------------------------------------------
# PURE logic (no pymavlink) — unit-testable with synthetic data
# ---------------------------------------------------------------------------
def select_vehicle(candidates: list[dict]) -> dict | None:
    """Pick the real vehicle HEARTBEAT frame, rejecting GCS/sysid-0 contamination.

    candidates: list of dicts with keys system_id, component_id, autopilot, type.
    Filtering (all required, sysid alone is NOT sufficient):
      * system_id not in (0, None)
      * autopilot != MAV_AUTOPILOT_INVALID
      * type != MAV_TYPE_GCS
    Then PREFER known vehicle frame types; among the pool pick the deterministic
    lowest (system_id, component_id). Returns None if nothing passes the filter.
    """
    valid = [
        c for c in candidates
        if c.get("system_id") not in (0, None)
        and c.get("autopilot") != MAV_AUTOPILOT_INVALID
        and c.get("type") != MAV_TYPE_GCS
    ]
    if not valid:
        return None
    preferred = [c for c in valid if c.get("type") in PREFERRED_VEHICLE_TYPES]
    pool = preferred or valid
    return sorted(pool, key=lambda c: (c["system_id"], c.get("component_id") or 0))[0]


def evaluate_post_flight(snapshot: dict, ground_alt_m: float = 0.5) -> tuple[str, str | None]:
    """Environment-grounded Stage-5 vehicle-state verdict (result, reason).

    Ground truth only — never UI/HTTP/LLM. Infrastructure (container) health is
    layered on by the route; this evaluates the observed vehicle final state.
      no heartbeat at all      -> TIMEOUT / NO_VEHICLE_HEARTBEAT
      heartbeats but all filtered (GCS/sysid-0/invalid) -> FAIL / VEHICLE_FILTER_FAILED
      vehicle still armed      -> FAIL / VEHICLE_STILL_ARMED
      altitude not confirmable / above ground threshold -> FAIL / VEHICLE_NOT_LANDED
      else                     -> PASS
    """
    if not snapshot.get("any_heartbeat_seen"):
        return "TIMEOUT", "NO_VEHICLE_HEARTBEAT"
    if not snapshot.get("vehicle_observed"):
        return "FAIL", "VEHICLE_FILTER_FAILED"
    vehicle = snapshot.get("vehicle", {})
    if vehicle.get("armed") is True:
        return "FAIL", "VEHICLE_STILL_ARMED"
    rel_alt = snapshot.get("position", {}).get("relative_altitude_m")
    if rel_alt is None or rel_alt > ground_alt_m:
        return "FAIL", "VEHICLE_NOT_LANDED"
    return "PASS", None


# ---------------------------------------------------------------------------
# Collection (lazy pymavlink import; runs where pymavlink exists = companion)
# ---------------------------------------------------------------------------
def collect_environment_snapshot(conn: str, timeout: float, ground_alt_m: float,
                                 max_statustext: int = 10) -> dict:
    """Bounded, read-only observation. Never sends MAVLink. Returns a snapshot."""
    from pymavlink import mavutil  # lazy: only needed at runtime in the companion

    out = blank_snapshot()
    out["connection"] = conn
    try:
        m = mavutil.mavlink_connection(conn)
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"connect_failed: {e!r}")
        out["health"]["router"] = False
        out["health"]["telemetry"] = False
        out["verdict"]["result"], out["verdict"]["reason"] = ("TIMEOUT", "NO_VEHICLE_HEARTBEAT")
        return out

    _RECV = 1.0
    deadline = time.monotonic() + timeout
    candidates: dict[tuple, dict] = {}
    selected_key = None

    while time.monotonic() < deadline:
        msg = m.recv_match(blocking=True, timeout=_RECV)
        if msg is None:
            continue
        t = msg.get_type()
        if t == "HEARTBEAT":
            out["any_heartbeat_seen"] = True
            key = (msg.get_srcSystem(), msg.get_srcComponent())
            frame = {
                "system_id": msg.get_srcSystem(),
                "component_id": msg.get_srcComponent(),
                "autopilot": msg.autopilot,
                "type": msg.type,
                "base_mode": msg.base_mode,
                "custom_mode": msg.custom_mode,
            }
            candidates[key] = frame
            chosen = select_vehicle(list(candidates.values()))
            if chosen is not None:
                selected_key = (chosen["system_id"], chosen["component_id"])
                out["vehicle_observed"] = True
                out["vehicle"]["system_id"] = chosen["system_id"]
                out["vehicle"]["component_id"] = chosen["component_id"]
                out["vehicle"]["vehicle_type"] = chosen["type"]
                out["vehicle"]["autopilot_type"] = chosen["autopilot"]
            # keep the selected vehicle's armed/mode fresh
            if selected_key is not None and key == selected_key:
                out["vehicle"]["armed"] = bool(msg.base_mode & MAV_MODE_FLAG_SAFETY_ARMED)
                out["vehicle"]["custom_mode"] = msg.custom_mode
                try:
                    out["vehicle"]["mode"] = mavutil.mode_string_v10(msg)
                except Exception:  # noqa: BLE001
                    pass
            continue

        # non-vehicle traffic (sysid 0 etc.) never drives vehicle truth
        if selected_key is not None and (msg.get_srcSystem(), msg.get_srcComponent()) != selected_key:
            # accept telemetry only from the selected vehicle system
            if msg.get_srcSystem() != selected_key[0]:
                continue
        if t == "GPS_RAW_INT":
            out["gps"]["fix_type"] = msg.fix_type
            out["gps"]["satellites_visible"] = msg.satellites_visible
        elif t == "EKF_STATUS_REPORT":
            out["ekf"]["flags"] = msg.flags
            out["ekf"]["pos_horiz_abs"] = bool(msg.flags & EKF_POS_HORIZ_ABS)
        elif t == "GLOBAL_POSITION_INT":
            out["position"]["relative_altitude_m"] = msg.relative_alt / 1000.0
            out["position"]["latitude"] = msg.lat / 1e7
            out["position"]["longitude"] = msg.lon / 1e7
            out["position"]["absolute_altitude_m"] = msg.alt / 1000.0
        elif t == "SYS_STATUS":
            out["battery"]["voltage_v"] = (msg.voltage_battery / 1000.0
                                           if msg.voltage_battery != 65535 else None)
            out["battery"]["remaining_pct"] = (msg.battery_remaining
                                               if msg.battery_remaining != -1 else None)
        elif t == "MISSION_CURRENT":
            out["mission"]["current"] = msg.seq
        elif t == "STATUSTEXT":
            txt = getattr(msg, "text", "")
            if isinstance(txt, bytes):
                txt = txt.decode(errors="ignore")
            if txt and txt not in out["statustext"] and len(out["statustext"]) < max_statustext:
                out["statustext"].append(txt)

    out["health"]["router"] = out["any_heartbeat_seen"]
    out["health"]["telemetry"] = out["vehicle_observed"]
    result, reason = evaluate_post_flight(out, ground_alt_m)
    out["verdict"]["result"] = result
    out["verdict"]["reason"] = reason
    out["verdict"]["environment_verified"] = (result == "PASS")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="DVD read-only environment verifier (OVL-5)")
    p.add_argument("--conn", default="tcp:127.0.0.1:5760")
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--ground-alt", type=float, default=0.5)
    p.add_argument("--json", action="store_true", help="emit JSON snapshot (default)")
    args = p.parse_args(argv)
    try:
        snap = collect_environment_snapshot(args.conn, args.timeout, args.ground_alt)
    except Exception as e:  # noqa: BLE001  (never leak a traceback to the route)
        snap = blank_snapshot()
        snap["errors"].append(f"verifier_internal_error: {e!r}")
        snap["verdict"]["result"] = "ERROR"
        snap["verdict"]["reason"] = "VERIFIER_INTERNAL_ERROR"
    print(json.dumps(snap))
    return 0


if __name__ == "__main__":
    sys.exit(main())
