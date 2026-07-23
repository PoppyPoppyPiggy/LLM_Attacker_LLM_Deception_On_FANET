#!/usr/bin/env python3
"""N2-9 — bounded rule-based defender knowledge consumer (pre-LLM).

Converts a deterministic retrieval result into a BOUNDED guidance object (rule ids + explicit
constraints), proving the retrieved knowledge is usable without an LLM. It is a pure read-only
function of (retrieval_result, corpus, honeydrone_state_snapshot, validated_action):

  * it NEVER mutates the Honeydrone state (the N2-8 `HoneydroneController` remains the sole owner),
  * it NEVER touches ATT evidence / belief / decision,
  * it NEVER invents artifact content, changes the corpus, or emits free-form natural language,
  * the current deception policy remains authoritative for transitions — this only surfaces which
    already-defined constraints/rules apply and what must not be disclosed.
"""
from __future__ import annotations


def consume(retrieval_result, corpus, honeydrone_state_snapshot, action):
    """Return a bounded guidance dict. `honeydrone_state_snapshot` is read-only (never mutated)."""
    selected = retrieval_result.get("selected_entries", []) if retrieval_result.get("status") == "success" else []
    rule_ids, resp, cons, prohib = [], set(), set(), set()
    for sel in selected:
        ent = corpus.entries.get(sel["entry_id"])
        if ent is None:
            continue
        rule_ids.append(ent["entry_id"])
        resp.update(ent.get("response_constraints", []))
        cons.update(ent.get("consistency_constraints", []))
        prohib.update(ent.get("prohibited_disclosures", []))
    return {
        "query_id": retrieval_result.get("query_id"),
        "action_type": action.get("action_type") if isinstance(action, dict) else None,
        "target_visible_id": (honeydrone_state_snapshot or {}).get("target_visible_id"),
        "deception_phase_readonly": (honeydrone_state_snapshot or {}).get("deception_phase"),
        "selected_rule_ids": rule_ids,                          # bounded, from the corpus only
        "required_response_constraints": sorted(resp),
        "required_consistency_constraints": sorted(cons),
        "prohibited_disclosures": sorted(prohib),
        "unsupported_behavior": None if selected else "no_guidance_no_change",
        "mutates_state": False,                                 # invariant: consumer never mutates state
        "mutates_attacker_cognition": False,
    }
