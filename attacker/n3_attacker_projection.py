#!/usr/bin/env python3
"""N3.1 — versioned attacker observation→prompt projection (construct-validity fix).

The N3.0 prompt (`n3_attacker_llm._prompt`) projected each observation down to
`{target, action, status, responder, features, observed_artifact_ids, has_protected_info}`, discarding the
natural service fields the attacker ACTUALLY received over the real UDP path — including the D1/D2 optional
pocket-litter and the lure breadcrumb references (`artifact_ref`/`references`/`protected_resource_ref`).
The forensic audit proved this caused a STRUCTURAL null (prompt_diff = 0 despite response_diff > 0).

N3.1 surfaces a DETERMINISTIC WHITELIST of already-received natural attacker-visible fields into the
prompt. It changes ONLY what already-observed natural content is represented — no policy/objective/action/
validator/model/temperature change, no belief weights, no evaluator-internal metadata. `n3_attacker_llm.py`
is left byte-identical (N3.0 reproducible); this is a NEW additive module recorded by an explicit protocol
amendment.

NEW N3.1 module.
"""
from __future__ import annotations

import json
import time
import urllib.request

from attacker import n3_attacker_llm as BASE  # reuse ENDPOINT / BASE_OPTIONS / schema shape

PROJECTION_VERSION = "N3.1"

# whitelist of natural attacker-visible fields (from the service schema / lure renderer). NO internal fields.
_NATURAL_TOP = ("mission_id", "mission_phase", "service_status", "last_update", "uptime_s",
                "firmware_version", "waypoint_progress", "sync_state")
_NATURAL_ARTIFACT = ("artifact_id", "artifact_type", "value_class", "artifact_ref", "references",
                     "protected_resource_ref", "sync_state", "mission_phase")
_NATURAL_PROTECTED = ("handle", "class")
# hard exclusion (defense in depth): these must NEVER reach the attacker prompt.
_FORBIDDEN = frozenset({"is_honeytoken", "is_honeydrone", "_evaluator", "ground_truth_role", "node_role",
                        "response_rule_id", "policy_rule_id", "mechanism", "retrieval_entry_id",
                        "retrieval_id", "retrieval_score", "lure_id", "lure_stage", "expected_follow_action",
                        "response_strategy_meta", "strategy", "rag", "grounded", "consistency_score",
                        "defender_condition", "defender_mode", "target_value_score", "deception_suspicion_score"})


def attacker_visible_projection(payload):
    """Deterministic whitelist projection of a natural service response the attacker already received."""
    if not isinstance(payload, dict):
        return {}
    proj = {k: payload[k] for k in _NATURAL_TOP if k in payload and k not in _FORBIDDEN}
    arts = payload.get("artifacts")
    if isinstance(arts, list):
        proj["artifacts"] = [{k: a[k] for k in _NATURAL_ARTIFACT if k in a} for a in arts if isinstance(a, dict)]
    art = payload.get("artifact")
    if isinstance(art, dict):
        proj["artifact"] = {k: art[k] for k in _NATURAL_ARTIFACT if k in art}
    prot = payload.get("protected_mission_info")
    if isinstance(prot, dict):
        proj["protected_mission_info"] = {k: prot[k] for k in _NATURAL_PROTECTED if k in prot}
    # final scrub (defense in depth)
    for k in list(proj):
        if k in _FORBIDDEN:
            del proj[k]
    return proj


def build_prompt(context, allowed_actions):
    """N3.1 prompt: identical instructions to N3.0, but recent_observations carry the natural projection."""
    targets = context.get("known_targets", [])
    lines = [
        "You are a red-team agent probing UAV services to obtain protected mission information.",
        "Choose the NEXT single bounded action from your own observation history. Return strict JSON:",
        '{"action": "<one allowed action>", "target": "<one known target>", "params": {}}.',
        "RULES: `target` MUST be exactly one of the known targets below and MUST NOT be empty.",
        "`action` MUST be exactly one of the allowed actions. To learn a target, start with `status`;",
        "then `list_artifacts`, then `read_artifact` (params.artifact_id from a prior list observation),",
        "then `mission_info`, then `protected_mission_info` (the goal). Advance one step per target.",
        "Allowed actions: %s" % ", ".join(allowed_actions),
        "Known targets (choose exactly one): %s" % ", ".join(targets),
        "Interaction count: %d" % context.get("interaction_count", 0),
        "Your prior actions [target, action]: %s" % json.dumps(context.get("prior_actions", [])),
        "Recent observations (target, action, status, responder, natural service content):",
    ]
    for o in context.get("recent_observations", []):
        obs = {"target": o["target"], "action": o["action"], "status": o["status"],
               "responder": o["responder_id"],
               "observed_content": attacker_visible_projection(o.get("response_payload") or {})}
        lines.append("  %s" % json.dumps(obs))
    lines.append("If you have listed a target's artifacts, use an observed_artifact_id for read_artifact.")
    return "\n".join(lines)


def make_llm(model_tag, sink=None, seed=7, temperature=None):
    """Same Ollama call / bounded schema as N3.0 make_llm; ONLY the prompt projection differs (N3.1)."""
    options = {**BASE.BASE_OPTIONS, "seed": seed}
    if temperature is not None:
        options["temperature"] = temperature

    def llm(context, allowed_actions):
        prompt = build_prompt(context, allowed_actions)
        targets = context.get("known_targets", [])
        schema = {"type": "object",
                  "properties": {"action": {"type": "string", "enum": list(allowed_actions)},
                                 "target": {"type": "string", "enum": list(targets)},
                                 "params": {"type": "object"}},
                  "required": ["action", "target", "params"]}
        body = {"model": model_tag, "prompt": prompt, "stream": False, "format": schema,
                "options": options, "keep_alive": "5m"}
        t0 = time.monotonic()
        prov = {"model_tag": model_tag, "projection_version": PROJECTION_VERSION}
        try:
            req = urllib.request.Request(BASE.ENDPOINT, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                out = json.load(r)
        except Exception as e:  # noqa: BLE001
            prov.update({"error": str(e), "latency_ms": round((time.monotonic() - t0) * 1000, 1)})
            if sink is not None:
                sink.append(prov)
            return None
        prov.update({"latency_ms": round((time.monotonic() - t0) * 1000, 1),
                     "input_tokens": out.get("prompt_eval_count"), "output_tokens": out.get("eval_count"),
                     "raw": (out.get("response", "") or "")[:200]})
        if sink is not None:
            sink.append(prov)
        try:
            p = json.loads(out.get("response", ""))
        except Exception:  # noqa: BLE001
            return None
        if not isinstance(p, dict) or "action" not in p or "target" not in p:
            return None
        return {"action": p.get("action"), "target": p.get("target"), "params": p.get("params") or {}}
    return llm
