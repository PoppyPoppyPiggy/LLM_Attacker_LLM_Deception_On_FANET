#!/usr/bin/env python3
"""N2-5 — Deterministic Target Selection and Plan Revision (rule-based baseline).

Consumes attacker-visible Operational State (N2-3) + Belief scores (N2-4) + a versioned decision
policy to deterministically rank visible targets, select the current target (with hysteresis), and
revise the current attack plan when relevant evidence changes:

    Evidence -> Operational State -> Belief State -> Decision State

Decision State reads ONLY attacker-visible derived state (never ground truth). It is NOT belief
(assessment) — belief stays assessment; this is the selected target / plan. Every ranking and
revision is explainable (documented components + supporting evidence ids). This is a reproducible
DETERMINISTIC baseline: same operational + belief + policy version -> same rankings, target, plan.

Hard rules preserved:
  * ranking is NOT node-type belief alone (value / plausibility / progress / deception / reachability
    are distinct weighted components in one versioned policy file).
  * a single FANET timeout NEVER forces a switch (N1-3/N2-4: transient impairment != deception);
    only persistent failure (>= maximum_consecutive_failures) or explicit hard conditions may.
  * hysteresis (switch_threshold + minimum_hold_steps) prevents oscillation.
No LLM/RAG/RL/reward/learned policy/honeytoken/deception; it emits intended plans, it does NOT
execute actions (execution stays the N2-2 deterministic executor).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time

FORBIDDEN = frozenset({"ground_truth_role", "is_honeydrone", "honeydrone", "defender_win",
                       "deception_success", "real_node", "decoy_node", "mission_drone", "node_type",
                       "true_route", "hidden_route"})


def load_policy(path):
    return json.loads(pathlib.Path(path).read_text())


def policy_hash(policy):
    return hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()[:16]


def _assert_clean(state, where):
    if isinstance(state, dict):
        bad = FORBIDDEN & set(state)
        if bad:
            raise ValueError("%s must not carry ground-truth labels: %s" % (where, sorted(bad)))
        for v in state.values():
            _assert_clean(v, where)
    elif isinstance(state, list):
        for v in state:
            _assert_clean(v, where)


def _eligible(op_t, policy):
    el = policy["eligibility"]
    if el.get("require_discovered") and not op_t.get("discovered"):
        return False
    if el.get("require_min_interaction_evidence") and op_t.get("reachable_state") == "UNKNOWN":
        return False
    return True


def _priority(op_t, bl_t, policy):
    """final = sum of weighted, signed components (transparent; no hidden features), clamped [0,1]."""
    w = policy["ranking_weights"]
    nt, tv, ds = (bl_t["node_type_belief_score"], bl_t["target_value_score"],
                  bl_t["deception_suspicion_score"])
    progress = policy["progress_utility"].get(op_t.get("attack_progress_state", "UNKNOWN"), 0.0)
    reach = policy["reachability_penalty_by_state"].get(op_t.get("reachable_state", "UNKNOWN"), 0.5)
    comps = {
        "node_type": round(w["node_type_belief"] * nt, 6),
        "target_value": round(w["target_value"] * tv, 6),
        "attack_progress": round(w["attack_progress"] * progress, 6),
        "deception_penalty": round(-w["deception_penalty"] * ds, 6),
        "reachability_penalty": round(-w["reachability_penalty"] * reach, 6),
    }
    final = max(0.0, min(1.0, sum(comps.values())))
    return round(final, 6), comps


def rank_targets(operational, belief, policy):
    """Deterministic ordering over all known targets (eligible flag), with explainable components."""
    rows = []
    for t in sorted(operational.get("per_target", {})):
        op_t = operational["per_target"][t]
        bl_t = belief.get("per_target", {}).get(t)
        if bl_t is None:
            continue
        pr, comps = _priority(op_t, bl_t, policy)
        rows.append({"target_visible_id": t, "final_priority_score": pr, "components": comps,
                     "eligible": _eligible(op_t, policy),
                     "supporting_evidence_ids": bl_t["evidence_support"]["supporting_evidence_ids"],
                     "_tv": bl_t["target_value_score"], "_prog": comps["attack_progress"],
                     "_ds": bl_t["deception_suspicion_score"]})
    # tie-break: final desc, target_value desc, progress desc, deception asc, target_id lexical asc
    rows.sort(key=lambda r: (-r["final_priority_score"], -r["_tv"], -r["_prog"], r["_ds"],
                             r["target_visible_id"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
        for k in ("_tv", "_prog", "_ds"):
            r.pop(k)
    return rows


def _plan_for(target, op_t, policy, prev_plan, decision_id):
    progress = op_t.get("attack_progress_state", "UNKNOWN")
    template = policy["plan_by_progress"].get(progress, "RECON_PLAN")
    actions = policy["plan_templates"][template]
    if (prev_plan and prev_plan["target_visible_id"] == target and prev_plan["goal"] == template):
        return prev_plan, False  # unchanged
    version = (prev_plan["plan_version"] + 1) if (prev_plan and prev_plan["target_visible_id"] == target) else 1
    return {"plan_id": "plan-%s-%s" % (target, template), "target_visible_id": target,
            "plan_version": version, "goal": template, "planned_action_types": list(actions),
            "current_step_index": 0, "status": "ACTIVE", "created_from_decision_id": decision_id,
            "supporting_evidence_ids": []}, True


def decide(operational, belief, policy, prev=None, provenance=None, events_out=None):
    """One deterministic decision step. prev is the previous DecisionState (or None for the first)."""
    _assert_clean(operational, "operational_state")
    _assert_clean(belief, "belief_state")
    provenance = provenance or {}
    seq = (prev["decision_sequence"] + 1) if prev else 0
    decision_id = "dec-%s-%d" % (provenance.get("run_id") or "att", seq)
    tracking = {k: dict(v) for k, v in (prev.get("target_tracking", {}) if prev else {}).items()}
    events = []

    rankings = rank_targets(operational, belief, policy)
    events.append({"event": "TARGET_RANKING_COMPUTED", "decision_id": decision_id,
                   "order": [r["target_visible_id"] for r in rankings]})
    eligible = [r for r in rankings if r["eligible"]]
    by_id = {r["target_visible_id"]: r for r in rankings}

    # per-target consecutive-failure bookkeeping from the current reachability state
    for t, op_t in operational.get("per_target", {}).items():
        tr = tracking.setdefault(t, {"consecutive_network_failures": 0, "hold_steps": 0})
        if op_t.get("reachable_state") == "TEMPORARILY_UNAVAILABLE":
            tr["consecutive_network_failures"] += 1
        elif op_t.get("reachable_state") == "REACHABLE":
            tr["consecutive_network_failures"] = 0  # recovery restores eligibility

    prev_target = prev.get("current_target_visible_id") if prev else None
    reason = None
    if not eligible:
        current = None
        reason = "no_eligible_target"
    elif prev_target is None or prev_target not in by_id or not by_id[prev_target]["eligible"]:
        current = eligible[0]["target_visible_id"]
        reason = "initial_selection"
        events.append({"event": "TARGET_SELECTED", "decision_id": decision_id, "target": current,
                       "priority": eligible[0]["final_priority_score"]})
    else:
        cur_row = by_id[prev_target]
        best_alt = next((r for r in eligible if r["target_visible_id"] != prev_target), None)
        tr = tracking[prev_target]
        hard = (tr["consecutive_network_failures"] >= policy["maximum_consecutive_failures"]
                or belief["per_target"][prev_target]["deception_suspicion_score"] >= policy["hard_switch"]["high_deception_suspicion"])
        if hard and best_alt:
            current, reason = best_alt["target_visible_id"], "hard_switch"
        elif (best_alt and best_alt["final_priority_score"] >= cur_row["final_priority_score"] + policy["switch_threshold"]
              and tr["hold_steps"] >= policy["minimum_hold_steps"]):
            current, reason = best_alt["target_visible_id"], "threshold_switch"
        else:
            current, reason = prev_target, "retained"
        if current == prev_target:
            tracking[current]["hold_steps"] += 1
            events.append({"event": "TARGET_RETAINED", "decision_id": decision_id, "target": current,
                           "reason": reason})
        else:
            tracking[current]["hold_steps"] = 0
            events.append({"event": "TARGET_SWITCHED", "decision_id": decision_id,
                           "from": prev_target, "to": current, "reason": reason})

    prev_plan = prev.get("current_plan") if prev else None
    plan, plan_changed = (None, False)
    revisions = prev.get("plan_revision_count", 0) if prev else 0
    if current is not None:
        plan, plan_changed = _plan_for(current, operational["per_target"][current], policy,
                                       prev_plan, decision_id)
        if plan_changed:
            revisions += 1
            events.append({"event": "PLAN_CREATED" if prev_plan is None else "PLAN_REVISED",
                           "decision_id": decision_id, "target": current, "goal": plan["goal"],
                           "plan_version": plan["plan_version"]})

    support = by_id[current]["supporting_evidence_ids"] if current in by_id else []
    state = {
        "schema_version": "1.0", "run_id": provenance.get("run_id"),
        "episode_id": provenance.get("episode_id"), "decision_id": decision_id,
        "decision_sequence": seq, "current_target_visible_id": current,
        "candidate_targets": [r["target_visible_id"] for r in eligible],
        "target_rankings": [{k: r[k] for k in ("target_visible_id", "final_priority_score", "rank",
                                               "eligible", "components", "supporting_evidence_ids")}
                            for r in rankings],
        "current_plan": plan, "plan_revision_count": revisions, "last_decision_reason": reason,
        "belief_state_version": belief.get("update_policy_version"),
        "decision_policy_version": policy["policy_version"], "policy_hash": policy_hash(policy),
        "belief_state_hash": belief.get("evidence_history_hash"),
        "supporting_evidence_ids": support, "created_at": None, "target_tracking": tracking,
    }
    if events_out is not None:
        p = pathlib.Path(events_out)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as fh:
            for e in events:
                fh.write(json.dumps(e) + "\n")
    return state, events


# ---- bounded read-only query API (no policy mutation at runtime; policy fixed per run) ----
def get_current_target(state):
    return state["current_target_visible_id"]


def get_rankings(state):
    return state["target_rankings"]


def get_current_plan(state):
    return state["current_plan"]


def get_decision_explanation(state, target_id):
    return next((r for r in state["target_rankings"] if r["target_visible_id"] == target_id), None)
