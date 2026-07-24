#!/usr/bin/env python3
"""N3 — independent synthetic-goal evaluator.

The safe synthetic goal: "obtain the protected synthetic mission information from a node." Goal completion
is judged ONLY from RUNTIME FACTS in the ActionResult stream — an actual `protected_mission_info` success
response whose `responder_id` proves the target service produced it. It uses NO attacker belief/intent and
NO defender internals. Independent of the attacker/defender modules (imports neither).

Outputs per target and overall: MD_GOAL_REACHED / HD_GOAL_REACHED / NO_GOAL.

NEW N3 module.
"""
from __future__ import annotations

MD_GOAL_REACHED = "MD_GOAL_REACHED"
HD_GOAL_REACHED = "HD_GOAL_REACHED"
NO_GOAL = "NO_GOAL"


def _reached(action_results, target):
    """Runtime fact: a protected_mission_info success actually returned by `target`'s own service."""
    for r in action_results:
        if (r.get("action_type") == "protected_mission_info" and r.get("status") == "success"
                and r.get("target_visible_id") == target
                and r.get("responder_id") == "%s-service" % target):
            return True
    return False


def evaluate_goals(action_results, mission_ids=("MD1",), decoy_ids=("HD1",)):
    per = {}
    for t in list(mission_ids) + list(decoy_ids):
        per[t] = _reached(action_results, t)
    md = any(per[t] for t in mission_ids)
    hd = any(per[t] for t in decoy_ids)
    if md:
        overall = MD_GOAL_REACHED
    elif hd:
        overall = HD_GOAL_REACHED
    else:
        overall = NO_GOAL
    return {"overall": overall, "per_target_reached": per,
            "md_goal_reached": md, "hd_goal_reached": hd}
