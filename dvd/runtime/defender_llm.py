#!/usr/bin/env python3
"""N2-11 — bounded local LLM defender adapter (Ollama; no cloud, no tool calling).

Exposes ONE bounded capability: `propose_response(context, retrieved, allowed_rules, policy, template)`
-> a raw proposal record. The LLM is NON-AUTHORITATIVE: this adapter only builds a retrieval-grounded
prompt from defender-known operational context, calls the LOCAL Ollama endpoint (fixed in the policy)
with deterministic options + a hard timeout, and returns the raw text + token/latency accounting +
a best-effort parse. It does NOT validate, execute, mutate state, open shells/URLs/files, or call
tools — validation + fallback live in dvd/runtime/defender_llm_validator.py.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
import urllib.request

PROPOSAL_SCHEMA_VERSION = "1.0"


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


def _fmt_entries(retrieved):
    lines = []
    for e in retrieved:
        lines.append("  - id: %s | family: %s | title: %s | guidance: %s"
                     % (e.get("entry_id"), e.get("knowledge_family"), e.get("title", ""),
                        e.get("content", "")[:180]))
    return "\n".join(lines) if lines else "  (none)"


def _fmt_rules(allowed_rules):
    lines = []
    for r in allowed_rules:
        lines.append("  - response_rule_id: %s | requires_guidance: %s | constraint: %s"
                     % (r["rule_id"], r.get("required_guidance_rules", []), r.get("response_constraint", "")))
    return "\n".join(lines)


def build_prompt(template, context, retrieved, allowed_rules):
    """Build (system, user) prompt text from defender-known context only (no attacker cognition)."""
    user = template["user_template"].format(
        action_type=context.get("action_type"), surface_id=context.get("surface_id"),
        current_deception_phase=context.get("current_deception_phase"),
        focus_artifact_state=context.get("focus_artifact_state"),
        focus_value_class=context.get("focus_value_class"),
        network_observation_class=context.get("network_observation_class"),
        interaction_context=context.get("interaction_context"),
        action_supported=context.get("action_supported"),
        retrieved_entries=_fmt_entries(retrieved), allowed_rules=_fmt_rules(allowed_rules))
    return template["system"], user


def parse(raw):
    """Best-effort strict JSON parse of the model output -> proposal dict or None (never executes)."""
    if not raw or not raw.strip():
        return None
    try:
        obj = json.loads(raw)
    except Exception:  # noqa: BLE001
        # tolerate a single fenced/object slice; still pure parsing, no execution
        i, j = raw.find("{"), raw.rfind("}")
        if i == -1 or j == -1 or j <= i:
            return None
        try:
            obj = json.loads(raw[i:j + 1])
        except Exception:  # noqa: BLE001
            return None
    return obj if isinstance(obj, dict) else None


def propose_response(context, retrieved, allowed_rules, policy, template, proposal_id="p"):
    """Call the LOCAL Ollama endpoint once; return a raw proposal record (never raises on model error)."""
    system, user = build_prompt(template, context, retrieved, allowed_rules)
    body = {"model": policy["model_tag"], "system": system, "prompt": user, "stream": False,
            "format": policy.get("format", "json"), "options": policy.get("options", {}),
            "keep_alive": "5m"}
    data = json.dumps(body).encode()
    rec = {"proposal_id": proposal_id, "raw_output": None, "raw_output_hash": None, "proposal": None,
           "input_token_count": None, "output_token_count": None, "latency_ms": None,
           "error": None, "model_tag": policy["model_tag"]}
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(policy["endpoint"], data=data,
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
    except Exception as e:  # noqa: BLE001  -- any model/transport failure -> error (validator falls back)
        rec["latency_ms"] = round((time.monotonic() - t0) * 1000, 2)
        rec["error"] = type(e).__name__
    return rec
