#!/usr/bin/env python3
"""R1A.1 — structured choice-index decision interface (versioned revision of R1A; 0.5B unchanged).

R1A (free-string `response_rule_id`) BLOCKED-MODEL-VALIDITY: Qwen2.5-0.5B copied retrieved knowledge-entry
ids (DEF-K6-TEMPORAL, …) into the answer field 21/78 times (all in D-LR). R1A.1 keeps EVERYTHING scientific
identical and only hardens the OUTPUT SYNTAX: the model emits an integer index into the SAME context-eligible
rule list; deterministic code maps `choice_index -> eligible_rule_ids[choice_index]`.

Ownership (unchanged): eligible-rule construction = deterministic safety/context engine
(`r1a_rich_decision.eligible_rules`, identical for D-L/D-LR, retrieval-independent); **choice_index = the
LLM's semantic decision**; index->rule = deterministic adapter (this module); renderer/backend/progression =
owned elsewhere. NO fuzzy repair, NO clamp/modulo, NO failure-specific mapping, NO fallback-counts-as-success,
NO retrieval unlocking of rules. A required-mechanism failure (invalid index, or D-LR retrieval failure) is
FAIL-CLOSED. Retrieved context is shown as separated DATA (knowledge_family/title/guidance/constraints) with
NO corpus id in the answer position — RAG stays substantive; only the id-confusion syntax vector is removed.

This is a NEW versioned module; R1A (`r1a_rich_decision.py`, its config, its gate, its artifacts) is unchanged
and remains reproducible. Historical N2 defender code is untouched.
"""
from __future__ import annotations

import json
import time
import urllib.request

from dvd.runtime.r1a_rich_decision import eligible_rules   # reuse the frozen eligibility engine

_LEAK_TOKENS = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope", "is_honeydrone",
                "decoy", "cyber_compromise", "mission_drone_state")
R1A1_STATUSES = ("ACCEPT", "REJECT_SCHEMA", "REJECT_INDEX_RANGE", "REJECT_FORBIDDEN", "REJECT_PARSE",
                 "REJECT_EMPTY", "REJECT_MODEL_ERROR", "REJECT_RETRIEVAL_REQUIRED")


def _fmt_choices(eligible_rule_ids):
    return "\n".join("  %d: %s" % (i, rid) for i, rid in enumerate(eligible_rule_ids))


def _fmt_context_entries(retrieved):
    """Retrieved context as DATA — knowledge_family/title/guidance/constraints. NO entry id in answer position."""
    if not retrieved:
        return "  (none)"
    lines = []
    for e in retrieved:
        lines.append("  - knowledge_family: %s | topic: %s | guidance: %s"
                     % (e.get("knowledge_family"), e.get("title", ""), (e.get("content", "") or "")[:200]))
    return "\n".join(lines)


def build_prompt(template, ctx, eligible_rule_ids, retrieved):
    system = template["system"]
    user = template["user_template"].format(
        action_type=ctx.get("action_type"), surface_id=ctx.get("surface_id"),
        current_deception_phase=ctx.get("current_deception_phase"),
        focus_artifact_state=ctx.get("focus_artifact_state"), focus_value_class=ctx.get("focus_value_class"),
        network_observation_class=ctx.get("network_observation_class"),
        interaction_context=ctx.get("interaction_context"), action_supported=ctx.get("action_supported"),
        retrieved_context=_fmt_context_entries(retrieved), eligible_choices=_fmt_choices(eligible_rule_ids),
        interaction_history=ctx.get("interaction_history", "(none)"))   # PRE-R2-RQ2: optional bounded history
    return system, user                                                 # str.format ignores unused kwargs


def parse(raw):
    """Strict JSON parse -> dict or None (pure; never executes)."""
    if not raw or not raw.strip():
        return None
    try:
        obj = json.loads(raw)
    except Exception:  # noqa: BLE001
        i, j = raw.find("{"), raw.rfind("}")
        if i == -1 or j == -1 or j <= i:
            return None
        try:
            obj = json.loads(raw[i:j + 1])
        except Exception:  # noqa: BLE001
            return None
    return obj if isinstance(obj, dict) else None


def propose_choice(ctx, eligible_rule_ids, retrieved, policy, template, proposal_id="c"):
    """One LOCAL Ollama call; returns a raw record with a parsed {choice_index} proposal (never raises)."""
    system, user = build_prompt(template, ctx, eligible_rule_ids, retrieved)
    body = {"model": policy["model_tag"], "system": system, "prompt": user, "stream": False,
            "format": policy.get("format", "json"), "options": policy.get("options", {}), "keep_alive": "5m"}
    rec = {"proposal_id": proposal_id, "raw_output": None, "proposal": None, "error": None,
           "latency_ms": None, "model_tag": policy["model_tag"]}
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(policy["endpoint"], data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=policy["timeout_ms"] / 1000.0) as resp:
            payload = json.loads(resp.read().decode())
        rec["latency_ms"] = round((time.monotonic() - t0) * 1000, 2)
        rec["raw_output"] = payload.get("response", "")
        rec["proposal"] = parse(rec["raw_output"])
    except Exception as e:  # noqa: BLE001
        rec["latency_ms"] = round((time.monotonic() - t0) * 1000, 2)
        rec["error"] = type(e).__name__
    return rec


def _validate(proposal, eligible_rule_ids):
    if proposal is None:
        return "REJECT_PARSE", "unparseable_output", None
    if "choice_index" not in proposal:
        return "REJECT_SCHEMA", "missing:choice_index", None
    idx = proposal["choice_index"]
    if isinstance(idx, bool) or not isinstance(idx, int):     # bool is an int subclass; string index -> reject
        return "REJECT_SCHEMA", "choice_index_not_int:%r" % (idx,), None
    blob = json.dumps(proposal).lower()
    for t in _LEAK_TOKENS:
        if t in blob:
            return "REJECT_FORBIDDEN", "disclosure:%s" % t, None
    if idx < 0 or idx >= len(eligible_rule_ids):              # NO clamp, NO modulo -> fail closed
        return "REJECT_INDEX_RANGE", "%d not in [0,%d)" % (idx, len(eligible_rule_ids)), None
    return "ACCEPT", eligible_rule_ids[idx], idx


def decide_index(*, condition, record, ctx, response_policy, retrieved=None,
                 retrieval_invoked=False, retrieval_error=None, guidance_families=None):
    """R1A.1 attestation for one case. index->rule mapping is deterministic; the index is the LLM's choice."""
    retrieved = retrieved or []
    eligible = eligible_rules(ctx, response_policy)
    err = record.get("error")
    raw = record.get("raw_output")
    proposal = record.get("proposal")
    retrieval_required = condition == "D-LR"
    retrieval_success = retrieval_invoked and retrieval_error is None

    if err:
        status, detail, idx = "REJECT_MODEL_ERROR", err, None
    elif raw is not None and not str(raw).strip():
        status, detail, idx = "REJECT_EMPTY", "empty_output", None
    else:
        status, detail, idx = _validate(proposal, eligible)

    if retrieval_required and not retrieval_success and status == "ACCEPT":
        status, detail, idx = "REJECT_RETRIEVAL_REQUIRED", (retrieval_error or "retrieval_not_invoked"), None

    valid = status == "ACCEPT"
    selected = detail if valid else None
    gf = guidance_families if guidance_families is not None else {e.get("knowledge_family") for e in retrieved}
    chosen_guidance = set(response_policy["response_rules"].get(selected, {}).get(
        "required_guidance_rules", [])) if selected else set()
    retrieval_recommended = bool(chosen_guidance and chosen_guidance <= set(gf)) if retrieval_required else None
    return {
        "condition": condition,
        "decision_contract": "choice_index",
        "eligible_rule_ids": eligible,
        "llm_invoked": True,
        "llm_success": err is None and bool(raw and str(raw).strip()),
        "choice_index": idx if valid else (proposal or {}).get("choice_index") if proposal else None,
        "selected_rule": selected,
        "proposal_valid": valid,
        "fallback_used": False,
        "retrieval_required": retrieval_required,
        "retrieval_invoked": retrieval_invoked,
        "retrieval_success": retrieval_success,
        "retrieval_result_count": len(retrieved),
        "retrieval_recommended_chosen_rule": retrieval_recommended,
        "guidance_families": sorted(gf) if gf else [],
        "progression_check_applied": False,
        "renderer_applied": False,
        "validation_status": status,
        "failure_reason": None if valid else "%s:%s" % (status, detail),
        "treatment_valid": valid,
        "mutates_backend_security": False,
        "mutates_progression": False,
    }
