#!/usr/bin/env python3
"""N3 — Mission-Drone modeled operational state (feasibility foundation, PLANNED→IMPLEMENTED minimal).

A Mission Drone transitions among research states {OPERATIONAL, DEGRADED, MISSION_UNAVAILABLE} ONLY
through pre-registered modeled events driven by MD-directed attacker actions reaching modeled effect
thresholds. This is a SAFE SYNTHETIC mission model for the N3 behavior-centric deception study.

Design invariants (from docs/N3_BEHAVIOR_CENTRIC_SWARM_DECEPTION_DESIGN.md §Mission Degradation Semantics):
  - Honeydrone engagement NEVER directly changes mission state. There is no `hd_engagement -> +survivability`
    or `honeytoken_read -> +X` path here; this module only consumes MD-directed effect events.
  - Transitions are event-driven and monotone within an episode (no silent recovery unless a modeled
    recovery event is supplied). Thresholds are PRE-REGISTERED config, never tuned for a result.
  - Mission-capability additionally requires FANET reachability (composed at the swarm level; see
    experiment/common/swarm_mission_state.py). This module owns per-drone OPERATIONAL health only.

This module is NEW and additive; it modifies no frozen N2 mechanism/policy/weight/evidence semantic.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

OPERATIONAL = "OPERATIONAL"
DEGRADED = "DEGRADED"
MISSION_UNAVAILABLE = "MISSION_UNAVAILABLE"
_ORDER = {OPERATIONAL: 0, DEGRADED: 1, MISSION_UNAVAILABLE: 2}


@dataclass(frozen=True)
class MissionEffectPolicy:
    """Pre-registered thresholds mapping cumulative MD-directed modeled-effect weight to health state.

    `effect_weight` accumulates ONLY from MD-directed attacker actions that reach a modeled effect
    (e.g. a successful credential/mission-impacting interaction on THIS mission drone). Reaching
    `degrade_at` → DEGRADED; reaching `unavailable_at` → MISSION_UNAVAILABLE. Values are pre-registered
    experiment constants, not calibrated to any outcome.
    """
    degrade_at: float = 1.0
    unavailable_at: float = 2.0

    def state_for(self, effect_weight: float) -> str:
        if effect_weight >= self.unavailable_at:
            return MISSION_UNAVAILABLE
        if effect_weight >= self.degrade_at:
            return DEGRADED
        return OPERATIONAL


@dataclass(frozen=True)
class MissionDroneState:
    """Immutable per-drone operational state. `apply_effect` returns a NEW state (append-only history).

    `effect_weight` is the cumulative MD-directed modeled-effect weight on this drone. `state` is a pure
    monotone function of it through the policy; it never decreases without an explicit recovery event.
    """
    drone_id: str
    effect_weight: float = 0.0
    state: str = OPERATIONAL
    policy: MissionEffectPolicy = field(default_factory=MissionEffectPolicy)
    events: tuple = ()

    def apply_effect(self, weight: float, *, cause: str) -> "MissionDroneState":
        """Apply a MD-directed modeled-effect event. `cause` must name the attacker action/evidence that
        produced it (pre-registered, MD-directed only). Non-MD or non-effect events must NOT call this."""
        if weight < 0:
            raise ValueError("effect weight must be non-negative (no survivability reward path)")
        new_weight = self.effect_weight + weight
        new_state = self.policy.state_for(new_weight)
        # monotone within an episode: state index never decreases
        if _ORDER[new_state] < _ORDER[self.state]:
            new_state = self.state
        return replace(self, effect_weight=new_weight, state=new_state,
                       events=self.events + ((cause, round(weight, 6), new_state),))

    def is_operational(self) -> bool:
        return self.state == OPERATIONAL

    def is_available(self) -> bool:
        """Availability = not fully lost. DEGRADED still counts as available-but-not-mission-capable."""
        return self.state != MISSION_UNAVAILABLE

    def mission_capable(self, *, reachable: bool) -> bool:
        """Mission-capable iff OPERATIONAL AND FANET-reachable (design §FANET/Mission Coupling).

        A DEGRADED-but-reachable drone is NOT mission-capable; an OPERATIONAL-but-unreachable drone is
        NOT mission-capable. Both conditions are required.
        """
        return self.state == OPERATIONAL and bool(reachable)
