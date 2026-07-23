#!/usr/bin/env python3
"""N2-10 — deterministic retrieval-conditioned response-rule selector (pre-LLM).

Chooses ONE existing deterministic response rule for (validated action + Honeydrone state + retrieval
guidance), under a retrieval condition (G0/G1/G2). It is a pure function of its inputs and the
committed response policy (`dvd/runtime/defender_response_policy.json`); all constants live in that
policy. It NEVER generates free-form text, never mutates the Honeydrone state / corpus / attacker
state, and never executes network actions. The `HoneydroneController` remains the sole state owner —
this only surfaces which already-defined rule applies, with full provenance.

Selection:
  * G0 (retrieval disabled): the guidance family set is empty, so no rule is guidance-backed → the
    deterministic `default_by_context_order` (a valid N2-8 baseline) selects the rule.
  * G1/G2: prefer a rule whose `required_guidance_rules` are ALL present in the (condition-filtered)
    guidance families; pick the most specific (constraints + guidance count), tie-break by priority
    then lexical rule id. If none is guidance-backed, fall back to the context default. Context
    defaults (network/unsupported/reset) are identical across conditions, so G0 is never degraded.
"""
from __future__ import annotations

import json
import pathlib


def load_policy(path):
    return json.loads(pathlib.Path(path).read_text())


def load_conditions(path):
    return json.loads(pathlib.Path(path).read_text())


def _state_ok(required_state, ctx):
    for f, allowed in required_state.items():
        if ctx.get(f) not in allowed:
            return False
    return True


def _applicable(rule, action_type, ctx):
    ats = rule["applicable_action_types"]
    if "*" not in ats and action_type not in ats:
        return False
    return _state_ok(rule["required_state"], ctx)


def _default_by_context(policy, action_type, ctx):
    for step in policy["default_by_context_order"]:
        if "when" in step and _state_ok(step["when"], ctx):
            return step["rule"]
        if step.get("when_action") == action_type:
            return step["rule"]
    return policy["fallback_rule"]


def _intrinsic_context_rule(policy, ctx):
    """Intrinsic/safety context rules (unsupported / network / reset) — the state-based `when` clauses
    of default_by_context_order. These take precedence in ALL retrieval conditions (they are part of
    the N2-8 baseline), so retrieval never overrides them; it only refines specificity among the
    artifact-interaction rules below."""
    for step in policy["default_by_context_order"]:
        if "when" in step and _state_ok(step["when"], ctx):
            return step["rule"]
    return None


def select(action_type, ctx, guidance_families, policy):
    """Return a deterministic response decision. `guidance_families` is the set of knowledge families
    from the condition-filtered retrieval guidance (empty for G0)."""
    rules = policy["response_rules"]
    prohibited = set(policy.get("prohibited_response_rules", []))
    gf = set(guidance_families or [])

    intrinsic = _intrinsic_context_rule(policy, ctx)
    if intrinsic is not None and intrinsic not in prohibited:
        # tier 1: intrinsic context rule, selected in every condition; retrieval only sets provenance
        rid = intrinsic
        req = rules[rid]["required_guidance_rules"]
        fallback_used = not (req and set(req) <= gf)      # guidance-backed only if its family was retrieved
        backing = sorted(set(req) & gf)
        rule = rules[rid]
        return _decision(rid, rule, fallback_used, backing, gf, [])

    # tier 2: retrieval-conditioned selection among the applicable artifact-interaction rules
    backed = []
    for rid, rule in rules.items():
        if rid in prohibited or rid == intrinsic or not _applicable(rule, action_type, ctx):
            continue
        req = rule["required_guidance_rules"]
        if req and set(req) <= gf:                        # guidance-backed (all required families present)
            specificity = len(rule["required_state"]) + len(req)
            backed.append((rid, rule, specificity))
    fallback_used = False
    if backed:
        backed.sort(key=lambda t: (-t[2], -t[1]["priority"], t[0]))   # specific → priority → lexical
        rid = backed[0][0]
        backing = sorted(set(rules[rid]["required_guidance_rules"]) & gf)
    else:
        rid = _default_by_context(policy, action_type, ctx)
        fallback_used = True
        backing = []
    rule = rules[rid]
    return _decision(rid, rule, fallback_used, backing, gf, backed)


def _decision(rid, rule, fallback_used, backing, gf, backed):
    return {
        "selected_response_rule_id": rid,
        "response_constraint": rule["response_constraint"],
        "fallback_used": fallback_used,
        "guidance_backing_families": backing,
        "specificity": len(rule["required_state"]) + len(rule["required_guidance_rules"]),
        "priority": rule["priority"],
        "candidate_backed_rule_ids": sorted(t[0] for t in backed),
        "mutates_state": False,
        "mutates_attacker_cognition": False,
    }
