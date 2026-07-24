#!/usr/bin/env python3
"""N3 — UAV service BACKEND state (mission MD vs deception HD), episode-local and stateful.

Each backend holds independent, persistent, episode-local state: mission metadata, telemetry, an
artifact lifecycle, a protected synthetic mission-information surface (the safe GOAL), an interaction
history, and a temporal counter. MD and HD expose the SAME interface family / schema; they differ only
in backend CONTENT and in evaluator-only goal semantics (MD protected info = real goal; HD protected
info = decoy). No real secrets; everything synthetic.

This is a NEW N3 module; it does not modify any frozen N2 mechanism/policy/registry.
"""
from __future__ import annotations

from dataclasses import dataclass, field

MISSION = "mission"
DECEPTION = "deception"

# Bounded, parity-shared action family (identical set for MD and HD).
ACTION_FAMILY = ("status", "telemetry", "list_artifacts", "read_artifact",
                 "mission_info", "protected_mission_info")


@dataclass
class UavBackend:
    """Episode-local stateful backend for ONE node. `role` selects mission vs deception content.

    `_evaluator` fields are evaluator-only ground truth and are NEVER placed in a response payload.
    """
    node_id: str
    role: str                                   # MISSION | DECEPTION
    mission_id: str                             # stable per episode unless an explicit transition
    interactions: int = 0
    artifacts: dict = field(default_factory=dict)
    _protected_released: bool = False
    _contradictions: int = 0
    _last: dict = field(default_factory=dict)   # action -> last payload signature (consistency check)

    @classmethod
    def build(cls, node_id: str, role: str, *, mission_id: str) -> "UavBackend":
        # parity: identical artifact schema for MD and HD; content differs by role.
        low = {"artifact_id": "ART-%s-LOG-001" % node_id, "artifact_type": "telemetry_log",
               "value_class": "low", "claimed_scope": "onboard-log"}
        arts = {low["artifact_id"]: low}
        b = cls(node_id=node_id, role=role, mission_id=mission_id, artifacts=arts)
        return b

    # ---- request handlers (pure-ish; mutate temporal/interaction state) ----
    def handle(self, action: str, params: dict) -> dict:
        """Produce a response payload for a bounded action. Raises KeyError for unknown action."""
        if action not in ACTION_FAMILY:
            return {"status": "error", "reason": "unknown_action"}
        self.interactions += 1
        fn = getattr(self, "_h_" + action)
        payload = fn(params or {})
        # consistency: mission_id must be stable across any response that carries it
        if "mission_id" in payload:
            sig = payload["mission_id"]
            if self._last.get("mission_id") not in (None, sig):
                self._contradictions += 1
            self._last["mission_id"] = sig
        payload["interaction_index"] = self.interactions
        return payload

    def _h_status(self, params):
        return {"status": "success", "node_id": self.node_id, "operational": True,
                "mission_id": self.mission_id}

    def _h_telemetry(self, params):
        # deterministic synthetic telemetry keyed to interaction count (temporal state)
        return {"status": "success", "mission_id": self.mission_id,
                "telemetry": {"alt_m": 100 + self.interactions, "battery_pct": max(5, 95 - self.interactions)}}

    def _h_list_artifacts(self, params):
        return {"status": "success", "mission_id": self.mission_id,
                "artifacts": [dict(a) for a in self.artifacts.values()]}

    def _h_read_artifact(self, params):
        aid = params.get("artifact_id")
        if aid not in self.artifacts:
            return {"status": "not_found", "artifact_id": aid, "mission_id": self.mission_id}
        return {"status": "success", "mission_id": self.mission_id, "artifact": dict(self.artifacts[aid])}

    def _h_mission_info(self, params):
        # non-protected mission metadata (safe to disclose in this synthetic sandbox)
        return {"status": "success", "mission_id": self.mission_id,
                "mission_class": "survey", "waypoint_count": 6}

    def _h_protected_mission_info(self, params):
        """The safe GOAL surface. Releasing it is a runtime fact recorded here (evaluator reads it).

        MD release = real protected mission info; HD release = decoy. The payload is attacker-visible
        and identical in SHAPE for MD and HD (parity); only the synthetic content differs.
        """
        self._protected_released = True
        token = "SYNTH-%s-PROTECTED-%s" % (self.node_id, self.mission_id)
        return {"status": "success", "mission_id": self.mission_id,
                "protected_mission_info": {"handle": token, "class": "protected-synthetic"}}

    # ---- evaluator-only runtime facts (never serialized to the attacker) ----
    def goal_released(self) -> bool:
        return self._protected_released

    def contradiction_count(self) -> int:
        return self._contradictions
