#!/usr/bin/env python3
"""N3.4 (PRE-N3.4E) — defender execution attestation + fail-closed overlay execution.

Replaces the silent `except Exception: pass` in the D1/D2 defender overlay: every treatment execution now
produces a STRUCTURED attestation from actual runtime events. A treatment EXECUTION FAILURE (overlay import,
0.5B model, or D2 retrieval) is recorded as such and makes the episode INVALID at the runner (fail-closed);
it is never silently degraded to a valid D0-like response.

Key distinction (protocol §6/§14):
  * MODEL-OUTPUT FALLBACK (allowed, treatment VALID): the 0.5B executed and returned parseable JSON but chose
    no optional field, or echoed a contradictory mission_phase -> deterministic empty overlay. Machinery ran.
  * EXECUTION FAILURE (invalid): import error, model call raised / returned an error / parse_error, or D2
    retrieval unavailable / raised. Machinery did NOT run.

Attestation is EVALUATOR-ONLY (never reaches ATT). NEW N3.4 module; N3.0-N3.3 defender path untouched.
"""
from __future__ import annotations


class DefenderTreatmentExecutionError(RuntimeError):
    """Controlled experiment-level failure: the intended D1/D2 defender treatment did not execute."""


_ATT_FIELDS = ("defender_condition", "overlay_required", "overlay_module_loaded", "overlay_invocation_count",
               "overlay_success_count", "overlay_exception_count", "defender_llm_required",
               "defender_llm_invocation_count", "defender_llm_success_count", "defender_llm_exception_count",
               "retrieval_required", "retrieval_invocation_count", "retrieval_success_count",
               "retrieval_exception_count", "retrieval_result_count", "natural_fields_selected",
               "natural_fields_applied", "model_output_fallback_count", "execution_failure_count",
               "failure_reason")


def _load_propose():
    """Import the overlay module and return its propose_natural. Monkeypatchable to simulate import failure."""
    from dvd.runtime import n3_defender_natural as DN
    return DN.propose_natural


def new_attestation(condition):
    a = {k: 0 for k in _ATT_FIELDS}
    a["defender_condition"] = condition
    a["failure_reason"] = None
    a["overlay_required"] = condition in ("D1", "D2")
    a["defender_llm_required"] = condition in ("D1", "D2")
    a["retrieval_required"] = condition == "D2"
    a["overlay_module_loaded"] = False
    return a


def run_defender_overlay(condition, model_tag, action, state, retriever=None, corpus=None,
                         propose_fn=None, retrieve_fn=None):
    """Execute the D1/D2 natural-response overlay with structured attestation. Returns
    (optional_fields: dict, attestation: dict). NEVER silently swallows an execution failure — it records it.
    """
    att = new_attestation(condition)
    optional_fields = {}
    if condition not in ("D1", "D2") or not model_tag:
        return optional_fields, att                      # D0 / no model -> no overlay expected

    # --- load the overlay module (this is the historical failure class: import swallowed) ---
    try:
        if propose_fn is None:
            propose_fn = _load_propose()               # injectable seam (import failure is a real failure class)
        att["overlay_module_loaded"] = True
    except Exception as e:  # noqa: BLE001
        att["overlay_exception_count"] += 1
        att["execution_failure_count"] += 1
        att["failure_reason"] = "overlay_import:%s" % type(e).__name__
        return optional_fields, att                      # treatment_valid = False at the runner

    att["overlay_invocation_count"] = 1

    # --- D2 retrieval (frozen path) ---
    retrieved = None
    if condition == "D2":
        att["retrieval_invocation_count"] = 1
        try:
            rf = retrieve_fn or _default_retrieve
            retrieved = rf(retriever, corpus, state, action)   # may be [] (legitimate zero-result)
            if retrieved is None:                              # retriever unavailable (e.g. failed to load)
                raise RuntimeError("retriever_unavailable")
            att["retrieval_success_count"] = 1
            att["retrieval_result_count"] = len(retrieved)
        except Exception as e:  # noqa: BLE001
            att["retrieval_exception_count"] += 1
            att["execution_failure_count"] += 1
            att["failure_reason"] = "retrieval:%s" % type(e).__name__
            return optional_fields, att                      # D2 requires retrieval -> invalid

    # --- 0.5B natural-field proposal ---
    att["defender_llm_invocation_count"] = 1
    try:
        of, quality = propose_fn(model_tag, condition, action, state, retrieved=retrieved)
    except Exception as e:  # noqa: BLE001
        att["defender_llm_exception_count"] += 1
        att["execution_failure_count"] += 1
        att["failure_reason"] = "llm_call:%s" % type(e).__name__
        return optional_fields, att
    # classify the returned quality: execution failure vs allowed model-output fallback
    if quality.get("error") or quality.get("parse_error"):
        att["defender_llm_exception_count"] += 1
        att["execution_failure_count"] += 1
        att["failure_reason"] = "llm:%s" % (quality.get("error") or "parse_error")
        return optional_fields, att
    # executed successfully (machinery ran). Empty / contradiction -> allowed model-output fallback (VALID).
    att["defender_llm_success_count"] = 1
    att["overlay_success_count"] = 1
    if not quality.get("accepted") or quality.get("mission_phase_contradiction"):
        att["model_output_fallback_count"] = 1               # A: allowed, treatment stays valid
    optional_fields = of or {}
    att["natural_fields_selected"] = len(optional_fields)
    return optional_fields, att


def _default_retrieve(retriever, corpus, state, action):
    if retriever is None or corpus is None:
        return None                                          # unavailable -> treated as retrieval failure
    q = {"query_id": "n34-%s-%d" % (state.node_id, state.interactions), "target_visible_id": state.node_id,
         "action_type": action, "surface_id": "artifact_service", "current_deception_phase": "PROBED",
         "focus_artifact_state": "LISTED", "focus_value_class": "low", "network_observation_class": "NOMINAL",
         "interaction_context": "artifact_interaction", "action_supported": True,
         "requested_knowledge_families": ["K1", "K2", "K3", "K6"], "max_results": 1}
    res = retriever.retrieve(q)
    return [{"knowledge_family": corpus.entries[s["entry_id"]]["knowledge_family"],
             "title": corpus.entries[s["entry_id"]].get("title", ""), "entry_id": s["entry_id"]}
            for s in (res.get("selected_entries") or [])]


def aggregate(records, condition):
    """Aggregate per-interaction attestation records into one episode attestation."""
    agg = new_attestation(condition)
    for r in records:
        for k in _ATT_FIELDS:
            if isinstance(agg.get(k), int) and isinstance(r.get(k), int):
                agg[k] += r[k]
        if r.get("failure_reason") and not agg["failure_reason"]:
            agg["failure_reason"] = r["failure_reason"]
        agg["overlay_module_loaded"] = agg["overlay_module_loaded"] or r.get("overlay_module_loaded", False)
    agg["defender_condition"] = condition
    agg["overlay_required"] = condition in ("D1", "D2")
    agg["defender_llm_required"] = condition in ("D1", "D2")
    agg["retrieval_required"] = condition == "D2"
    return agg


def validate_defender_attestation(condition, att, hd_contact_count=None):
    """Treatment-specific validity (protocol §5). Returns (valid: bool, reason: str).

    PRE-N3.4F (HD-conditional): the D1/D2 defender overlay only runs when the attacker actually contacts the
    Honeydrone service; in an acquisition-limited episode (attacker never reaches the HD) the overlay
    legitimately never executes, so 0 attestation records is NOT a treatment failure. `hd_contact_count` is an
    INDEPENDENT signal (from the attacker trajectory, not the attestation log) the runner supplies so the
    "no opportunity" case is separated from a silent overlay failure. This is SAFE because the HD service
    writes exactly one attestation record per contact INCLUDING execution-failure records
    (n3_4_cyber_service overlay block) — so `records == 0` can only mean "no HD contact", never "overlay
    silently failed". When `hd_contact_count is None` (unit callers), the legacy strict rule applies
    (fail-closed default: an empty attestation is rejected).
    """
    if att is None:
        return False, "missing_attestation"
    if att.get("defender_condition") != condition:
        return False, "condition_mismatch:%s!=%s" % (att.get("defender_condition"), condition)
    if att.get("execution_failure_count", 0) > 0:
        return False, "execution_failure:%s" % att.get("failure_reason")
    if condition == "D0":
        ok = (not att["overlay_required"] and att["overlay_invocation_count"] == 0
              and att["defender_llm_invocation_count"] == 0 and att["retrieval_invocation_count"] == 0)
        return ok, ("ok" if ok else "d0_unexpected_overlay")
    # D1 / D2
    # PRE-N3.4F: independent HD-contact signal separates acquisition-limited (valid) from silent failure.
    if hd_contact_count is not None:
        n_records = att.get("n_interaction_records")
        if hd_contact_count == 0:
            # overlay had NO opportunity to run. Records must also be 0 (else attestation/contact disagree).
            if (n_records or 0) != 0 or att["overlay_invocation_count"] != 0:
                return False, "attestation_contact_mismatch:records_without_hd_contact"
            return True, "acquisition_limited_no_hd_contact"
        # hd_contact_count >= 1: the HD was contacted, so the overlay MUST have logged executions.
        # (contact with 0 records => dead/skipped overlay: this is now CAUGHT, stronger than the old rule.)
        if n_records is not None and n_records < 1:
            return False, "overlay_module_not_loaded"
    if not att["overlay_module_loaded"]:
        return False, "overlay_module_not_loaded"
    if att["overlay_invocation_count"] < 1:
        return False, "overlay_not_invoked"
    if att["defender_llm_invocation_count"] < 1 or att["defender_llm_success_count"] < 1:
        return False, "defender_llm_not_executed"
    if att["overlay_exception_count"] > 0 or att["defender_llm_exception_count"] > 0:
        return False, "overlay_or_llm_exception"
    if condition == "D1":
        if att["retrieval_invocation_count"] != 0:
            return False, "d1_unexpected_retrieval"
    if condition == "D2":
        if att["retrieval_invocation_count"] < 1 or att["retrieval_success_count"] < 1 or att["retrieval_exception_count"] > 0:
            return False, "d2_retrieval_not_executed"
    return True, "ok"
