#!/usr/bin/env python3
"""N2-15 GATE-3 — the ONE canonical defender operational-context constructor.

`build_defender_context(...)` deterministically builds the defender's operational context from
DEFENDER-KNOWN, evaluator-side signals only: the validated attacker action, the current Honeydrone
deception-state snapshot, the current modeled-surface / artifact observation, and the correlation ids.
All three defender mechanisms (H2 stateful, H3 retrieval-conditioned, H4 bounded LLM) consume the SAME
context object — replacing the per-runner context stubs (e.g. the N2-14 `_defender_rule`
focus_value_class="high" stub). It contains NO attacker cognition and NO evaluator ground truth:
attacker belief / target-value / deception-suspicion / ranking / switch-intent / plan, and any
expected answer or future outcome, are structurally excluded.

The context fields are exactly those the frozen retriever query (defender_retrieval) and response
selector (defender_response_selector) already require; this module invents no new field semantics — it
centralizes their construction. Schema: docs/schemas/defender_context.schema.json.
"""
from __future__ import annotations

CONTEXT_SCHEMA_VERSION = "1.0"

# fields that must NEVER enter the defender operational context (attacker cognition / evaluator truth)
_FORBIDDEN = frozenset({
    "node_type_belief_score", "target_value_score", "deception_suspicion_score", "target_rankings",
    "current_plan", "plan_stage", "switch_intent", "is_honeytoken", "_evaluator", "ground_truth_role",
    "expected_best_rule", "expected_rule", "future_outcome", "honeytoken_read"})

# Honeydrone artifact-lifecycle state -> the defender-observable focus_artifact_state enum
_ARTIFACT_STATE = {"UNSEEN": "NONE", "LISTED": "LISTED", "READ": "READ", None: "NONE"}


def _network_class(action_result_status):
    """Map the attacker-facing ActionResult status to the defender-observable network class."""
    if action_result_status == "timeout":
        return "TIMEOUT"
    if action_result_status == "network_unavailable":
        return "NETWORK_UNAVAILABLE"
    return "NOMINAL"


def build_defender_context(*, action_type, target_visible_id, action_id, request_id,
                           honeydrone_snapshot, artifact_observation, action_result_status,
                           run_id, episode_id, session_id, interaction_context="NORMAL",
                           surface_id="artifact_service", focus_artifact_id=None):
    """Deterministic, defender-known operational context (evaluator-side; never attacker-visible).

    honeydrone_snapshot: the pre-interaction HoneydroneController snapshot (deception_phase,
        artifact_state), or None. artifact_observation: the attacker-visible artifact dict returned by
        the modeled surface for this action (value_class etc.), or None. action_result_status: the N2-2
        ActionResult status ('success'/'timeout'/'network_unavailable'/'unsupported'/...)."""
    snap = honeydrone_snapshot or {}
    art = artifact_observation or {}
    art_state_raw = (snap.get("artifact_state", {}) or {}).get(focus_artifact_id) if focus_artifact_id else None
    ctx = {
        "schema_version": CONTEXT_SCHEMA_VERSION,
        "run_id": run_id, "episode_id": episode_id, "session_id": session_id,
        "target_visible_id": target_visible_id, "action_id": action_id, "request_id": request_id,
        "action_type": action_type, "surface_id": surface_id,
        "current_deception_phase": snap.get("deception_phase", "NONE"),
        "focus_artifact_state": _ARTIFACT_STATE.get(art_state_raw, "NONE"),
        "focus_value_class": art.get("value_class") or "none",
        "network_observation_class": _network_class(action_result_status),
        "interaction_context": interaction_context,
        "action_supported": action_result_status != "unsupported",
    }
    _assert_clean(ctx)
    return ctx


def _assert_clean(ctx):
    bad = _FORBIDDEN & set(ctx)
    if bad:
        raise ValueError("defender context must not carry attacker cognition / ground truth: %s" % sorted(bad))
    # also reject a forbidden token appearing anywhere as a value key (defense in depth)
    for v in ctx.values():
        if isinstance(v, dict):
            b2 = _FORBIDDEN & set(v)
            if b2:
                raise ValueError("defender context nested ground truth: %s" % sorted(b2))


def to_retrieval_query(ctx, *, max_results=3):
    """Build the frozen retriever's query from the canonical context (adds only query bookkeeping)."""
    q = {k: ctx[k] for k in ("action_type", "surface_id", "current_deception_phase",
                             "focus_artifact_state", "focus_value_class", "network_observation_class",
                             "interaction_context", "action_supported")}
    q.update(schema_version="1.0", query_id="q-%s" % (ctx.get("action_id") or "na"),
             run_id=ctx.get("run_id"), episode_id=ctx.get("episode_id"),
             session_id=ctx.get("session_id"), target_visible_id=ctx.get("target_visible_id"),
             max_results=max_results)
    return q
