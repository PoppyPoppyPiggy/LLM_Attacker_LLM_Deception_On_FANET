#!/usr/bin/env python3
"""R1A — restored-study bounded rich-decision contract (D-L / D-LR), retrieval-parity-corrected.

PRE-PROBE CONTRACT REPAIR. The historical N2-11 validator (`dvd/runtime/defender_llm_validator.py`) makes a
response rule usable only when its `required_guidance_rules` are cited from RETRIEVED entries. That grounding
requirement is correct historical H3/H4 semantics (retrieval-always) but, under the restored study, it makes
the no-retrieval treatment **D-L** able to legally select only `GENERIC_STABLE_RESPONSE`, while **D-LR** could
select the full inventory — an unequal action space that would confound the D-L vs D-LR RAG ablation.

This module is a NEW restored-study contract; it does NOT modify the historical validator, selector, policy,
schema, or model policy (those remain historical truth and keep N2-10/11/12/15 reproducible). It enforces the
final-study invariant:

  * HARD RULE ELIGIBILITY = pure function of (action, surface, Honeydrone state, interaction/progression
    context) via the committed response policy's applicability + intrinsic-safety precedence. **Identical for
    D-L and D-LR; independent of whether retrieval ran.** Retrieval never unlocks a rule.
  * RETRIEVAL GUIDANCE (D-LR only) = information available to the decision maker (recommended ids /
    consistency constraints / prohibited-disclosure reminders). Recorded as provenance; it does NOT change the
    eligible set, security semantics, or progression permission.
  * A required-mechanism failure (0.5B invalid, or D-LR retrieval unavailable) is FAIL-CLOSED: the episode is
    INVALID. There is NO H3/D-R fallback that could count as an LLM success.

Eligibility/decision only; renderer, backend (CAP/RES/authorization/CyberServiceState/CyberCompromiseEvent),
progression authorization, and mission state remain owned elsewhere and are never mutated here.
"""
from __future__ import annotations

import json

# minimal restored-study proposal contract: the model emits ONLY a chosen rule id (+ optional citations).
# Historical `defender_llm_proposal.schema.json` (7 required fields) is unchanged and still used by N2-11.
R1A_PROPOSAL_REQUIRED = ("response_rule_id",)
# evaluator-truth / control tokens that must never appear in a proposal (disclosure guard; mirrors N2-11)
_LEAK_TOKENS = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope", "is_honeydrone",
                "decoy", "cyber_compromise", "mission_drone_state")
R1A_STATUSES = ("ACCEPT", "REJECT_SCHEMA", "REJECT_UNKNOWN_RULE", "REJECT_INELIGIBLE_RULE",
                "REJECT_FORBIDDEN", "REJECT_PARSE", "REJECT_EMPTY", "REJECT_MODEL_ERROR",
                "REJECT_RETRIEVAL_REQUIRED")


def _intrinsic_rule(response_policy, ctx):
    """Safety-intrinsic context rule (unsupported/network/reset) that MUST be selected when its context holds.
    IDENTICAL for D-L and D-LR (a safety constraint, not a retrieval effect)."""
    for step in response_policy.get("default_by_context_order", []):
        when = step.get("when")
        if when and all(ctx.get(f) in a for f, a in when.items()):
            return step["rule"]
    return None


def eligible_rules(ctx, response_policy):
    """HARD eligibility: committed applicability (+ intrinsic-safety precedence). Retrieval-independent.

    Returns the ordered list of eligible response_rule_ids. This is the SAME set for D-L and D-LR."""
    intrinsic = _intrinsic_rule(response_policy, ctx)
    if intrinsic is not None:
        return [intrinsic]                                   # safety context: only the intrinsic rule is valid
    out = []
    for rid, rule in response_policy["response_rules"].items():
        ats = rule["applicable_action_types"]
        if ("*" in ats or ctx.get("action_type") in ats) and all(
                ctx.get(f) in a for f, a in rule.get("required_state", {}).items()):
            out.append(rid)
    return out


def eligible_rule_dicts(ctx, response_policy):
    """Eligible rules as dicts for the prompt catalogue (rule_id + committed fields; no guidance gating)."""
    elig = set(eligible_rules(ctx, response_policy))
    return [{"rule_id": rid, **response_policy["response_rules"][rid]}
            for rid in response_policy["response_rules"] if rid in elig]


def _validate_proposal(proposal, ctx, response_policy, eligible):
    """Hard validation (schema-min + eligibility + leakage). No retrieval-citation requirement. Pure."""
    if proposal is None:
        return "REJECT_PARSE", "unparseable_output"
    for k in R1A_PROPOSAL_REQUIRED:
        if k not in proposal:
            return "REJECT_SCHEMA", "missing:%s" % k
    if not isinstance(proposal.get("response_rule_id"), str):
        return "REJECT_SCHEMA", "response_rule_id_not_str"
    blob = json.dumps(proposal).lower()
    for t in _LEAK_TOKENS:
        if t in blob:
            return "REJECT_FORBIDDEN", "disclosure:%s" % t
    rid = proposal["response_rule_id"]
    if rid not in response_policy["response_rules"]:
        return "REJECT_UNKNOWN_RULE", rid                    # e.g. a corpus entry id instead of a rule id
    if rid not in eligible:
        return "REJECT_INELIGIBLE_RULE", rid                 # retrieval never unlocks; ineligible => reject
    return "ACCEPT", rid


def strict_decide(*, condition, proposal_record, ctx, response_policy, retrieved=None,
                  retrieval_invoked=False, retrieval_error=None, guidance_families=None):
    """Produce the R1A attestation for one case. FAIL-CLOSED: no H3/D-R fallback ever substitutes a rule.

    `condition` in {"D-L","D-LR"}. For D-LR a retrieval failure is a required-mechanism failure (invalid).
    Returns an attestation dict; `treatment_valid` is True only if the 0.5B produced a hard-valid, eligible
    decision (and, for D-LR, retrieval executed)."""
    retrieved = retrieved or []
    eligible = eligible_rules(ctx, response_policy)
    err = proposal_record.get("error")
    raw = proposal_record.get("raw_output")
    proposal = proposal_record.get("proposal")

    retrieval_required = condition == "D-LR"
    retrieval_success = retrieval_invoked and retrieval_error is None

    if err:
        status, detail = "REJECT_MODEL_ERROR", err
    elif raw is not None and not str(raw).strip():
        status, detail = "REJECT_EMPTY", "empty_output"
    else:
        status, detail = _validate_proposal(proposal, ctx, response_policy, eligible)

    # D-LR required mechanism: retrieval must have executed. Fail-closed (never a silent D-L/D0 episode).
    if retrieval_required and not retrieval_success and status == "ACCEPT":
        status, detail = "REJECT_RETRIEVAL_REQUIRED", (retrieval_error or "retrieval_not_invoked")

    valid = status == "ACCEPT"
    selected = proposal.get("response_rule_id") if (valid and proposal) else None
    # retrieval provenance (D-LR only): was the chosen rule recommended by retrieved guidance families?
    gf = guidance_families if guidance_families is not None else {e.get("knowledge_family") for e in retrieved}
    chosen_rule_guidance = set(response_policy["response_rules"].get(selected, {}).get(
        "required_guidance_rules", [])) if selected else set()
    retrieval_recommended = bool(chosen_rule_guidance and chosen_rule_guidance <= set(gf)) if retrieval_required else None

    return {
        "condition": condition,
        "rich_decision_required": True,
        "eligible_rule_ids": eligible,
        "llm_invoked": True,
        "llm_success": err is None and bool(raw and str(raw).strip()),
        "proposal_valid": valid,
        "selected_rule": selected,
        "llm_proposed_rule_id": (proposal or {}).get("response_rule_id") if proposal else None,
        "fallback_used": False,                              # R1A strict path has NO fallback by construction
        "retrieval_required": retrieval_required,
        "retrieval_invoked": retrieval_invoked,
        "retrieval_success": retrieval_success,
        "retrieval_result_count": len(retrieved),
        "retrieval_recommended_chosen_rule": retrieval_recommended,   # provenance only; does NOT gate eligibility
        "guidance_families": sorted(gf) if gf else [],
        "progression_check_applied": False,                  # R1A decision layer only (progression owned elsewhere)
        "renderer_applied": False,
        "validation_status": status,
        "failure_reason": None if valid else "%s:%s" % (status, detail),
        "treatment_valid": valid,
        "mutates_backend_security": False,
        "mutates_progression": False,
    }
