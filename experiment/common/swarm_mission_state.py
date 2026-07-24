#!/usr/bin/env python3
"""N3 — Swarm mission-state evaluator (feasibility foundation, minimal).

Composes per-Mission-Drone operational states (dvd/runtime/mission_state.py) with FANET reachability
G(t) into the PRE-REGISTERED survivability ENDPOINT PANEL. There is deliberately NO single weighted
survivability score (repo rule: no arbitrary weighted survivability score); every endpoint derives from
actual modeled state.

Coupling rule (design §FANET/Mission Coupling): a Mission Drone is MISSION-CAPABLE iff BOTH its modeled
operational state is OPERATIONAL AND it is FANET-reachable via required paths in G(t). An operational-
but-disconnected drone is not mission-capable; a reachable-but-degraded drone is not mission-capable.

This module is NEW and additive; it modifies no frozen N2 mechanism/policy/weight/evidence semantic.
"""
from __future__ import annotations

from dataclasses import dataclass

from dvd.runtime import mission_state as MS  # type: ignore

COMPLETED = "completed"
DEGRADED_COMPLETION = "degraded-completion"
FAILED = "failed"


@dataclass(frozen=True)
class MissionRequirement:
    """Pre-registered mission requirement. `min_capable` mission-capable drones from `required_ids`
    must hold for the mission to be satisfied. Constants are pre-registered, not tuned to a result."""
    required_ids: frozenset
    min_capable: int


def snapshot(drones: dict, reachable_ids: set, requirement: MissionRequirement) -> dict:
    """One time-point evaluation of the endpoint panel from actual states + G(t) reachability.

    drones: {drone_id -> MissionDroneState}. reachable_ids: set of drone_ids FANET-reachable at t.
    Returns state-derived endpoints; no weighting.
    """
    initial = len(drones) or 1
    required = requirement.required_ids
    n_required = len(required) or 1
    capable = {d for d, st in drones.items() if st.mission_capable(reachable=d in reachable_ids)}
    available = {d for d, st in drones.items() if st.is_available()}
    reachable_required = {d for d in required if d in reachable_ids}
    capable_required = {d for d in required
                        if drones[d].mission_capable(reachable=d in reachable_ids)}
    return {
        "MDA": round(len(capable) / initial, 6),                       # mission-capable / initial
        "available_fraction": round(len(available) / initial, 6),      # not-fully-lost / initial
        "MR": round(len(reachable_required) / n_required, 6),          # reachable required / required
        "mission_capable_ids": sorted(capable),
        "capable_required_ids": sorted(capable_required),
        "meets_requirement": len(capable_required) >= requirement.min_capable,
        "per_drone_state": {d: st.state for d, st in sorted(drones.items())},
    }


def evaluate_timeline(timeline: list, requirement: MissionRequirement) -> dict:
    """Evaluate a sequence of time-points into the endpoint panel + TMD + mission completion.

    timeline: ordered list of {"t": <number/index>, "drones": {id->MissionDroneState}, "reachable": set}.
    Returns MDA(t)/MR(t) series, Time-to-Mission-Degradation, and completion class.
    """
    series = []
    tmd = None
    for pt in timeline:
        snap = snapshot(pt["drones"], set(pt.get("reachable", set())), requirement)
        snap["t"] = pt["t"]
        series.append(snap)
        if tmd is None and not snap["meets_requirement"]:
            tmd = pt["t"]                                              # first violation
    final = series[-1] if series else None
    if final is None:
        completion = FAILED
    elif final["meets_requirement"] and all(
            s.state == MS.OPERATIONAL for s in timeline[-1]["drones"].values()):
        completion = COMPLETED
    elif final["meets_requirement"]:
        completion = DEGRADED_COMPLETION                              # met, but some drone degraded
    else:
        completion = FAILED
    return {
        "MDA_series": [(s["t"], s["MDA"]) for s in series],
        "MR_series": [(s["t"], s["MR"]) for s in series],
        "time_to_mission_degradation": tmd,                          # None => never degraded below req
        "mission_completion": completion,
        "final": final,
        "snapshots": series,
    }
