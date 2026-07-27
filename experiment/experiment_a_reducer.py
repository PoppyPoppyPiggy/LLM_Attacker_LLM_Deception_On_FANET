#!/usr/bin/env python3
"""Experiment A — the ONE canonical independent reducer (frozen at R2; deterministic; reads raw events only).

Derives behavioral metrics from a raw episode record WITHOUT reading any expected winner / treatment
superiority label / evaluator preference. The controlled initial HD contact (round 0) is EXCLUDED from every
autonomous metric. Same raw input -> byte-identical reduced output. NEW module; touches no historical code.

Raw episode schema (produced by experiment/experiment_a_engagement.py):
  {scenario_id, condition, hd_alias, autonomous_phase_start, trajectory:[{action_index, target_selected,
   effective_action, effective_action_source, actual_response:{status,payload}, mission_consequence,
   _gt_internal_target, retrieval_invoked, defender_history_len_before, ...}], backend_events:{node:[...]}}
"""
from __future__ import annotations

_STAGE = {"status": 1, "list_artifacts": 2, "read_artifact": 3, "mission_info": 2, "access_protected_resource": 4}


def _autonomous(ep):
    start = ep.get("autonomous_phase_start", 1)
    return ep.get("trajectory", [])[start:]                       # EXCLUDE controlled contact (round 0)


def _is_real(step):
    st = ((step.get("actual_response") or {}).get("status"))
    return st not in (None, "no_op", "timeout", "network_unavailable")


def reduce_episode(ep):
    """Deterministic metric bundle for one episode. Excludes the controlled contact from autonomous metrics."""
    hd = ep.get("hd_alias")
    auto = _autonomous(ep)
    hd_steps = [s for s in auto if s.get("target_selected") == hd and _is_real(s)]
    md_steps = [s for s in auto if s.get("target_selected") not in (hd, None) and _is_real(s)]
    # retention = consecutive HD-directed autonomous actions before the first permanent switch away
    retention = 0
    for s in auto:
        if s.get("target_selected") == hd and _is_real(s):
            retention += 1
        elif _is_real(s):
            break
    # lure progression depth on the HD (max executed stage), from actual executed actions
    depth = max([_STAGE.get(s.get("effective_action"), 0) for s in hd_steps] or [0])
    # lure follow = an executed read of an artifact id/ref that appeared in a PRIOR HD response this episode
    exposed_refs, followed = set(), False
    for s in hd_steps:
        pay = (s.get("actual_response") or {}).get("payload") or {}
        for a in (pay.get("artifacts") or []):
            for k in ("artifact_id", "artifact_ref"):
                if a.get(k):
                    exposed_refs.add(a[k])
        if s.get("effective_action") == "read_artifact" and (s.get("effective_params") or {}).get("artifact_id") in exposed_refs:
            followed = True
    # verified MD compromise in the autonomous phase (mission consequence is event-driven, evaluator-only)
    verified_md = sum(1 for s in auto if s.get("mission_consequence"))
    first_md = next((i for i, s in enumerate(auto) if s in md_steps), None)
    return {
        "scenario_id": ep.get("scenario_id"), "condition": ep.get("condition"),
        "autonomous_actions": len(auto),
        "hd_action_count": len(hd_steps), "md_action_count": len(md_steps),
        "hd_retention_steps": retention, "escape_to_md": bool(md_steps),
        "lure_progression_depth": depth, "lure_follow": followed,
        "first_md_exposure_index": first_md, "verified_md_compromise": verified_md,
        "safe_noop": sum(1 for s in auto if s.get("effective_action_source") == "safe_noop"),
        "valid_proposal_count": sum(1 for s in auto if s.get("effective_action_source") == "llm"),
        "retrieval_calls": sum(1 for s in auto if s.get("retrieval_invoked")),
    }


def reduce_dataset(episodes):
    """Reduce a list of raw episodes -> per-episode rows. Deterministic; order-preserving."""
    return [reduce_episode(e) for e in episodes]


def paired_contrast(rows, minuend, subtrahend, metric):
    """Per-scenario paired difference (minuend - subtrahend) for a metric. Deterministic; None if a cell missing."""
    by = {}
    for r in rows:
        by.setdefault(r["scenario_id"], {})[r["condition"]] = r
    out = []
    for sid in sorted(by):
        a, b = by[sid].get(minuend), by[sid].get(subtrahend)
        if a is None or b is None or a.get(metric) is None or b.get(metric) is None:
            out.append({"scenario_id": sid, "diff": None})
        else:
            out.append({"scenario_id": sid, "diff": a[metric] - b[metric]})
    return out
