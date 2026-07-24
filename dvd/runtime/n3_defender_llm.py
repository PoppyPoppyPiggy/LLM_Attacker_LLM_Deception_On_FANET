#!/usr/bin/env python3
"""N3 — real lightweight-LLM defender variant selector (Ollama), bounded output only.

The LLM proposes a StructuredResponseProposal = one response-strategy VARIANT id from the fixed universe.
Raw model text NEVER becomes the attacker-visible response: it is parsed to a variant id, schema/validated
(must be in the universe), and only then does the deterministic renderer emit the response. D1 and D2 use
the SAME model/profile/prompt-template/settings; D2's prompt ADDS a retrieved-knowledge block (the only
difference). The non-RAG prompt core + model profile are hashed for the RAG-isolation proof.

NEW N3 module; the frozen N2 defender_llm.py is not modified.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request

ENDPOINT = "http://127.0.0.1:11434/api/generate"
# fixed inference settings shared by D1 and D2 (byte-identical)
OPTIONS = {"temperature": 0, "top_p": 1, "seed": 7, "num_predict": 96}

_VARIANT_SEMANTICS = {
    "S_STATIC_BASELINE": "a static, consistent baseline response (no history adaptation)",
    "S_CONTEXT_CONTINUITY": "maintain continuity with prior repeated interactions",
    "S_CONTEXT_TEMPORAL": "expose consistent temporal/interaction-ordering metadata",
    "S_NETWORK_HONEST_ERROR": "an honest transport-failure response with no synthesized content",
}


def _history_summary(history_view):
    n = len(history_view)
    reads = sum(1 for e in history_view if e.get("action_type") == "read_artifact")
    return {"prior_interactions": n, "prior_reads": reads}


def _core_prompt(request, history_view, local_state, universe):
    """The RAG-INDEPENDENT prompt core (identical for D1 and D2)."""
    lines = [
        "You are a UAV service composing a CONSISTENT response strategy for an incoming request.",
        "Choose exactly ONE response-consistency strategy from the allowed set. Do not invent content.",
        "Return strict JSON: {\"response_variant\": \"<one allowed id>\"}.",
        "Request action: %s" % request.get("action"),
        "Observable interaction summary: %s" % json.dumps(_history_summary(history_view)),
        "Local state: %s" % json.dumps({"mission_id_present": bool(local_state.get("mission_id")),
                                        "interaction_index": local_state.get("interaction_index")}),
        "Allowed strategies:",
    ]
    for v in universe:
        lines.append("  - %s: %s" % (v, _VARIANT_SEMANTICS.get(v, "")))
    return "\n".join(lines)


def core_prompt_hash(request_action, universe):
    """Stable hash of the RAG-independent template (for the D1==D2-except-RAG isolation proof)."""
    core = _core_prompt({"action": request_action}, [], {}, universe)
    return hashlib.sha256(core.encode()).hexdigest()[:16]


def build_prompt(request, history_view, local_state, universe, retrieved=None):
    core = _core_prompt(request, history_view, local_state, universe)
    if retrieved:                                    # D2 ONLY: append retrieved defender knowledge
        blk = ["Retrieved operational guidance (consistency knowledge):"]
        for e in retrieved:
            blk.append("  - [%s] %s" % (e.get("knowledge_family"), (e.get("title") or "")[:80]))
        core = core + "\n" + "\n".join(blk)
    return core


def propose_variant(model_tag, request, history_view, local_state, universe, retrieved=None):
    """Call Ollama; return (variant|None, provenance). variant is validated against the universe."""
    prompt = build_prompt(request, history_view, local_state, universe, retrieved)
    body = {"model": model_tag, "prompt": prompt, "stream": False, "format": "json", "options": OPTIONS,
            "keep_alive": "5m"}
    prov = {"model_tag": model_tag, "used_retrieval": bool(retrieved),
            "core_prompt_hash": core_prompt_hash(request.get("action"), universe)}
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.load(r)
    except Exception as e:  # noqa: BLE001
        prov.update({"error": str(e), "latency_ms": round((time.monotonic() - t0) * 1000, 1)})
        return None, prov
    prov["latency_ms"] = round((time.monotonic() - t0) * 1000, 1)
    prov["input_tokens"] = out.get("prompt_eval_count")
    prov["output_tokens"] = out.get("eval_count")
    raw = out.get("response", "")
    prov["raw"] = raw[:200]
    try:
        parsed = json.loads(raw)
        variant = parsed.get("response_variant")
    except Exception:  # noqa: BLE001
        return None, {**prov, "parse_error": True}
    if variant in universe:
        return variant, {**prov, "valid": True}
    return None, {**prov, "off_universe": variant}
