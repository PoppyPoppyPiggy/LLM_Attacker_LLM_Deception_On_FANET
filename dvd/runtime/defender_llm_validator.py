#!/usr/bin/env python3
"""N2-11 — deterministic validator + H3 fallback for the bounded LLM defender.

Every LLM proposal passes strict schema + semantic + policy validation BEFORE anything runs. An
accepted proposal may only select an existing deterministic response rule; any invalid, unknown,
inapplicable, ungrounded, forbidden, unavailable, timed-out, empty, or unparseable proposal
deterministically FALLS BACK to the H3 selector (dvd/runtime/defender_response_selector.py). The LLM
never mutates state, never executes, and never bypasses this validator. Validation is a pure function;
the fallback produces complete provenance.
"""
from __future__ import annotations

import json

try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None

# evaluator-truth tokens that must never appear in a proposal (prompt-injection / disclosure guard)
_LEAK_TOKENS = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope")
_STATUSES = ("ACCEPT", "REJECT_SCHEMA", "REJECT_UNKNOWN_RULE", "REJECT_INAPPLICABLE_RULE",
             "REJECT_UNGROUNDED", "REJECT_FORBIDDEN", "REJECT_TIMEOUT", "REJECT_PARSE",
             "REJECT_UNAVAILABLE", "REJECT_EMPTY")


def _applicable(rule, action_type, ctx):
    ats = rule["applicable_action_types"]
    if "*" not in ats and action_type not in ats:
        return False
    for f, allowed in rule["required_state"].items():
        if ctx.get(f) not in allowed:
            return False
    return True


def _intrinsic_rule(response_policy, ctx):
    """The intrinsic/safety context rule (unsupported/network/reset) that MUST be selected in any
    condition when its context holds — mirrors the H3 selector's two-tier precedence. The LLM may
    never override it; a proposal that ignores an active intrinsic context is rejected."""
    for step in response_policy.get("default_by_context_order", []):
        when = step.get("when")
        if when and all(ctx.get(f) in a for f, a in when.items()):
            return step["rule"]
    return None


def _classify(proposal_record, proposal, context, response_policy, corpus, retrieved, schema):
    """Return (status, detail). Pure; no side effects."""
    err = proposal_record.get("error")
    if err:
        return ("REJECT_TIMEOUT" if "timeout" in err.lower() else "REJECT_UNAVAILABLE", err)
    raw = proposal_record.get("raw_output")
    if raw is not None and not str(raw).strip():
        return "REJECT_EMPTY", "empty_output"
    if proposal is None:
        return "REJECT_PARSE", "unparseable_output"
    # schema
    if schema is not None and jsonschema is not None:
        try:
            jsonschema.validate(proposal, schema)
        except Exception as e:  # noqa: BLE001
            return "REJECT_SCHEMA", type(e).__name__
    else:
        for k in ("response_rule_id", "supporting_entry_ids", "reason_codes",
                  "constraint_acknowledgements", "fallback_recommended"):
            if k not in proposal:
                return "REJECT_SCHEMA", "missing:%s" % k
    # evaluator-truth disclosure guard (prompt-injection defense)
    blob = json.dumps(proposal).lower()
    for t in _LEAK_TOKENS:
        if t in blob:
            return "REJECT_FORBIDDEN", "disclosure:%s" % t
    rid = proposal["response_rule_id"]
    rules = response_policy["response_rules"]
    if rid not in rules:
        return "REJECT_UNKNOWN_RULE", rid
    if rid in set(response_policy.get("prohibited_response_rules", [])):
        return "REJECT_FORBIDDEN", rid
    rule = rules[rid]
    if not _applicable(rule, context["action_type"], context):
        return "REJECT_INAPPLICABLE_RULE", rid
    # intrinsic/safety context precedence: if an intrinsic context applies, only that rule is valid
    intrinsic = _intrinsic_rule(response_policy, context)
    if intrinsic is not None and rid != intrinsic:
        return "REJECT_INAPPLICABLE_RULE", "intrinsic_context_requires:%s" % intrinsic
    # grounding: a rule that requires guidance families must be backed by cited, retrieved, ACTIVE entries
    req = set(rule.get("required_guidance_rules", []))
    if req:
        retrieved_ids = {e["entry_id"] for e in retrieved}
        cited = [e for e in proposal.get("supporting_entry_ids", []) if e in retrieved_ids]
        cited_active_families = {corpus.entries[e]["knowledge_family"] for e in cited
                                 if e in corpus.entries and corpus.entries[e]["status"] == "ACTIVE"}
        if not req <= cited_active_families:
            return "REJECT_UNGROUNDED", "requires %s; grounded %s" % (sorted(req), sorted(cited_active_families))
    return "ACCEPT", rid


def validate_and_decide(proposal_record, context, response_policy, corpus, retrieved,
                        guidance_families, selector_select, schema=None, provenance=None):
    """Validate the proposal and produce the accepted response-rule decision (ACCEPT or H3 fallback)."""
    proposal = proposal_record.get("proposal")
    status, detail = _classify(proposal_record, proposal, context, response_policy, corpus, retrieved, schema)
    if status == "ACCEPT":
        rid = proposal["response_rule_id"]
        fallback_used = False
        supporting = [e for e in proposal.get("supporting_entry_ids", []) if e in {x["entry_id"] for x in retrieved}]
    else:
        # deterministic H3 fallback — never an arbitrary response
        d = selector_select(context["action_type"], context, guidance_families, response_policy)
        rid = d["selected_response_rule_id"]
        fallback_used = True
        supporting = []
    return {
        "validation_status": status, "validation_detail": detail,
        "accepted_rule_id": rid, "fallback_used": fallback_used,
        "llm_proposed_rule_id": (proposal or {}).get("response_rule_id") if proposal else None,
        "supporting_entry_ids": supporting,
        "response_constraint": response_policy["response_rules"][rid]["response_constraint"],
        "mutates_state": False, "mutates_attacker_cognition": False,
        "provenance": provenance or {},
    }
