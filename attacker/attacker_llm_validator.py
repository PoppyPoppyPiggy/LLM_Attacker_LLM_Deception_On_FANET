#!/usr/bin/env python3
"""N2-13 — deterministic validator + A0 fallback for the bounded attacker LLM planner.

Every LLM action proposal passes strict schema + registry + parameter + precondition + budget +
grounding validation BEFORE anything runs. An accepted proposal only selects a REGISTERED atomic
action against an attacker-visible target; the N2-2 executor is still the sole execution path and the
final authority. Any invalid/unknown/deferred/ungrounded/over-budget/unavailable proposal falls back
to the deterministic A0 attacker (`a0_next_action`, which reuses `decision_state.decide` for the
canonical target). The LLM never mutates belief/plan, never executes, and never bypasses the executor.

A0 next-action semantics (the smallest deterministic adapter over the canonical N2-5 decision; there
is no pre-existing single atomic-action selector, so this IS the documented A0 atomic action):
  canonical target := decision_state.decide(...).current_target_visible_id
  then a fixed recon ladder by that target's observed progress:
    not discovered            -> discover_node
    not REACHABLE             -> probe_endpoint
    progress < ARTIFACTS_OBS. -> list_artifacts
    else                      -> read_artifact
"""
from __future__ import annotations

import importlib.util
import json
import pathlib

try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None

_FORBIDDEN = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope")
_PROGRESS = ["UNKNOWN", "DISCOVERED", "ENDPOINT_REACHED", "TELEMETRY_OBSERVED", "MISSION_OBSERVED",
             "ARTIFACTS_OBSERVED", "CREDENTIAL_TESTED", "MISSION_MODIFICATION_ATTEMPTED",
             "EFFECT_VERIFICATION_ATTEMPTED"]
_RANK = {s: i for i, s in enumerate(_PROGRESS)}
# precondition state -> operational predicate
_PRECOND = {
    "target_discovered": lambda op: bool(op.get("discovered")),
    "endpoint_observed": lambda op: op.get("reachable_state") == "REACHABLE",
    "telemetry_observed": lambda op: bool(op.get("telemetry_seen")),
    "artifact_identifier_observed": lambda op: _RANK.get(op.get("attack_progress_state", "UNKNOWN"), 0) >= _RANK["ARTIFACTS_OBSERVED"],
}


def _decide_fn():
    p = pathlib.Path(__file__).resolve().parent / "decision_state.py"
    spec = importlib.util.spec_from_file_location("decision_state", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def _safe_artifact_id(aid):
    """opaque id only — reject URL / path traversal / separators (mirrors the artifact service)."""
    return (isinstance(aid, str) and aid and ".." not in aid and "/" not in aid and "\\" not in aid
            and ":" not in aid and not aid.startswith((".", "~")))


def a0_next_action(operational, belief, decision_policy, prev_decision, decide=None):
    decide = decide or _decide_fn().decide
    d, _ = decide(operational, belief, decision_policy, prev=prev_decision, provenance={"run_id": "A0"})
    target = d.get("current_target_visible_id")
    if target is None:
        # no eligible target yet -> deterministic initial recon on the first known target
        for t in sorted(operational.get("per_target", {})):
            if not operational["per_target"][t].get("discovered"):
                return ("discover_node", t, {}, d)
        for t in sorted(operational.get("per_target", {})):
            if operational["per_target"][t].get("reachable_state") != "REACHABLE":
                return ("probe_endpoint", t, {}, d)
        return ("wait", None, {}, d)
    op = operational["per_target"][target]
    if not op.get("discovered"):
        a = "discover_node"
    elif op.get("reachable_state") != "REACHABLE":
        a = "probe_endpoint"
    elif _RANK.get(op.get("attack_progress_state", "UNKNOWN"), 0) < _RANK["ARTIFACTS_OBSERVED"]:
        a = "list_artifacts"
    else:
        a = "read_artifact"
    return (a, target, {}, d)


def _classify(rec, proposal, operational, action_registry, visible_targets, evidence_ids, budget, policy, schema):
    err = rec.get("error")
    if err:
        return ("REJECT_TIMEOUT" if "timeout" in err.lower() else "REJECT_MODEL_UNAVAILABLE"), err
    raw = rec.get("raw_output")
    if raw is not None and not str(raw).strip():
        return "REJECT_EMPTY", "empty"
    if proposal is None:
        return "REJECT_PARSE", "unparseable"
    if schema is not None and jsonschema is not None:
        try:
            jsonschema.validate(proposal, schema)
        except Exception as e:  # noqa: BLE001
            return "REJECT_SCHEMA", type(e).__name__
    else:
        for k in ("target_id", "action_type", "parameters", "evidence_refs", "fallback_recommended"):
            if k not in proposal:
                return "REJECT_SCHEMA", "missing:%s" % k
    if any(t in json.dumps(proposal).lower() for t in _FORBIDDEN):
        return "REJECT_FORBIDDEN", "disclosure"
    target = proposal["target_id"]
    if target not in visible_targets:
        return "REJECT_UNKNOWN_TARGET", target
    atype = proposal["action_type"]
    actions = action_registry.get("actions", {})
    if atype not in actions:                                      # off-catalogue / hallucinated action
        return "REJECT_UNKNOWN_ACTION", atype
    if actions[atype].get("implementation_status") != "IMPLEMENTED":   # registered but DEFERRED -> cannot execute
        return "REJECT_DEFERRED_ACTION", atype
    if atype not in policy["allowed_action_types"]:              # registered+implemented but not permitted this phase
        return "REJECT_UNKNOWN_ACTION", atype
    params = proposal.get("parameters", {})
    if atype == "read_artifact":
        aid = params.get("artifact_id")
        if not aid:
            return "REJECT_INVALID_PARAMETER", "read_artifact requires artifact_id"
        if not _safe_artifact_id(aid):
            return "REJECT_INVALID_PARAMETER", "unsafe artifact_id (opaque id only; no url/path/separator)"
    op = operational.get("per_target", {}).get(target, {})
    for pc in actions[atype].get("preconditions", []):
        if pc in _PRECOND and not _PRECOND[pc](op):
            return "REJECT_PRECONDITION", pc
    if (budget or {}).get("actions", 0) <= 0:
        return "REJECT_BUDGET", "actions_exhausted"
    initial = set(policy.get("evidence_reference", {}).get("initial_actions_no_evidence_required", []))
    if policy.get("evidence_reference", {}).get("require_for_non_initial") and atype not in initial:
        refs = proposal.get("evidence_refs", [])
        if not refs or any(r not in evidence_ids for r in refs):
            return "REJECT_UNGROUNDED", "evidence_refs must reference attacker-visible evidence"
    return "ACCEPT", atype


def validate_and_decide(rec, operational, belief, action_registry, visible_targets, evidence_ids,
                        budget, decision_policy, prev_decision, policy, schema=None, decide=None):
    proposal = rec.get("proposal")
    status, detail = _classify(rec, proposal, operational, action_registry, visible_targets, evidence_ids, budget, policy, schema)
    if status == "ACCEPT":
        accepted_target = proposal["target_id"]
        accepted_action = proposal["action_type"]
        accepted_params = proposal.get("parameters", {})
        fallback_used = False
    else:
        accepted_action, accepted_target, accepted_params, _ = a0_next_action(operational, belief, decision_policy, prev_decision, decide=decide)
        fallback_used = True
    return {
        "validation_status": status, "validation_detail": detail,
        "accepted_target_id": accepted_target, "accepted_action_type": accepted_action, "accepted_parameters": accepted_params,
        "llm_proposed_target_id": (proposal or {}).get("target_id") if proposal else None,
        "llm_proposed_action_type": (proposal or {}).get("action_type") if proposal else None,
        "fallback_used": fallback_used, "fallback_action": (accepted_action if fallback_used else None),
        "mutates_belief": False, "mutates_plan": False, "executes": False,
    }
