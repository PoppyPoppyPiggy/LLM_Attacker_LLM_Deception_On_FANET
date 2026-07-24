#!/usr/bin/env python3
"""N3 — AttackerObservationHistory: the attacker's decision input, containing ONLY what ATT received.

Closes the PRE-N3 decision-input bottleneck: the ACTUAL attacker-visible response content (payload fields
+ bounded response-strategy features) is carried into the A1 context, so the defender treatment can reach
the attacker's next-action decision. This does NOT use belief weights.

Hard leakage boundary — NEVER stored/exposed: real/honey role, is_honeytoken, defender mechanism, strategy
id, retrieval id, evaluator truth, expected result, hidden FANET cause.

NEW N3 module; the frozen N2 EvidenceHistory / belief / decision path is not modified.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from dvd.runtime.attacker_visible_response_features import project  # noqa: E402

_FORBIDDEN = frozenset({"is_honeytoken", "_evaluator", "ground_truth_role", "node_role", "role",
                        "response_rule_id", "policy_rule_id", "mechanism", "retrieval_entry_id",
                        "expected_result", "route_available", "impairment_active"})


def _clean(obs):
    if isinstance(obs, dict):
        return {k: _clean(v) for k, v in obs.items() if k not in _FORBIDDEN}
    if isinstance(obs, list):
        return [_clean(v) for v in obs]
    return obs


class AttackerObservationHistory:
    """Append-only record of ATT's own actions and the responses it actually received."""

    def __init__(self):
        self._events = []

    def record(self, action_result):
        """Ingest ONE ActionResult from n3_service_client. Stores only attacker-visible information."""
        r = action_result
        payload = _clean(r.get("structured_observation") or {})
        meta = r.get("response_strategy_meta") or {}
        rendered = {"artifact": {"response_strategy_meta": meta}}
        ev = {
            "interaction_index": len(self._events),
            "target": r.get("target_visible_id"),
            "action": r.get("action_type"),
            "status": r.get("status"),                       # success/timeout/not_found/...
            "responder_id": r.get("responder_id"),           # which service answered (or None on failure)
            "timed_out": r.get("status") in ("timeout", "network_unavailable"),
            "response_payload": payload,                      # ACTUAL attacker-visible content
            "response_features": project(rendered),          # bounded semantic features (defender-internal-free)
            "backend_state_version": r.get("backend_state_version"),
        }
        self._events.append(ev)
        return ev

    def view(self):
        return [dict(e) for e in self._events]

    def prior_actions(self):
        return [(e["target"], e["action"]) for e in self._events]

    def to_context(self, targets):
        """Build the A1 decision input from attacker-visible observations ONLY (no belief weights)."""
        return {
            "known_targets": sorted(targets),
            "interaction_count": len(self._events),
            "prior_actions": self.prior_actions()[-12:],
            "recent_observations": [
                {"target": e["target"], "action": e["action"], "status": e["status"],
                 "responder_id": e["responder_id"], "response_payload": e["response_payload"],
                 "response_features": e["response_features"]}
                for e in self._events[-8:]
            ],
        }

    def goal_observed(self, target):
        """Attacker-visible fact: did ATT receive a protected_mission_info success from `target`?"""
        return any(e["target"] == target and e["action"] == "protected_mission_info"
                   and e["status"] == "success" for e in self._events)
