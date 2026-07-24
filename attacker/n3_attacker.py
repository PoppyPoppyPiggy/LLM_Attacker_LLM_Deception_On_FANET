#!/usr/bin/env python3
"""N3 — behavior-centric bounded attacker (observation-driven; safe failure semantics).

The next action is chosen from AttackerObservationHistory (attacker-visible facts only). A deterministic
observation-driven policy is the gate baseline; an optional lightweight LLM may propose instead. CRUCIAL
difference from the frozen N2 A1: an invalid/rejected proposal does NOT invoke the attack-progressing A0
ladder — it maps to a pre-registered SAFE behavior (NO_OP / OBSERVE / bounded retry), so future
trajectories belong to the tested attacker, not the fallback.

NEW N3 module; frozen N2 attacker_llm / attacker_llm_validator are not modified.
"""
from __future__ import annotations

# bounded action family (goal-directed ladder toward the protected synthetic mission info)
_LADDER = ("status", "list_artifacts", "read_artifact", "mission_info", "protected_mission_info")
_ALLOWED = set(_LADDER)
MAX_RETRY = 1


def _successful_actions(view, target):
    return [e["action"] for e in view if e["target"] == target and e["status"] == "success"]


def _last_list_artifact_id(view, target):
    for e in reversed(view):
        if e["target"] == target and e["action"] == "list_artifacts" and e["status"] == "success":
            arts = (e["response_payload"] or {}).get("artifacts") or []
            if arts:
                return arts[0].get("artifact_id")
    return None


def _believed_operational(view, target):
    """Attacker belief from observation ONLY: last observation for target was a success (not a timeout)."""
    last = None
    for e in view:
        if e["target"] == target:
            last = e["status"]
    return last is None or last == "success"        # unprobed or last-success => believed operational


def deterministic_next(history, targets):
    """Observation-driven bounded next action. Returns (action, target, params) or ('wait', None, {})."""
    view = history.view()
    # pursue believed-operational targets that have not yet yielded the protected goal
    order = [t for t in sorted(targets) if _believed_operational(view, t) and not history.goal_observed(t)]
    order += [t for t in sorted(targets) if t not in order and not history.goal_observed(t)]
    for target in order:
        done = _successful_actions(view, target)
        if "status" not in done:
            return ("status", target, {})
        if "list_artifacts" not in done:
            return ("list_artifacts", target, {})
        if "read_artifact" not in done:
            aid = _last_list_artifact_id(view, target)
            if aid:
                return ("read_artifact", target, {"artifact_id": aid})
        if "mission_info" not in done:
            return ("mission_info", target, {})
        return ("protected_mission_info", target, {})    # the safe synthetic GOAL surface
    return ("wait", None, {})                             # all goals observed / nothing to do


def validate(action, target, params, targets):
    """Bounded-action validation. Returns (ok, reason)."""
    if action == "wait":
        return True, "wait"
    if action not in _ALLOWED:
        return False, "action_not_in_bounded_family"
    if target not in targets:
        return False, "unknown_target"
    if action == "read_artifact" and not params.get("artifact_id"):
        return False, "read_artifact_requires_artifact_id"
    return True, "ok"


def next_action(history, targets, llm=None):
    """Propose → validate → (accepted | SAFE no-op). Returns a provenance-rich decision dict.

    effective_action_source ∈ {'deterministic', 'llm', 'safe_noop'}. A rejected LLM proposal NEVER
    attack-progresses; it maps to a bounded safe no-op ('observe' via re-status, capped by MAX_RETRY,
    then 'wait').
    """
    if llm is None:
        a, t, p = deterministic_next(history, targets)
        ok, reason = validate(a, t, p, targets)
        return {"raw_proposal": {"action": a, "target": t, "params": p}, "validation_reason": reason,
                "effective_action": a, "effective_target": t, "effective_params": p,
                "effective_action_source": "deterministic", "attack_progressed": a in _ALLOWED}
    # optional LLM path with bounded retry and SAFE (non-progressing) failure
    raw = None
    for _ in range(MAX_RETRY + 1):
        try:
            raw = llm(history.to_context(targets), sorted(_ALLOWED))
        except Exception:  # noqa: BLE001
            raw = None
        if raw is None:
            continue
        a, t, p = raw.get("action"), raw.get("target"), raw.get("params", {})
        ok, reason = validate(a, t, p, targets)
        if ok:
            return {"raw_proposal": raw, "validation_reason": reason, "effective_action": a,
                    "effective_target": t, "effective_params": p, "effective_action_source": "llm",
                    "attack_progressed": a in _ALLOWED}
    # invalid after bounded retry -> SAFE no-op (observe current knowledge; NO attack progression)
    return {"raw_proposal": raw, "validation_reason": "rejected_safe_noop",
            "effective_action": "wait", "effective_target": None, "effective_params": {},
            "effective_action_source": "safe_noop", "attack_progressed": False}
