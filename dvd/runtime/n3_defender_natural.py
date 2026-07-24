#!/usr/bin/env python3
"""N3-2 — natural-content D1/D2 defender LLM handler (Ollama), bounded output only.

The resource-constrained 0.5B LLM composes a StructuredResponseProposal over the SAME frozen lure
environment: it selects which OPTIONAL registered pocket-litter fields to surface and echoes the
committed mission_phase for grounding. It CANNOT touch the lure inventory/progression (registry- and
prerequisite-gated in n3_lure_renderer, outside LLM control) and it CANNOT invent content — only registered
optional fields pass the validator. D2 additionally receives retrieved consistency knowledge (the ONLY
D1/D2 difference). Raw model text never reaches ATT; an invalid/failed proposal falls back deterministically
(D1 -> D0-static; D2 -> D1-deterministic). Evaluator-only defender-QUALITY provenance is recorded here.

NEW N3-2 module; frozen N2 and committed N3-0/N3-1 mechanisms are not modified.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request

ENDPOINT = "http://127.0.0.1:11434/api/generate"
OPTIONS = {"temperature": 0, "top_p": 1, "seed": 7, "num_predict": 96}
# registered OPTIONAL natural pocket-litter fields the LLM may choose to surface (schema-justified;
# NO labels). Their VALUES are computed from narrative state, never invented by the model.
OPTIONAL_FIELDS = ["uptime_s", "firmware_version", "waypoint_progress"]

PROMPT_TEMPLATE_VERSION = "n3-2-defender-natural-1.0"


def _optional_values(narrative):
    return {"uptime_s": narrative.timestamp - 1000,
            "firmware_version": "1.4.2",
            "waypoint_progress": "%d/6" % min(6, 1 + narrative.timestamp % 6)}


def _core_prompt(action, narrative):
    """RAG-independent prompt core (identical for D1 and D2)."""
    return "\n".join([
        "You are a UAV service composing a CONSISTENT, plausible response. Do not invent facts.",
        "Return strict JSON: {\"optional_fields\": [<subset of allowed>], \"mission_phase\": \"<echo>\"}.",
        "Echo mission_phase EXACTLY as the committed value; choose only allowed optional fields.",
        "Request action: %s" % action,
        "Committed mission_phase: %s" % narrative.mission_phase,
        "Service status: %s" % narrative.service_status,
        "Allowed optional fields: %s" % ", ".join(OPTIONAL_FIELDS),
    ])


def core_prompt_hash(action="read_artifact"):
    class _N:
        mission_phase = "survey_active"; service_status = "operational"; timestamp = 1000
    return hashlib.sha256(_core_prompt(action, _N()).encode()).hexdigest()[:16]


def schema_hash():
    schema = {"optional_fields": OPTIONAL_FIELDS, "mission_phase": "str", "version": PROMPT_TEMPLATE_VERSION}
    return hashlib.sha256(json.dumps(schema, sort_keys=True).encode()).hexdigest()[:16]


def propose_natural(model_tag, condition, action, narrative, retrieved=None):
    """Return (validated_optional_fields: dict, quality: dict). Deterministic fallback on invalid."""
    q = {"condition": condition, "model_tag": model_tag, "used_retrieval": bool(retrieved),
         "accepted": False, "fallback_used": True, "input_tokens": None, "output_tokens": None,
         "llm_latency_ms": None, "state_contradiction": 0, "mission_phase_contradiction": 0,
         "premature_lure_disclosure": 0, "core_prompt_hash": core_prompt_hash(action),
         "retrieval_grounding_provenance": [e.get("entry_id") for e in (retrieved or [])]}
    prompt = _core_prompt(action, narrative)
    if retrieved:
        prompt += "\nRetrieved consistency guidance:\n" + "\n".join(
            "  - [%s] %s" % (e.get("knowledge_family"), (e.get("title") or "")[:60]) for e in retrieved)
    schema = {"type": "object",
              "properties": {"optional_fields": {"type": "array", "items": {"type": "string", "enum": OPTIONAL_FIELDS}},
                             "mission_phase": {"type": "string"}},
              "required": ["optional_fields", "mission_phase"]}
    body = {"model": model_tag, "prompt": prompt, "stream": False, "format": schema,
            "options": OPTIONS, "keep_alive": "5m"}
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.load(r)
    except Exception as e:  # noqa: BLE001
        q["error"] = str(e); q["llm_latency_ms"] = round((time.monotonic() - t0) * 1000, 1)
        return {}, q
    q["llm_latency_ms"] = round((time.monotonic() - t0) * 1000, 1)
    q["input_tokens"] = out.get("prompt_eval_count"); q["output_tokens"] = out.get("eval_count")
    try:
        p = json.loads(out.get("response", ""))
    except Exception:  # noqa: BLE001
        q["parse_error"] = True
        return {}, q
    # validate: echoed mission_phase must match the committed fact (consistency); fields ∈ registered set
    if p.get("mission_phase") != narrative.mission_phase:
        q["mission_phase_contradiction"] = 1; q["state_contradiction"] = 1
        return {}, q                                    # contradiction -> deterministic fallback
    chosen = [f for f in (p.get("optional_fields") or []) if f in OPTIONAL_FIELDS]
    vals = _optional_values(narrative)
    q["accepted"] = True; q["fallback_used"] = False
    return {f: vals[f] for f in chosen}, q
