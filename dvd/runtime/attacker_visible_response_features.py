#!/usr/bin/env python3
"""N3 — attacker-visible semantic feature projection. Maps a rendered attacker-visible response to a
bounded set of semantic feature categories, using ONLY fields the attacker actually received. It NEVER
inspects defender internals (response_rule_id / mechanism / retrieval entry ids / policy_rule_id) or
hidden ground truth. Used by the PRE-N3 gate to measure attacker-visible treatment divergence.
"""
from __future__ import annotations

_DEFENDER_INTERNAL = frozenset({"response_rule_id", "mechanism", "retrieval_entry_id", "policy_rule_id",
                                "is_honeytoken", "_evaluator", "ground_truth_role"})


def project(rendered_observation):
    """rendered_observation: the attacker-visible artifact response dict (already truth-stripped)."""
    art = (rendered_observation or {}).get("artifact") or (rendered_observation or {})
    meta = art.get("response_strategy_meta") or {}          # bounded N3 attacker-visible strategy block
    for k in list(meta):                                    # defense in depth: never project a defender internal
        if k in _DEFENDER_INTERNAL:
            del meta[k]
    return {
        "artifact_continuity_present": bool(meta.get("artifact_continuity")),
        "temporal_metadata_present": bool(meta.get("temporal_ordering") is not None),
        "mission_context_cue_present": bool(meta.get("mission_context")),
        "cross_surface_reference_present": bool(meta.get("cross_surface_reference")),
        "error_retry_class": meta.get("error_retry_class"),
        "credential_metadata_class": meta.get("credential_metadata_class"),
    }
