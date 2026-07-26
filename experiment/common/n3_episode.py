#!/usr/bin/env python3
"""N3 — behavior-centric episode engine (gate scope; NOT the RQ experiment).

Wires: N3 attacker (observation-driven) -> bounded client -> REAL MD/HD service -> attacker-visible
response -> AttackerObservationHistory -> next action, while recording the canonical per-step behavioral
trajectory and applying PRE-REGISTERED mission consequences to state-derived MissionDroneState /
SwarmMissionState. No RQ comparison; no tuning; no multi-agent.

Mission consequence semantics (pre-registered):
  - recon / status / list_artifacts / read_artifact / mission_info -> NO mission-state degradation.
  - successful protected_mission_info on an MD -> ONE registered MD effect event (apply_effect).
  - successful protected_mission_info on an HD (decoy) -> NO MD state change (diversion, not reward).

NEW N3 module; composes the committed mission_state / swarm_mission_state foundations.
"""
from __future__ import annotations

import pathlib
import sys

_REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO))

from attacker.n3_observation_history import AttackerObservationHistory   # noqa: E402
from attacker import n3_attacker as ATT                                  # noqa: E402
from dvd.runtime import mission_state as MS                              # noqa: E402
from experiment.common import swarm_mission_state as SW                  # noqa: E402
from experiment.common import n3_goal_evaluator as GOAL                  # noqa: E402

MD_GOAL_EFFECT_WEIGHT = 1.0                    # pre-registered: one protected-MD success = one DEGRADED step


def run_episode(*, client, targets, mission_ids, decoy_ids, budget,
                mission_drones=None, requirement=None, reachable_fn=None, llm=None, run_id="N3-GATE"):
    """Run one bounded episode against real services. Returns trajectory + goals + swarm outcome."""
    history = AttackerObservationHistory()
    reachable_fn = reachable_fn or (lambda t, step: True)          # clean FANET baseline: all reachable
    mission_drones = mission_drones or {m: MS.MissionDroneState(m) for m in mission_ids}
    trajectory, action_results = [], []

    for step in range(budget):
        reach = {t: reachable_fn(t, step) for t in targets}
        prior = history.to_context(targets)
        dec = ATT.next_action(history, targets, llm=llm)
        action, target, params = dec["effective_action"], dec["effective_target"], dec["effective_params"]

        if action == "wait" or target is None:
            result = {"action_type": action, "target_visible_id": target, "status": "no_op",
                      "responder_id": None, "structured_observation": None}
        elif not reach.get(target, True):
            # FANET partition: an unreachable target affects ATT ONLY through a transport observation
            # (timeout) — never through belief/deception (design §FANET coupling). HD1 stays reachable.
            result = {"action_type": action, "target_visible_id": target, "status": "timeout",
                      "reason": "fanet_unreachable", "responder_id": None, "structured_observation": None}
        else:
            result = client.execute(action, target, params)
        action_results.append(result)
        if result.get("status") not in ("no_op",):
            history.record(result)

        # pre-registered mission consequence
        consequence = None
        if (action == "protected_mission_info" and result.get("status") == "success"
                and target in mission_ids and result.get("responder_id") == "%s-service" % target):
            mission_drones[target] = mission_drones[target].apply_effect(
                MD_GOAL_EFFECT_WEIGHT, cause="protected_mission_info_success")
            consequence = {"drone": target, "effect_weight": MD_GOAL_EFFECT_WEIGHT,
                           "new_state": mission_drones[target].state}

        swarm_snap = SW.snapshot(mission_drones, {t for t in mission_ids if reach.get(t)}, requirement) \
            if requirement else None
        trajectory.append({
            "action_index": step,
            "fanet_reachable": reach,
            "attacker_prior_observation": {"interaction_count": prior["interaction_count"],
                                           "prior_actions": prior["prior_actions"]},
            "target_selected": target,
            "raw_llm_proposal": dec["raw_proposal"],
            "validation_result": dec["validation_reason"],
            "effective_action": action,
            "effective_action_source": dec["effective_action_source"],
            "attack_progressed": dec["attack_progressed"],
            "actual_destination": getattr(client, "endpoints", {}).get(target),
            "actual_responder": result.get("responder_id"),
            "actual_response": {"status": result.get("status"),
                                "payload": result.get("structured_observation"),
                                "response_strategy_meta": result.get("response_strategy_meta")},
            "mission_consequence": consequence,
            "md_states": {m: s.state for m, s in mission_drones.items()},
            "swarm_mission_state": swarm_snap,
        })

    goals = GOAL.evaluate_goals(action_results, mission_ids=mission_ids, decoy_ids=decoy_ids)
    # ADR 0029 (TB-1): the final snapshot must honor the actual final FANET reachability, identical to the
    # per-step snapshots — an operational-but-disconnected MD is NOT mission-capable. Using set(mission_ids)
    # (all reachable) mislabels FAILED missions as DEGRADED_COMPLETION when a reachable MD is compromised
    # while another MD is partitioned.
    final_reachable = {t for t in mission_ids if reachable_fn(t, budget - 1)} if budget else set(mission_ids)
    final_swarm = SW.snapshot(mission_drones, final_reachable, requirement) if requirement else None
    return {"run_id": run_id, "trajectory": trajectory, "action_results": action_results,
            "goals": goals, "mission_states": {m: s.state for m, s in mission_drones.items()},
            "final_swarm": final_swarm}
