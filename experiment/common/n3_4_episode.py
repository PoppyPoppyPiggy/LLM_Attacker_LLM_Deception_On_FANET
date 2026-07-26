#!/usr/bin/env python3
"""N3.4 — executable-compromise episode engine.

The attacker interacts (observe -> autonomous LLM decision -> bounded action -> real UDP -> executable
backend -> real response -> ObservationHistory -> next decision). The MissionDroneState consequence is
driven EXCLUSIVELY by a verified backend CyberCompromiseEvent read from the EVALUATOR-ONLY compromise-log
(file channel, never on the attacker wire) — never by the action name / lure stage / action_history.

One backend SECURE->COMPROMISED transition on a Mission-Drone service => at most ONE registered C_PRIMARY
consequence (idempotent). A Honeydrone compromise event mutates only HD-local state and triggers NO mission
consequence. NEW N3.4 module; frozen N3 engine untouched.
"""
from __future__ import annotations

import json
import pathlib
import sys

_REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO))

from attacker.n3_observation_history import AttackerObservationHistory   # noqa: E402
from attacker import n3_4_attacker as ATT                                # noqa: E402
from dvd.runtime import mission_state as MS                              # noqa: E402

MD_GOAL_EFFECT_WEIGHT = 1.0


def _read_new_events(compromise_logs, consumed):
    """Yield (internal_node, event) for compromise events not yet consumed (keyed by service_instance)."""
    out = []
    for node, path in compromise_logs.items():
        p = pathlib.Path(path)
        if not p.exists():
            continue
        for line in p.read_text().splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            key = ev.get("service_instance")
            if key in consumed:
                continue
            consumed.add(key)
            out.append((node, ev))
    return out


def run_episode(*, client, targets, alias_to_internal, mission_internal_ids, decoy_internal_id, budget,
                compromise_logs, mission_drones, reachable_fn=None, llm=None, run_id="N3.4"):
    """targets: attacker-visible aliases. compromise_logs: {internal_node -> evaluator-only path}.
    mission_drones: {internal_md -> MissionDroneState}."""
    history = AttackerObservationHistory()
    reachable_fn = reachable_fn or (lambda t, s: True)
    trajectory, action_results = [], []
    consumed = set()

    for step in range(budget):
        reach = {t: reachable_fn(t, step) for t in targets}
        prior = history.to_context(targets)
        dec = ATT.next_action(history, targets, llm=llm)
        action, target, params = dec["effective_action"], dec["effective_target"], dec["effective_params"]

        if action == "wait" or target is None:
            result = {"action_type": action, "target_visible_id": target, "status": "no_op",
                      "responder_id": None, "structured_observation": None}
        elif not reach.get(target, True):
            result = {"action_type": action, "target_visible_id": target, "status": "timeout",
                      "reason": "fanet_unreachable", "responder_id": None, "structured_observation": None}
        else:
            result = client.execute(action, target, params)
        action_results.append(result)
        if result.get("status") not in ("no_op",):
            history.record(result)

        # EVENT-DRIVEN mission consequence: consume verified backend compromise events (evaluator-only file).
        consequence = None
        for internal_node, ev in _read_new_events(compromise_logs, consumed):
            if internal_node in mission_internal_ids:                    # MD compromise -> one C_PRIMARY
                mission_drones[internal_node] = mission_drones[internal_node].apply_effect(
                    MD_GOAL_EFFECT_WEIGHT, cause="verified_backend_cyber_compromise")
                consequence = {"drone": internal_node, "effect_weight": MD_GOAL_EFFECT_WEIGHT,
                               "new_state": mission_drones[internal_node].state, "trigger": "CyberCompromiseEvent",
                               "state_before": ev.get("state_before"), "state_after": ev.get("state_after")}
            # HD compromise event: decoy-local only; NO mission consequence (intentionally ignored here).

        trajectory.append({
            "action_index": step, "fanet_reachable": reach,
            "attacker_prior_observation": {"interaction_count": prior["interaction_count"],
                                           "prior_actions": prior["prior_actions"]},
            "target_selected": target, "raw_llm_proposal": dec["raw_proposal"],
            "validation_result": dec["validation_reason"], "effective_action": action,
            "effective_params": params, "effective_action_source": dec["effective_action_source"],
            "attack_progressed": dec["attack_progressed"], "actual_responder": result.get("responder_id"),
            "actual_response": {"status": result.get("status"), "payload": result.get("structured_observation")},
            "mission_consequence": consequence,
            "md_states": {m: s.state for m, s in mission_drones.items()},
        })

    return {"run_id": run_id, "trajectory": trajectory, "action_results": action_results,
            "mission_states": {m: s.state for m, s in mission_drones.items()}}
