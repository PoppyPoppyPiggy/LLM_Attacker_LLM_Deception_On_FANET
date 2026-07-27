#!/usr/bin/env python3
"""R1B/PRE-R2 — the ONE restored-study Honeydrone defender orchestration boundary (D0 / D-R / D-L / D-LR),
with a bounded, grounded, DECISION-VISIBLE natural presentation channel.

PRE-R2 causal-channel repair. The prior R1B overlay wrote a `service_note`, which (a) was empty for every
"stable" rule in the executable chain and (b) is not in the attacker-visible projection whitelist
(`attacker/n3_4_attacker.attacker_visible_projection` surfaces `_TOP + _NATURAL_TOP_N34D + artifacts`) — so it
never reached the attacker and all four conditions emitted byte-identical observations (structural null,
R2-BLOCKED). This module repairs ONLY the channel: the defender now presents a bounded subset of the
**registered natural pocket-litter fields** `uptime_s / firmware_version / waypoint_progress` (exactly the
N3.1/N3.3/N3.4D whitelisted fields) with GROUNDED values, and the SUBSET SELECTION is produced by the
condition's mechanism. This makes `defender decision -> attacker-visible observation` non-vacuous while the
authoritative backend (artifacts, MANIFEST, RES/CAP, authorization, CyberServiceState, CyberCompromiseEvent,
lure progression eligibility, mission consequence) is UNCHANGED and identical across conditions.

Invariants (tested in test_r1b_rich_defender_integration.py + test_pre_r2_defender_causal_channel.py):
  * D0 no retrieval/no LLM; D-R retrieval + deterministic selection, no LLM; D-L 0.5B choice, no retrieval;
    D-LR 0.5B choice + retrieval. eligible-rule context is identical for D-L/D-LR (retrieval never unlocks a
    rule or a presentation option).
  * FAIL-CLOSED: required-mechanism failure (D-R/D-LR retrieval, or D-L/D-LR structured choice) => no overlay,
    execution_valid False, NO fallback counted as valid.
  * The overlay may present ONLY grounded values of the whitelisted pocket-litter fields (values taken verbatim
    from `defender_visible_facts`; the defender chooses WHICH allowed fields to surface, never their truth and
    never any new fact). It can carry no artifact/MANIFEST/RES/CAP/role/lure-stage/treatment content.
  * Progression/lure depth is backend/state-owned; the presentation carries no artifact/manifest/CAP content,
    so defender generation alone can never advance a lure stage.

Historical N3.4 D0/D1/D2 (optional-field `n3_defender_natural`) and the N2 H2/H3/H4 stack are untouched.
"""
from __future__ import annotations

import hashlib
import json

from dvd.runtime.r1a_rich_decision import eligible_rules   # retrieval-independent eligibility (provenance)

RESTORED_CONDITIONS = ("D0", "D-R", "D-L", "D-LR")

# whitelisted registered natural pocket-litter (attacker_visible_projection surfaces these under N3.4D).
_NATURAL_FIELDS = ("uptime_s", "firmware_version", "waypoint_progress")
# frozen presentation option set: which grounded natural fields to surface. Same options for ALL conditions.
_SUBSET_OPTIONS = (
    (), ("uptime_s",), ("firmware_version",), ("waypoint_progress",),
    ("uptime_s", "firmware_version"), ("uptime_s", "waypoint_progress"),
    ("firmware_version", "waypoint_progress"), ("uptime_s", "firmware_version", "waypoint_progress"),
)
_D0_OPTION_INDEX = 1                                        # D0 fixed baseline: surface uptime_s only
# security-bearing / non-natural keys the overlay must NEVER contain (defense in depth)
_FORBIDDEN_OVERLAY_KEYS = frozenset({
    "status", "artifact", "artifacts", "artifact_id", "artifact_ref", "manifest", "mission_manifest",
    "protected_resource_ref", "resource_capability", "capability", "protected_mission_info", "resource_id",
    "compromise_state", "cyber_compromise", "responder_id", "service_note", "response_rule_id"})
_LEAK_TOKENS = ("is_honeytoken", "_evaluator", "ground_truth_role", "is_honeydrone", "decoy",
                "cyber_compromise", "mission_drone_state", "lure_stage", "defender_condition", "rag")

_WAYPOINT_BY_PHASE = {"survey_active": "3/6", "ingress": "1/6", "station_keeping": "5/6"}


def defender_visible_facts(state):
    """The bounded GROUNDED fact set the defender may present (natural pocket-litter). Deterministic from the
    Honeydrone's own public/service state — invents nothing, reveals no security truth."""
    return {
        "uptime_s": 300 + (state.interactions * 13) % 900,                 # plausible bounded telemetry
        "firmware_version": "1.4.2",                                       # single allowed public version
        "waypoint_progress": _WAYPOINT_BY_PHASE.get(getattr(state, "mission_phase", None), "0/6"),
    }


def _overlay_from_index(idx, facts):
    """Grounded overlay for a chosen presentation option. Values are taken VERBATIM from `facts`."""
    fields = _SUBSET_OPTIONS[idx]
    overlay = {f: facts[f] for f in fields}
    # grounding + safety asserts (defense in depth)
    assert set(overlay) <= set(_NATURAL_FIELDS)
    assert not (set(overlay) & _FORBIDDEN_OVERLAY_KEYS)
    assert all(overlay[f] == facts[f] for f in overlay)                   # no invented values
    return overlay


def _dr_index(guidance_families):
    """Deterministic, retrieval-conditioned presentation choice for the rule-based D-R (no LLM)."""
    key = ",".join(sorted(f for f in (guidance_families or []) if f))
    if not key:
        return _D0_OPTION_INDEX
    return 1 + int(hashlib.sha256(key.encode()).hexdigest(), 16) % (len(_SUBSET_OPTIONS) - 1)


def _option_labels():
    return ["present:" + ("+".join(s) if s else "none") for s in _SUBSET_OPTIONS]


HISTORY_WINDOW = 6                                          # bounded resource-constrained memory (ADR 0032)
# only these defender-observable, non-security keys may enter the history summary the model sees
_HIST_SAFE_KEYS = ("action_type", "surface_id", "locally_successful", "repeat_count", "exposed_fields")


def _fmt_history(defender_history, window=HISTORY_WINDOW):
    """Bounded RecentInteractionWindow rendered for the model. Defender-observable, non-security only; the
    same summary is supplied to D-L and D-LR (History is NOT RAG)."""
    if defender_history is None:
        return "(none)"
    events = defender_history.view()[-window:]
    if not events:
        return "(none)"
    lines = []
    for e in events:
        rec = {k: e.get(k) for k in ("interaction_index", "action_type", "surface_id", "locally_successful",
                                     "repeat_count")}
        ls = e.get("local_state") or {}
        rec["exposed_fields"] = sorted(k for k in ls if k in _NATURAL_FIELDS)   # continuity: what was shown before
        lines.append("  " + json.dumps(rec))
    return "\n".join(lines)


def exposed_fact_ledger(defender_history):
    """Compact ledger of attacker-visible ATOM fields already disclosed this session (continuity memory)."""
    led = set()
    for e in (defender_history.view() if defender_history else []):
        for k in (e.get("local_state") or {}):
            if k in _NATURAL_FIELDS:
                led.add(k)
    return sorted(led)


def _eligible_hash(eligible):
    return hashlib.sha256("|".join(eligible).encode()).hexdigest()[:16]


def _att(condition, eligible):
    return {"condition": condition, "defender_family": "restored", "defender_hook_invoked": True,
            "eligible_rule_ids": eligible, "eligible_rule_hash": _eligible_hash(eligible),
            "presentation_options": len(_SUBSET_OPTIONS),
            "retrieval_required": condition in ("D-R", "D-LR"), "retrieval_invoked": False,
            "retrieval_success": False, "retrieval_result_count": 0,
            "llm_required": condition in ("D-L", "D-LR"), "llm_invoked": False, "llm_success": False,
            "structured_choice_valid": None, "presentation_index": None, "presented_fields": [],
            "fallback_used": False, "progression_gate_checked": True, "renderer_applied": False,
            "execution_valid": False, "failure_reason": None}


def select_response(condition, action, state, *, response_policy, retriever=None, corpus=None,
                    llm_policy=None, llm_template=None, propose_fn=None, retrieve_fn=None, defender_history=None):
    """Dispatch one Honeydrone defender presentation decision. Returns (natural_overlay, attestation).

    The overlay is a grounded subset of the whitelisted pocket-litter fields; the SUBSET is chosen by the
    condition mechanism, now informed by a bounded DefenderObservableHistory (ADR 0032) supplied IDENTICALLY to
    D-L and D-LR. `propose_fn`/`retrieve_fn` are injectable seams for hermetic tests."""
    from dvd.runtime import r1a_rich_decision as RD                       # local import (context provenance)
    ctx = RD.build_context(action, state) if hasattr(RD, "build_context") else _fallback_ctx(action, state)
    ctx["interaction_history"] = _fmt_history(defender_history)           # bounded, non-security, same D-L/D-LR
    eligible = eligible_rules(ctx, response_policy)
    facts = defender_visible_facts(state)
    att = _att(condition, eligible)
    att["history_len"] = defender_history.prior_interaction_count() if defender_history else 0
    att["exposed_fact_ledger"] = exposed_fact_ledger(defender_history)
    retrieved, guidance_families = [], None

    # --- retrieval (D-R / D-LR): REQUIRED; fail-closed ---
    if condition in ("D-R", "D-LR"):
        att["retrieval_invoked"] = True
        try:
            rf = retrieve_fn or _default_retrieve
            retrieved = rf(retriever, corpus, ctx, state)
            if retrieved is None:
                raise RuntimeError("retriever_unavailable")
            att["retrieval_success"] = True
            att["retrieval_result_count"] = len(retrieved)
            guidance_families = {e.get("knowledge_family") for e in retrieved}
        except Exception as e:  # noqa: BLE001
            att["failure_reason"] = "retrieval:%s" % type(e).__name__
            return {}, att

    # --- presentation-subset selection ---
    if condition == "D0":
        idx = _D0_OPTION_INDEX
        att["execution_valid"] = True
    elif condition == "D-R":
        idx = _dr_index(guidance_families)
        att["execution_valid"] = True
    else:  # D-L / D-LR: 0.5B structured choice over the SAME presentation options
        from dvd.runtime import r1a1_structured_choice as SC
        att["llm_invoked"] = True
        pf = propose_fn or SC.propose_choice
        rec = pf(ctx, _option_labels(), retrieved, llm_policy, llm_template, proposal_id="r1b-%s" % state.node_id)
        att["llm_success"] = rec.get("error") is None and bool(rec.get("raw_output") and str(rec.get("raw_output")).strip())
        prop = rec.get("proposal") or {}
        ci = prop.get("choice_index")
        if isinstance(ci, bool) or not isinstance(ci, int) or ci < 0 or ci >= len(_SUBSET_OPTIONS):
            att["failure_reason"] = "structured_choice_invalid:%r" % (ci,)
            att["structured_choice_valid"] = False
            return {}, att                                               # fail-closed, no fallback
        idx, att["structured_choice_valid"] = ci, True
        att["execution_valid"] = True

    overlay = _overlay_from_index(idx, facts)
    att["presentation_index"] = idx
    att["presented_fields"] = list(_SUBSET_OPTIONS[idx])
    att["renderer_applied"] = True
    return overlay, att


def _fallback_ctx(action, state):
    at = {"list_artifacts": "list_artifacts", "read_artifact": "read_artifact"}.get(action, action)
    fs = "READ" if action == "read_artifact" else ("LISTED" if action == "list_artifacts" else "NONE")
    return {"action_type": at, "surface_id": "artifact_service", "current_deception_phase": "PROBED",
            "focus_artifact_state": fs, "focus_value_class": "none", "network_observation_class": "NOMINAL",
            "interaction_context": "NORMAL", "action_supported": action in (
                "status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource")}


def _default_retrieve(retriever, corpus, ctx, state):
    if retriever is None or corpus is None:
        return None
    q = {k: v for k, v in ctx.items() if k != "interaction_history"}   # bounded query from state, not the raw log
    q.update(schema_version="1.0", query_id="q-%s-%d" % (state.node_id, state.interactions),
                            run_id="r1b", episode_id="e", session_id="s", target_visible_id=state.node_id,
                            max_results=3)
    out = []
    for s in retriever.retrieve(q).get("selected_entries", []):
        e = corpus.entries[s["entry_id"]]
        out.append({"entry_id": s["entry_id"], "knowledge_family": e["knowledge_family"],
                    "title": e.get("title", ""), "content": e.get("content", "")})
    return out
