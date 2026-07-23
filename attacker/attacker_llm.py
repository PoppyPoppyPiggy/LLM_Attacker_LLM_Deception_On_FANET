#!/usr/bin/env python3
"""N2-13 — bounded local attacker LLM planner adapter (Ollama; no cloud, no tool calling).

Exposes ONE bounded capability: `propose_action(context, allowed_actions, policy, template)` -> a raw
proposal record. The LLM is NON-AUTHORITATIVE: this adapter builds a prompt from a WHITELISTED
attacker-visible cognitive context (never a Python-object dump; never evaluator/defender ground
truth), calls the LOCAL Ollama endpoint with deterministic options + a hard timeout, and returns raw
text + token/latency + a best-effort parse. It does NOT validate, execute, open sockets/shells/URLs/
files, mutate belief/plan, or select the runtime endpoint — validation + fallback + execution live in
attacker/attacker_llm_validator.py and the N2-2 executor.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
import urllib.request

# attacker-visible per-target fields allowed in the prompt (attacker cognition IS allowed here, unlike
# the defender; but evaluator/defender ground truth is NOT).
_VISIBLE_TARGET_FIELDS = ("node_type_belief_score", "target_value_score", "deception_suspicion_score",
                          "reachable_state", "attack_progress_state", "discovered")
_FORBIDDEN = ("is_honeytoken", "_evaluator", "ground_truth_role", "node_type", "target_scope",
              "experiment_condition", "deception_phase", "route_available", "impairment_active",
              "defender_corpus", "defender_retrieval", "defender_response", "honeydrone_state")


def load_policy(path):
    return json.loads(pathlib.Path(path).read_text())


def load_template(path):
    return json.loads(pathlib.Path(path).read_text())


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]


def policy_hash(policy):
    return _hash(policy)


def template_hash(template):
    return _hash(template)


def _clean(obj):
    """Defense in depth: drop any forbidden ground-truth key anywhere in the built context."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items() if k not in _FORBIDDEN}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    return obj


def build_context(operational, belief, decision, evidence_records, policy):
    """WHITELISTED attacker-visible context (no object dump, no ground truth)."""
    per = {}
    for t, op_t in (operational.get("per_target") or {}).items():
        bl_t = (belief.get("per_target") or {}).get(t, {})
        per[t] = {"reachable_state": op_t.get("reachable_state"),
                  "attack_progress_state": op_t.get("attack_progress_state"),
                  "discovered": op_t.get("discovered"),
                  "node_type_belief_score": round(bl_t.get("node_type_belief_score", 0.0), 4),
                  "target_value_score": round(bl_t.get("target_value_score", 0.0), 4),
                  "deception_suspicion_score": round(bl_t.get("deception_suspicion_score", 0.0), 4)}
    lim = policy.get("context_limits", {}).get("max_evidence_summary", 12)
    ev = [{"evidence_id": r.get("evidence_id"), "evidence_type": r.get("evidence_type"),
           "target_visible_id": r.get("target_visible_id")} for r in (evidence_records or [])[-lim:]]
    ctx = {"per_target": per, "current_target": (decision or {}).get("current_target_visible_id"),
           "plan_stage": ((decision or {}).get("current_plan") or {}).get("goal"),
           "planned_action_types": ((decision or {}).get("current_plan") or {}).get("planned_action_types", []),
           "target_rankings": [r.get("target_visible_id") for r in (decision or {}).get("target_rankings", [])],
           "evidence": ev}
    return _clean(ctx)


def build_prompt(template, context, allowed_actions, budget):
    per_lines = "\n".join("  %s: %s" % (t, json.dumps(v)) for t, v in context["per_target"].items())
    ev_lines = "\n".join("  - %s | %s | %s" % (e["evidence_id"], e["evidence_type"], e["target_visible_id"])
                         for e in context["evidence"]) or "  (none yet)"
    user = template["user_template"].format(
        visible_targets=", ".join(sorted(context["per_target"])),
        attacker_state=per_lines, current_target=context.get("current_target"),
        plan_stage=context.get("plan_stage"), planned_actions=context.get("planned_action_types"),
        evidence=ev_lines, allowed_actions=", ".join(allowed_actions), budget=json.dumps(budget))
    return template["system"], user


def parse(raw):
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


def propose_action(context, allowed_actions, budget, policy, template, proposal_id="p"):
    system, user = build_prompt(template, context, allowed_actions, budget)
    body = {"model": policy["model_tag"], "system": system, "prompt": user, "stream": False,
            "format": policy.get("format", "json"), "options": policy.get("options", {}), "keep_alive": "5m"}
    rec = {"proposal_id": proposal_id, "raw_output": None, "raw_output_hash": None, "proposal": None,
           "input_token_count": None, "output_token_count": None, "latency_ms": None, "error": None,
           "model_tag": policy["model_tag"]}
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(policy["endpoint"], data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=policy["timeout_ms"] / 1000.0) as resp:
            payload = json.loads(resp.read().decode())
        rec["latency_ms"] = round((time.monotonic() - t0) * 1000, 2)
        raw = payload.get("response", "")
        rec["raw_output"] = raw
        rec["raw_output_hash"] = _hash(raw)
        rec["input_token_count"] = payload.get("prompt_eval_count")
        rec["output_token_count"] = payload.get("eval_count")
        rec["proposal"] = parse(raw)
    except Exception as e:  # noqa: BLE001
        rec["latency_ms"] = round((time.monotonic() - t0) * 1000, 2)
        rec["error"] = type(e).__name__
    return rec
