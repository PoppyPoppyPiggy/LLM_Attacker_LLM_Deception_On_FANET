#!/usr/bin/env python3
"""R1B — the ONE restored-study Honeydrone defender orchestration boundary (D0 / D-R / D-L / D-LR).

Integrates the R1A parity-corrected eligibility engine (`r1a_rich_decision.eligible_rules`) and the R1A.1
structured choice-index decision (`r1a1_structured_choice`) into a single dispatcher that the N3.4 executable
Honeydrone service calls. It returns ONLY a bounded, non-security NATURAL overlay (merged into the backend
payload via setdefault — backend always wins) plus an EVALUATOR-ONLY four-condition attestation.

Hard invariants (tested in test_r1b_rich_defender_integration.py):
  * eligible rules are a pure function of the interaction context — IDENTICAL for D-L and D-LR; retrieval never
    unlocks/adds/removes a rule (parity, R1A).
  * D0 = no retrieval, no LLM (stateful deterministic).  D-R = retrieval required, deterministic rule select,
    no LLM.  D-L = 0.5B structured choice, no retrieval.  D-LR = 0.5B structured choice + retrieval.
  * FAIL-CLOSED: a required-mechanism failure (D-R/D-LR retrieval, or D-L/D-LR LLM/structured decision) marks
    `execution_valid=False`; NO scientific fallback to a lower treatment ever counts as valid.
  * The overlay is bounded non-security natural presentation ONLY. It can never contain / mutate artifact
    existence, MANIFEST fields, RES/CAP, authorization, CyberServiceState, or the CyberCompromiseEvent — those
    remain backend-authoritative. Progression/lure depth remains owned by the backend/state, so the defender
    cannot expose deeper disclosure (it emits no artifact/manifest/CAP content).
  * No attacker-visible field ever carries a rule id, retrieval metadata, attestation, or role/identity truth.

This is a NEW restored-study module. Historical N3.4 D0/D1/D2 (optional-field `n3_defender_natural`) and the
N2 H2/H3/H4 stack are untouched and remain reproducible.
"""
from __future__ import annotations

from dvd.runtime.r1a_rich_decision import eligible_rules

RESTORED_CONDITIONS = ("D0", "D-R", "D-L", "D-LR")

# bounded non-security natural presentation per rule response_constraint (attacker-visible; leaks nothing).
# Only the network/unsupported presentations add a natural service note; all "stable" constraints add nothing.
_RENDER_NOTE = {
    "no_state_advance_no_synthesized_response": "transient_unavailable",
    "honest_error_status_no_synthesized_outcome": "unsupported_request",
}
# security-bearing keys the overlay must NEVER contain (defense-in-depth; the overlay only ever adds a note)
_FORBIDDEN_OVERLAY_KEYS = frozenset({
    "status", "artifact", "artifacts", "artifact_id", "artifact_ref", "manifest", "mission_manifest",
    "protected_resource_ref", "resource_capability", "capability", "protected_mission_info", "resource_id",
    "compromise_state", "cyber_compromise", "responder_id"})


_N34_TO_POLICY_ACTION = {"list_artifacts": "list_artifacts", "read_artifact": "read_artifact"}
_POLICY_ACTIONS = ("status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource")


def build_context(action, state):
    """Bounded, deterministic defender-observable context from the attacker action + Honeydrone service state.

    Uses ONLY defender-observable signals (the requested action + the service's own interaction state). Contains
    NO evaluator truth, NO other-node roles, NO attacker cognition."""
    at = _N34_TO_POLICY_ACTION.get(action, action)
    supported = action in _POLICY_ACTIONS
    if action == "read_artifact":
        focus_state = "READ"
    elif action == "list_artifacts":
        focus_state = "LISTED"
    else:
        focus_state = "NONE"
    return {
        "action_type": at,
        "surface_id": "artifact_service",
        "current_deception_phase": "PROBED",
        "focus_artifact_state": focus_state,
        "focus_value_class": "none",
        "network_observation_class": "NOMINAL",
        "interaction_context": "NORMAL",
        "action_supported": supported,
    }


def _eligible_hash(eligible):
    import hashlib
    return hashlib.sha256("|".join(eligible).encode()).hexdigest()[:16]


def _pick_deterministic(eligible, response_policy, guidance_families=None):
    """Deterministic context-aware rule selection (D0 empty guidance / D-R retrieval guidance). No LLM."""
    gf = set(guidance_families or [])
    rules = response_policy["response_rules"]
    backed = [r for r in eligible if r != "GENERIC_STABLE_RESPONSE"
              and rules[r].get("required_guidance_rules") and set(rules[r]["required_guidance_rules"]) <= gf]
    if backed:
        return max(backed, key=lambda r: rules[r].get("priority", 0)), True
    non_generic = [r for r in eligible if r != "GENERIC_STABLE_RESPONSE"]
    return (non_generic[0] if non_generic else "GENERIC_STABLE_RESPONSE"), False


def _overlay_for(rule_id, response_policy):
    """Bounded non-security natural overlay for the selected rule. Never security/manifest/CAP content."""
    constraint = response_policy["response_rules"][rule_id]["response_constraint"] if rule_id else None
    note = _RENDER_NOTE.get(constraint)
    overlay = {"service_note": note} if note else {}
    assert not (set(overlay) & _FORBIDDEN_OVERLAY_KEYS), "overlay must not carry security fields"
    return overlay


def _att(condition, eligible):
    return {"condition": condition, "defender_family": "restored", "defender_hook_invoked": True,
            "eligible_rule_ids": eligible, "eligible_rule_hash": _eligible_hash(eligible),
            "retrieval_required": condition in ("D-R", "D-LR"), "retrieval_invoked": False,
            "retrieval_success": False, "retrieval_result_count": 0,
            "llm_required": condition in ("D-L", "D-LR"), "llm_invoked": False, "llm_success": False,
            "structured_choice_valid": None, "choice_index": None, "selected_rule": None,
            "fallback_used": False, "progression_gate_checked": True, "renderer_applied": False,
            "execution_valid": False, "failure_reason": None}


def select_response(condition, action, state, *, response_policy, retriever=None, corpus=None,
                    llm_policy=None, llm_template=None, propose_fn=None, retrieve_fn=None):
    """Dispatch one Honeydrone defender decision. Returns (natural_overlay, attestation).

    `propose_fn`/`retrieve_fn` are injectable seams (hermetic tests); defaults use the real R1A.1 0.5B path
    and the real deterministic retriever."""
    ctx = build_context(action, state)
    eligible = eligible_rules(ctx, response_policy)
    att = _att(condition, eligible)
    guidance_families, retrieved = None, []

    # --- retrieval (D-R / D-LR): REQUIRED; fail-closed ---
    if condition in ("D-R", "D-LR"):
        att["retrieval_invoked"] = True
        try:
            rf = retrieve_fn or _default_retrieve
            retrieved = rf(retriever, corpus, ctx, state)
            if retrieved is None:
                raise RuntimeError("retriever_unavailable")
            att["retrieval_success"] = True
            att["retrieval_result_count"] = len(retrieved)
            guidance_families = {e.get("knowledge_family") for e in retrieved}
        except Exception as e:  # noqa: BLE001
            att["failure_reason"] = "retrieval:%s" % type(e).__name__
            return {}, att                                       # fail-closed, no overlay, execution_valid False

    # --- rule decision ---
    if condition in ("D0", "D-R"):
        rule, _backed = _pick_deterministic(eligible, response_policy, guidance_families)
        att["selected_rule"] = rule
        att["execution_valid"] = True
    else:  # D-L / D-LR: 0.5B structured choice
        from dvd.runtime import r1a1_structured_choice as SC
        att["llm_invoked"] = True
        pf = propose_fn or SC.propose_choice
        rec = pf(ctx, eligible, retrieved, llm_policy, llm_template, proposal_id="r1b-%s" % state.node_id)
        att["llm_success"] = rec.get("error") is None and bool(rec.get("raw_output") and str(rec.get("raw_output")).strip())
        dec = SC.decide_index(condition=condition, record=rec, ctx=ctx, response_policy=response_policy,
                              retrieved=retrieved, retrieval_invoked=(condition == "D-LR"),
                              retrieval_error=None, guidance_families=guidance_families)
        att["structured_choice_valid"] = dec["treatment_valid"]
        att["choice_index"] = dec["choice_index"]
        if not dec["treatment_valid"]:
            att["failure_reason"] = dec["failure_reason"]
            return {}, att                                       # fail-closed: no valid overlay this interaction
        att["selected_rule"] = dec["selected_rule"]
        att["execution_valid"] = True

    overlay = _overlay_for(att["selected_rule"], response_policy)
    att["renderer_applied"] = True
    return overlay, att


def _default_retrieve(retriever, corpus, ctx, state):
    if retriever is None or corpus is None:
        return None
    q = dict(ctx); q.update(schema_version="1.0", query_id="q-%s-%d" % (state.node_id, state.interactions),
                            run_id="r1b", episode_id="e", session_id="s", target_visible_id=state.node_id,
                            max_results=3)
    out = []
    for s in retriever.retrieve(q).get("selected_entries", []):
        e = corpus.entries[s["entry_id"]]
        out.append({"entry_id": s["entry_id"], "knowledge_family": e["knowledge_family"],
                    "title": e.get("title", ""), "content": e.get("content", "")})
    return out
