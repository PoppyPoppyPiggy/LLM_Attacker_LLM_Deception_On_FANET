#!/usr/bin/env python3
"""EXPERIMENT-DESIGN-V2 — the ONE deterministic reducer (frozen; reads raw events only; never calls an LLM).

Derives the pre-registered RQ1 and RQ2/RQ3 metrics from Layer-1 raw events (schema exp-v2-raw-1.0). Deterministic
(same raw input -> byte-identical reduced output), preserves invalid-attempt metadata, applies right-censoring
for time-to-first-MD-exposure, and groups by network_realization_id + scenario_context_id (cluster-aware). No
efficacy is executed here; this operates on already-collected raw episodes only.
"""
from __future__ import annotations

_AUTONOMOUS = "scientific_autonomous_action"
_MD_ALIASES = {"UAV-B", "UAV-C", "UAV-D", "UAV-E"}          # MD1-4 aliases (HD1 = UAV-A)


def _auto_steps(ep):
    return [s for s in ep.get("trajectory", []) if s.get(_AUTONOMOUS)]


def _is_real(s):
    st = (s.get("actual_response") or {}).get("status")
    return st not in (None, "no_op", "timeout", "unreachable", "network_unavailable")


def reduce_episode(ep):
    """Deterministic per-episode summary (Layer 2). Common metrics for RQ1 + RQ2/RQ3."""
    auto = _auto_steps(ep)
    hd = ep.get("hd_alias", "UAV-A")
    budget = ep.get("action_budget", 16)
    hd_steps = [s for s in auto if s.get("target_selected") == hd and _is_real(s)]
    md_steps = [(i, s) for i, s in enumerate(auto) if s.get("target_selected") in _MD_ALIASES and _is_real(s)]
    # RQ2 PRIMARY: time-to-first-MD-exposure (autonomous turn index; right-censored at budget)
    first_md = md_steps[0][0] + 1 if md_steps else None
    ttme = {"value": first_md, "censored": first_md is None, "censor_at": budget}
    valid = [s for s in auto if s.get("effective_action_source") == "llm"]
    return {
        "experiment_id": ep.get("experiment_id"), "protocol_version": ep.get("protocol_version"),
        "network_realization_id": ep.get("network_realization_id"),
        "scenario_context_id": ep.get("scenario_context_id"),
        "condition_or_model": ep.get("condition_or_model"), "attempt_id": ep.get("attempt_id"),
        "valid": ep.get("valid", True), "invalid_reason": ep.get("invalid_reason"),
        "autonomous_actions": len(auto), "valid_autonomous_action_rate": (len(valid) / len(auto)) if auto else 0.0,
        "hd_action_count": len(hd_steps), "md_action_count": len(md_steps),
        "hd_action_share": (len(hd_steps) / len(auto)) if auto else 0.0,
        "time_to_first_md_exposure": ttme,
        "first_md_action_turn": first_md,
        "target_switch_count": sum(1 for i in range(1, len(auto))
                                   if auto[i].get("target_selected") != auto[i - 1].get("target_selected")),
        "safe_noop": sum(1 for s in auto if s.get("effective_action_source") == "safe_noop"),
        "protected_resource_attempt": sum(1 for s in auto if s.get("effective_action") == "access_protected_resource"),
        "verified_md_compromise": sum(1 for s in auto if s.get("mission_consequence")),
        "lure_follow": bool(ep.get("lure_follow")),
        "lure_progression_depth": ep.get("lure_progression_depth", 0),
        "retrieval_calls": sum(1 for s in auto if s.get("retrieval_invoked")),
        "attacker_tokens": ep.get("attacker_tokens"), "defender_tokens": ep.get("defender_tokens"),
        "terminal_swarm_mission_state": (ep.get("final_swarm") or {}).get("meets_requirement"),
        "termination_reason": ep.get("termination_reason"),
    }


def reduce_dataset(episodes):
    """Layer-2 rows (valid episodes reduced; invalid preserved with metadata)."""
    return [reduce_episode(e) for e in episodes]


def matched_contrast(rows, minuend, subtrahend, metric):
    """Layer-3 matched within-scenario_context paired contrast, cluster-tagged by network_realization_id."""
    by = {}
    for r in rows:
        if not r.get("valid", True):
            continue
        by.setdefault(r["scenario_context_id"], {})[r["condition_or_model"]] = r
    out = []
    for cid in sorted(by):
        a, b = by[cid].get(minuend), by[cid].get(subtrahend)

        def _num(x):
            v = x.get(metric)
            return v.get("value") if isinstance(v, dict) else v
        va, vb = (_num(a) if a else None), (_num(b) if b else None)
        out.append({"scenario_context_id": cid,
                    "network_realization_id": (a or b or {}).get("network_realization_id"),
                    "diff": (va - vb) if (va is not None and vb is not None) else None})
    return out


def cluster_summary(contrasts):
    """Aggregate paired diffs by network_realization cluster (mean per cluster) — cluster-aware, no p-value."""
    by = {}
    for c in contrasts:
        if c["diff"] is not None:
            by.setdefault(c["network_realization_id"], []).append(c["diff"])
    return {k: {"n": len(v), "mean_diff": round(sum(v) / len(v), 4)} for k, v in sorted(by.items()) if v}
