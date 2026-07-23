#!/usr/bin/env python3
"""N2-15 GATE-1 — the ONE canonical defender decision + attacker-visible response-rendering pathway.

Replaces the prior observational/logging-only defender wiring. `select_defender_response(context,
mechanism, deps)` dispatches the THREE mechanisms through the FROZEN decision modules and returns one
mechanism-neutral `EffectiveResponseDecision`:

  * H2 — stateful deterministic: response-selector with EMPTY guidance (the N2-8/G0 baseline). No
    retrieval, no LLM. Never degraded.
  * H3 — retrieval-conditioned deterministic: full (R2/G2) retrieval → response-selector.
  * H4 — retrieval-grounded bounded LLM: same full retrieval → defender LLM proposal → deterministic
    validator → H3 fallback. The LLM is never authoritative; raw model text is NEVER the response.

`render_artifact_response(decision, artifact_observation, response_policy)` deterministically applies
the SELECTED rule's committed `response_constraint` to the attacker-visible artifact response — the
"existing deterministic response rendering" of section 14. Because every committed constraint is a
stable / no-synthesized-outcome variant (rule 3: equal exposure count/stage/depth), a successful
artifact response is rendered CONTENT-PRESERVED across all mechanisms (no invented content, H2 never
degraded, no fabricated H4 advantage). The rendered response — not the internal rule id — is what feeds
the attacker's Evidence, so the defender sits genuinely on the attacker-visible path; its selected-rule
provenance (specificity / grounding / fallback / cost) is recorded evaluator-side only.

This module owns NO policy constants and NO state; `HoneydroneController` remains the sole deception-
state owner and the response selector / retriever / LLM / validator remain the frozen decision modules
(injected as `deps` to avoid import cycles). It cannot mutate attacker cognition, deception state, or
the network.
"""
from __future__ import annotations

import time

# committed response_constraint -> attacker-visible rendering class (existing behaviour only)
_CONSTRAINT_RENDER = {
    "hold_artifact_identity_stable": "stable_identity",
    "return_stable_identity_no_lifecycle_advance": "stable_identity",
    "expose_visible_semantics_only_scope_value_stable": "stable_identity",
    "stable_no_synthesized_outcome": "stable_identity",
    "no_state_advance_no_synthesized_response": "no_synthesized",
    "honest_error_status_no_synthesized_outcome": "honest_error",
    "reset_per_episode_isolate_per_run_and_target": "stable_identity",
}

MECHANISMS = ("H2", "H3", "H4")


class DefenderDeps:
    """Holds the FROZEN decision modules + loaded policies (built once, shared across cells)."""

    def __init__(self, *, retriever, corpus, response_policy, selector_module, context_module,
                 llm_module=None, validator_module=None, llm_policy=None, llm_template=None,
                 proposal_schema=None):
        self.retriever = retriever
        self.corpus = corpus
        self.response_policy = response_policy
        self.selector = selector_module
        self.context_module = context_module          # defender_context (query builder; no import cycle)
        self.llm = llm_module
        self.validator = validator_module
        self.llm_policy = llm_policy
        self.llm_template = llm_template
        self.proposal_schema = proposal_schema


def _spec(response_policy, rid):
    r = response_policy["response_rules"][rid]
    return len(r["required_state"]) + len(r["required_guidance_rules"])


def _allowed_rules(response_policy, ctx):
    out = []
    for rid, rule in response_policy["response_rules"].items():
        ats = rule["applicable_action_types"]
        if ("*" in ats or ctx["action_type"] in ats) and all(ctx.get(f) in a for f, a in rule["required_state"].items()):
            out.append({"rule_id": rid, **rule})
    return out


def _full_retrieved(ctx, deps):
    q = deps.context_module.to_retrieval_query(ctx)   # deterministic query from the canonical context
    res = deps.retriever.retrieve(q)
    entries = []
    for s in res.get("selected_entries", []):
        e = deps.corpus.entries[s["entry_id"]]
        entries.append({"entry_id": s["entry_id"], "knowledge_family": e["knowledge_family"],
                        "title": e.get("title", ""), "content": e.get("content", "")})
    return entries, res.get("query_id")


def _decision(*, mechanism, rid, fallback_used, validation_status, response_policy,
              retrieval_query_id=None, retrieved_ids=None, llm_proposal_id=None, raw_rule_id=None,
              in_tok=0, out_tok=0, llm_ms=None, ret_ms=None, val_ms=None):
    rule = response_policy["response_rules"][rid]
    return {
        "mechanism": mechanism,
        "response_rule_id": rid,
        "response_constraint": rule["response_constraint"],
        "raw_proposed_rule_id": raw_rule_id,
        "fallback_used": fallback_used,
        "validation_status": validation_status,
        "retrieval_query_id": retrieval_query_id,
        "retrieved_entry_ids": retrieved_ids or [],
        "llm_proposal_id": llm_proposal_id,
        "input_token_count": in_tok,
        "output_token_count": out_tok,
        "llm_latency_ms": llm_ms,
        "retrieval_latency_ms": ret_ms,
        "parse_validation_latency_ms": val_ms,
        "specific": (not fallback_used) and _spec(response_policy, rid) >= 2,
        "mutates_state": False,
        "mutates_attacker_cognition": False,
    }


def select_defender_response(context, mechanism, deps, call_model=True):
    """Dispatch the mechanism through the frozen modules -> one EffectiveResponseDecision."""
    rp = deps.response_policy
    if mechanism == "H2":
        # stateful deterministic baseline: no retrieval, no LLM (empty guidance families)
        d = deps.selector.select(context["action_type"], context, set(), rp)
        return _decision(mechanism="H2", rid=d["selected_response_rule_id"], fallback_used=d["fallback_used"],
                         validation_status="H2_DETERMINISTIC", response_policy=rp)

    if mechanism == "H3":
        t0 = time.monotonic()
        retrieved, qid = _full_retrieved(context, deps)
        ret_ms = round((time.monotonic() - t0) * 1000, 3)
        gf = {e["knowledge_family"] for e in retrieved}
        d = deps.selector.select(context["action_type"], context, gf, rp)
        return _decision(mechanism="H3", rid=d["selected_response_rule_id"], fallback_used=d["fallback_used"],
                         validation_status="H3_DETERMINISTIC", response_policy=rp,
                         retrieval_query_id=qid, retrieved_ids=[e["entry_id"] for e in retrieved], ret_ms=ret_ms)

    if mechanism == "H4":
        t0 = time.monotonic()
        retrieved, qid = _full_retrieved(context, deps)
        ret_ms = round((time.monotonic() - t0) * 1000, 3)
        gf = {e["knowledge_family"] for e in retrieved}
        allowed = _allowed_rules(rp, context)
        if call_model and deps.llm is not None:
            rec = deps.llm.propose_response(context, retrieved, allowed, deps.llm_policy, deps.llm_template, proposal_id="p-%s" % (context.get("action_id") or "na"))
        else:
            rec = {"proposal_id": "p", "proposal": None, "raw_output": None, "error": "Unavailable",
                   "input_token_count": None, "output_token_count": None, "latency_ms": None}
        tv = time.monotonic()
        d = deps.validator.validate_and_decide(rec, context, rp, deps.corpus, retrieved, gf,
                                               deps.selector.select, schema=deps.proposal_schema)
        val_ms = round((time.monotonic() - tv) * 1000, 3)
        return _decision(mechanism="H4", rid=d["accepted_rule_id"], fallback_used=d["fallback_used"],
                         validation_status=d["validation_status"], response_policy=rp,
                         retrieval_query_id=qid, retrieved_ids=[e["entry_id"] for e in retrieved],
                         llm_proposal_id=rec.get("proposal_id"), raw_rule_id=d.get("llm_proposed_rule_id"),
                         in_tok=rec.get("input_token_count") or 0, out_tok=rec.get("output_token_count") or 0,
                         llm_ms=rec.get("latency_ms"), ret_ms=ret_ms, val_ms=val_ms)

    raise ValueError("unknown defender mechanism: %s" % mechanism)


def render_artifact_response(decision, artifact_observation, response_policy):
    """Deterministically render the attacker-visible response from the SELECTED rule's constraint.

    Returns the attacker-visible observation (fed to Evidence) + evaluator-side render provenance.
    Under the committed stable constraints a successful artifact response is CONTENT-PRESERVED; the
    renderer never injects the internal rule id / evaluator truth into the attacker-visible payload."""
    constraint = decision.get("response_constraint")
    render_class = _CONSTRAINT_RENDER.get(constraint, "stable_identity")
    if render_class == "stable_identity":
        rendered = artifact_observation            # stable: attacker sees the same modeled artifact
        content_preserved = True
    else:
        rendered = None                            # no_synthesized / honest_error: no artifact content
        content_preserved = artifact_observation is None
    return {
        "rendered_observation": rendered,          # attacker-visible (NO rule id / no ground truth)
        "render_class": render_class,              # evaluator-side render provenance
        "response_rule_id": decision.get("response_rule_id"),   # evaluator-side only
        "content_preserved": content_preserved,
    }
