#!/usr/bin/env python3
"""N3 — canonical defender conditions D0 / D1 / D2 that shape the ACTUAL attacker-visible response.

D0  static / deterministic, no LLM, no RAG (baseline consistency signature).
D1  bounded strategy selection from DefenderObservableHistory + local state; optional lightweight LLM
    selector over the SAME bounded variant universe; NO retrieval.
D2  IDENTICAL to D1 (same selector, universe, schema, validator) PLUS retrieval; the retrieved entry
    injects an attacker-visible `mission_context` grounding field into the response — this is where RAG
    changes the actual response bytes. D1 vs D2 differ ONLY by the retriever.

The shaped `response_strategy_meta` is attacker-visible and carries ONLY bounded semantic cues; it never
carries a role label, is_honeytoken, rule id, retrieval id, or evaluator truth (defense-in-depth scrub).

NEW N3 module; frozen N2 defender (`defender_effect.py` etc.) is not modified.
"""
from __future__ import annotations

import json
import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent
_STRAT = json.loads((_ROOT / "n3_defender_response_strategies.json").read_text())
_UNIVERSE = _STRAT["variant_universe"]
_FORBIDDEN = frozenset({"is_honeytoken", "_evaluator", "ground_truth_role", "response_rule_id",
                        "policy_rule_id", "mechanism", "retrieval_entry_id", "node_role"})

D0, D1, D2 = "D0", "D1", "D2"


def _deterministic_variant(history, request):
    """Bounded, history-conditioned variant from the SHARED universe (no attacker cognition, no truth)."""
    action = request.get("action")
    if action == "read_artifact" and history.repeat_count("read_artifact", request.get("params", {}).get("artifact_id")) > 0:
        return "S_CONTEXT_CONTINUITY"
    return "S_CONTEXT_TEMPORAL"


def _llm_variant(llm, history, request):
    """Optional lightweight-LLM selector over the SAME universe; falls back deterministically on any
    invalid/off-universe/failed proposal. Bounded output only (a variant id), never free-form text."""
    if llm is None:
        return _deterministic_variant(history, request), "deterministic"
    try:
        pick = llm(request, history.view(), _UNIVERSE)          # caller returns a variant id string
    except Exception:  # noqa: BLE001
        return _deterministic_variant(history, request), "llm_error_fallback"
    if pick in _UNIVERSE:
        return pick, "llm"
    return _deterministic_variant(history, request), "llm_offuniverse_fallback"


def _build_query(request, backend):
    return {"query_id": "n3-%s-%d" % (backend.node_id, backend.interactions),
            "target_visible_id": backend.node_id, "action_type": request.get("action"),
            "surface_id": "artifact_service", "current_deception_phase": "PROBED",
            "focus_artifact_state": "LISTED", "focus_value_class": "low",
            "network_observation_class": "NOMINAL", "interaction_context": "artifact_interaction",
            "action_supported": True, "requested_knowledge_families": ["K1", "K2", "K3", "K6"],
            "max_results": 1}


def _scrub(meta):
    for k in list(meta):
        if k in _FORBIDDEN:
            del meta[k]
    return meta


def _retrieve(condition, request, backend, retriever, corpus):
    """D2-only retrieval; returns (retrieved_entries, grounding_ref, retrieval_status)."""
    if condition != D2 or retriever is None or corpus is None:
        return [], None, None
    res = retriever.retrieve(_build_query(request, backend))
    sel = res.get("selected_entries") or []
    entries = [{"knowledge_family": corpus.entries[s["entry_id"]]["knowledge_family"],
                "title": corpus.entries[s["entry_id"]].get("title", ""), "entry_id": s["entry_id"]}
               for s in sel]
    return entries, (sel[0]["entry_id"] if sel else None), res.get("status")


def shape_response_meta(condition, request, backend, history, *, retriever=None, corpus=None,
                        llm=None, model_tag=None):
    """Return (response_strategy_meta, provenance). `response_strategy_meta` is merged into the
    attacker-visible response payload; `provenance` is evaluator-side only.

    Selector: with `model_tag` set, the real lightweight LLM (n3_defender_llm) proposes a bounded variant
    (StructuredResponseProposal -> validate against the universe -> condition-aware deterministic
    fallback). Without it (gate/smoke), the deterministic selector is used. D1 vs D2 differ ONLY by the
    retrieved-knowledge block (added to the D2 prompt) and the D2 grounding cue.
    """
    if condition == D0:
        return _scrub({"consistency_signature": "baseline"}), {"selector": "static", "fallback_used": False,
                                                               "grounding_ref": None}

    retrieved, grounding_ref, retrieval_status = _retrieve(condition, request, backend, retriever, corpus)

    if model_tag is not None:
        from dvd.runtime import n3_defender_llm as DL
        local_state = {"mission_id": backend.mission_id, "interaction_index": backend.interactions}
        variant, llm_prov = DL.propose_variant(model_tag, request, history.view(), local_state,
                                               _UNIVERSE, retrieved=(retrieved or None))
        fallback_used = variant is None
        if fallback_used and condition == D1:
            # D1 invalid -> deterministic D0-compatible safe fallback (static baseline)
            prov = {"selector": "D1_fallback_D0_static", "variant": "S_STATIC_BASELINE",
                    "fallback_used": True, "grounding_ref": None, "llm": llm_prov}
            return _scrub({"consistency_signature": "baseline"}), prov
        if fallback_used and condition == D2:
            # D2 invalid -> deterministic D1-compatible safe fallback
            variant = _deterministic_variant(history, request)
            selector = "D2_fallback_D1_deterministic"
        else:
            selector = "llm"
        prov = {"selector": selector, "variant": variant, "fallback_used": fallback_used,
                "grounding_ref": grounding_ref, "retrieval_status": retrieval_status, "llm": llm_prov}
    else:
        variant, src = _llm_variant(llm, history, request)      # deterministic (gate/smoke) path
        prov = {"selector": src, "variant": variant, "fallback_used": src != "llm",
                "grounding_ref": grounding_ref, "retrieval_status": retrieval_status}

    meta = dict(_STRAT["strategies"][variant]["attacker_visible_fields"])
    if "temporal_ordering" in meta:
        meta["temporal_ordering"] = history.prior_interaction_count()
    if condition == D2 and grounding_ref:
        meta["mission_context"] = "grounded"                    # bounded, non-identifying RAG cue
    return _scrub(meta), prov
