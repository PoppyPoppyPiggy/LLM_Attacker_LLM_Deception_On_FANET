#!/usr/bin/env python3
"""N2-4 — Evidence-Conditioned Attacker Belief State (rule-based baseline).

Transforms the factual, attacker-visible Evidence History (N2-3) into DETERMINISTIC,
evidence-grounded ASSESSMENT SCORES per visible target — WITHOUT any hidden ground truth.

The three scores in [0,1] are deterministic HEURISTIC assessment scores, NOT calibrated Bayesian
posteriors (no P(real) claim). They are kept conceptually distinct:
  * node_type_belief_score      — how plausible the node is as a real Mission asset
  * target_value_score          — how operationally valuable it currently appears
  * deception_suspicion_score   — how much EXPLICIT inconsistency evidence exists
    (NOT 1 - node_type_belief; and NEVER raised by network timeouts — N1-3 impairment can time out
    a legitimate target, so a timeout is network-failure evidence, not role/deception evidence).

N2-4 computes assessment ONLY. It does not select, rank, switch, or execute any next action
(that is N2-5). Every weight lives in one versioned policy file (attacker/belief_policy.json);
the belief state is rebuildable from Evidence History from scratch. No LLM/RAG/honeytoken/deception
machinery. Belief State is derived data; Evidence History remains authoritative.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time

POLICY_FORBIDDEN = frozenset({"ground_truth_role", "is_honeydrone", "honeydrone", "defender_win",
                              "deception_success", "real_node", "decoy_node", "mission_drone",
                              "node_type", "true_route", "hidden_route"})
# attacker-observable inconsistency markers (present ONLY in synthetic test fixtures; the current
# ordinary MD1/HD1 runtime never emits them) -> feature name
_INCONSISTENCY = {"semantic": "response_inconsistency", "temporal": "temporal_inconsistency",
                  "cross_surface": "cross_surface_inconsistency"}


def load_policy(path):
    return json.loads(pathlib.Path(path).read_text())


def policy_hash(policy):
    return hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()[:16]


def evidence_history_hash(records):
    key = [r.get("evidence_id") for r in records]
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]


def _assert_no_ground_truth(records):
    for r in records:
        bad = POLICY_FORBIDDEN & set(r)
        if bad:
            raise ValueError("evidence must not carry ground-truth labels: %s" % sorted(bad))
        obs = r.get("observation") or {}
        bad2 = POLICY_FORBIDDEN & set(obs)
        if bad2:
            raise ValueError("observation must not carry ground-truth labels: %s" % sorted(bad2))


def extract_features(records):
    """Per-target evidence-derived feature counts + evidence ids. Only features supported by the
    current EvidenceRecord types are produced; inconsistency features come from synthetic markers."""
    per = {}
    seen = set()
    for r in sorted(records, key=lambda x: x.get("seq", 0)):
        eid = r.get("evidence_id")
        if eid in seen:            # same evidence never double-counted
            continue
        seen.add(eid)
        t = r.get("target_visible_id")
        if t is None:
            continue
        f = per.setdefault(t, {})
        et = r["evidence_type"]

        def add(feat, eid):
            slot = f.setdefault(feat, {"count": 0, "ids": []})
            slot["count"] += 1
            slot["ids"].append(eid)

        add(et, r["evidence_id"])
        obs = r.get("observation") or {}
        marker = obs.get("inconsistency")
        if marker in _INCONSISTENCY:
            add(_INCONSISTENCY[marker], r["evidence_id"])
    return per


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _score(baseline, weights, feats, cap, target_name):
    """baseline + sum of per-feature capped contributions, clamped to [0,1]. Returns (score, comps)."""
    total = baseline
    comps = {}
    for feat, w in weights.items():
        slot = feats.get(feat)
        if not slot or slot["count"] == 0:
            continue
        raw = w * slot["count"]
        contrib = _clamp(raw, -cap, cap)  # per-feature contribution cap
        comps["%s->%s" % (feat, target_name)] = {
            "count": slot["count"], "contribution": round(contrib, 6), "target": target_name,
            "evidence_ids": list(slot["ids"]),
            "reason": ("network_failure_not_role_evidence" if w == 0 and feat in
                       ("timeout", "network_unavailable") else None)}
        total += contrib
    return round(_clamp(total, 0.0, 1.0), 6), comps


def assess_target(target_id, feats, policy):
    base = policy["baseline_scores"]
    w = policy["feature_weights"]
    cap = policy["per_feature_contribution_cap"]
    inconsistency_feats = set(policy.get("inconsistency_evidence_features", []))

    nt, c_nt = _score(base["node_type_belief"], w["node_type_belief"], feats, cap, "node_type_belief")
    tv, c_tv = _score(base["target_value"], w["target_value"], feats, cap, "target_value")

    # deception suspicion: baseline, raised ONLY by explicit inconsistency evidence (>= min req).
    # network failure never contributes (weight 0 -> capped delta 0).
    n_incons = sum(feats.get(k, {}).get("count", 0) for k in inconsistency_feats)
    min_req = policy["minimum_evidence_requirements"].get("deception_suspicion_inconsistency_evidence", 1)
    if n_incons >= min_req:
        ds, c_ds = _score(base["deception_suspicion"], w["deception_suspicion"], feats, cap, "deception_suspicion")
    else:
        ds, c_ds = round(base["deception_suspicion"], 6), {}
        # still record that network-failure evidence was seen but did NOT raise suspicion
        for feat in policy["network_failure_handling"]["network_failure_evidence_types"]:
            slot = feats.get(feat)
            if slot and slot["count"]:
                c_ds["%s->deception_suspicion" % feat] = {
                    "count": slot["count"], "contribution": 0.0, "target": "deception_suspicion",
                    "evidence_ids": list(slot["ids"]), "reason": "network_failure_not_role_evidence"}

    components = {**c_nt, **c_tv, **c_ds}
    supporting, contradicting, netfail = [], [], []
    netfail_types = set(policy["network_failure_handling"]["network_failure_evidence_types"])
    for comp in components.values():
        if comp["reason"] == "network_failure_not_role_evidence":
            netfail += comp["evidence_ids"]
        elif comp["contribution"] > 0:
            supporting += comp["evidence_ids"]
        elif comp["contribution"] < 0:
            contradicting += comp["evidence_ids"]
    evidence_count = sum(f["count"] for k, f in feats.items() if not k.startswith("response_")
                         and not k.startswith("temporal_") and not k.startswith("cross_"))

    return {
        "target_visible_id": target_id,
        "node_type_belief_score": nt, "target_value_score": tv, "deception_suspicion_score": ds,
        "evidence_support": {
            "evidence_count": evidence_count,
            "supporting_evidence_ids": sorted(set(supporting)),
            "contradicting_evidence_ids": sorted(set(contradicting)),
            "network_failure_evidence_ids": sorted(set(netfail)),
            "last_updated_at": None},
        "assessment_components": components,
        "update_version": policy["policy_version"],
    }


def build_belief_state(records, policy, provenance=None):
    """Deterministic: same Evidence History + same policy version -> same Belief State."""
    _assert_no_ground_truth(records)
    provenance = provenance or {}
    feats = extract_features(records)
    per_target = {t: assess_target(t, f, policy) for t, f in feats.items()}
    return {
        "schema_version": "1.0",
        "run_id": provenance.get("run_id"), "episode_id": provenance.get("episode_id"),
        "updated_at": None,
        "update_policy_version": policy["policy_version"],
        "policy_hash": policy_hash(policy),
        "evidence_history_hash": evidence_history_hash(records),
        "per_target": per_target,
    }


# ---- bounded, read-only query API (no policy mutation at runtime; policy is fixed per run) ----
def get_target_belief(state, target_id):
    return state["per_target"].get(target_id)


def get_all_target_beliefs(state):
    return dict(state["per_target"])


def get_belief_explanation(state, target_id):
    t = state["per_target"].get(target_id)
    return t["assessment_components"] if t else {}


def _stamp_updated(state):
    """Attach wall-clock (provenance only; excluded from determinism-relevant content)."""
    state = dict(state)
    state["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for t in state["per_target"].values():
        t["evidence_support"]["last_updated_at"] = None
    return state
