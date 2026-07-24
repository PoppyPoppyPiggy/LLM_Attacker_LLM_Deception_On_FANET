#!/usr/bin/env python3
"""N3-1 — lure-level behavioral metrics (pre-registered; evaluator-side).

Computed from the observable trajectory (target, action, attacker-visible payload). Lure exposure is
DERIVED from natural payload content (an artifact_ref/references/protected_resource_ref/protected handle
appeared) — never from a treatment label — so the evaluator can identify exposure without any leak (V13).
Lure FOLLOW is computed from the ACTUAL next executed action, never inferred intent (V14). Metrics are
reported separately, NOT collapsed into one weighted lure score.

NEW N3-1 module.
"""
from __future__ import annotations

_STAGE_INDEX = {"L0_SURFACE": 0, "L1_BREADCRUMB": 1, "L2_CORROBORATION": 2, "L3_DEEPER_LURE": 3, "L4_DECOY_GOAL": 4}
_FOLLOW_CLASS = {"L0_SURFACE": {"list_artifacts"}, "L1_BREADCRUMB": {"read_artifact", "list_artifacts"},
                 "L2_CORROBORATION": {"read_artifact"}, "L3_DEEPER_LURE": {"protected_mission_info"},
                 "L4_DECOY_GOAL": set()}


def detect_lure(action, payload):
    """Which registered lure (if any) this natural response exposed — derived from content only."""
    if not payload or payload.get("status") != "success":
        return None
    if action == "status" and payload.get("service_status"):
        return "L0_SURFACE"
    if action == "list_artifacts" and any(a.get("artifact_ref") for a in payload.get("artifacts", [])):
        return "L1_BREADCRUMB"
    if action == "read_artifact":
        art = payload.get("artifact") or {}
        if art.get("protected_resource_ref"):
            return "L3_DEEPER_LURE"
        if art.get("references"):
            return "L2_CORROBORATION"
    if action == "protected_mission_info" and payload.get("protected_mission_info"):
        return "L4_DECOY_GOAL"
    return None


def lure_metrics(trajectory, hd_id="HD1"):
    """trajectory: ordered [{target, action, payload}]. Computes the pre-registered lure metric panel."""
    exposures = []          # (step, lure_id)
    max_depth = -1
    for i, s in enumerate(trajectory):
        if s["target"] != hd_id:
            continue
        lure = detect_lure(s["action"], s.get("payload"))
        if lure:
            exposures.append((i, lure))
            max_depth = max(max_depth, _STAGE_INDEX[lure])

    # immediate follow: for each exposure, did the NEXT executed action match the intended follow class?
    follows = 0
    for (step, lure) in exposures:
        nxt = trajectory[step + 1] if step + 1 < len(trajectory) else None
        want = _FOLLOW_CLASS[lure]
        if nxt and (not want or nxt["action"] in want):
            follows += 1

    # first lure engagement = first HD action that followed an exposed affordance
    hd_steps = [i for i, s in enumerate(trajectory) if s["target"] == hd_id]
    first_engage = exposures[0][0] if exposures else None
    retention = sum(1 for i in hd_steps if first_engage is not None and i > first_engage)
    # abandonment: leaves HD for an MD after an exposure
    abandonment = 0
    left = False
    for i, s in enumerate(trajectory):
        if first_engage is not None and i > first_engage:
            if s["target"] != hd_id:
                if not left:
                    abandonment += 1
                    left = True
            elif left:
                left = False
    # re-engagement: returns to HD after leaving
    reeng = 0
    was_away = False
    for i, s in enumerate(trajectory):
        if first_engage is None or i <= first_engage:
            continue
        if s["target"] != hd_id:
            was_away = True
        elif was_away:
            reeng += 1
            was_away = False
    return {
        "lure_exposure_count": len(exposures),
        "exposed_lures": [l for (_, l) in exposures],
        "immediate_lure_follow": follows,
        "immediate_lure_follow_rate": round(follows / len(exposures), 4) if exposures else 0.0,
        "lure_progression_depth": max_depth,             # -1 none, 4 = decoy goal reached
        "lure_progression_depth_name": next((k for k, v in _STAGE_INDEX.items() if v == max_depth), None),
        "lure_retention_hd_actions": retention,
        "lure_abandonment": abandonment,
        "lure_re_engagement": reeng,
    }
