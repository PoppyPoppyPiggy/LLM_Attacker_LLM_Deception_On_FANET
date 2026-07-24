#!/usr/bin/env python3
"""N3 — DefenderObservableHistory: a minimal read-only view of ONLY what the Honeydrone legitimately
observed. It carries NO attacker cognition (belief/target-value/suspicion/ranking/plan/intent) and NO
evaluator ground truth. It is the sole legitimate context for context-aware N3-H3/H4 selection.
"""
from __future__ import annotations

_FORBIDDEN = frozenset({"node_type_belief_score", "target_value_score", "deception_suspicion_score",
                        "target_rankings", "current_plan", "switch_intent", "is_honeytoken",
                        "_evaluator", "ground_truth_role", "expected_best_rule"})


class DefenderObservableHistory:
    """Append-only, defender-observable interaction record (evaluator-side; never attacker-visible)."""

    def __init__(self):
        self._events = []

    def observe(self, *, action_type, surface_id, artifact_id=None, locally_successful, local_state):
        # reject any attacker-cognition / ground-truth key defensively
        bad = _FORBIDDEN & set(local_state or {})
        if bad:
            raise ValueError("DefenderObservableHistory rejects attacker cognition / ground truth: %s" % sorted(bad))
        idx = len(self._events)
        repeats = sum(1 for e in self._events if e["action_type"] == action_type and e.get("artifact_id") == artifact_id)
        self._events.append({"interaction_index": idx, "action_type": action_type, "surface_id": surface_id,
                             "artifact_id": artifact_id, "locally_successful": bool(locally_successful),
                             "repeat_count": repeats, "local_state": dict(local_state or {})})
        return self._events[-1]

    def view(self):
        return [dict(e) for e in self._events]

    def repeat_count(self, action_type, artifact_id=None):
        return sum(1 for e in self._events if e["action_type"] == action_type and e.get("artifact_id") == artifact_id)

    def prior_interaction_count(self):
        return len(self._events)
