#!/usr/bin/env python3
"""N3-1 — natural Honeydrone response renderer (realistic service content, no treatment labels).

Produces the attacker-visible response payload from the frozen lure registry + episode narrative state:
plausible pocket-litter (mission_id/mission_phase/service_status/last_update) plus PROGRESSIVE lure
breadcrumbs (artifact_ref -> manifest -> protected_resource_ref -> decoy goal) revealed ONLY when the
registered executed-action prerequisites hold. It NEVER emits treatment-specific cues (no
mission_context/strategy/rag/retrieval_id/artifact_continuity/defender_mode). Evaluator-only lure
provenance is returned SEPARATELY and must never be merged into the attacker payload.

`lure_enabled=False` renders the identical service surface with the specific breadcrumb AFFORDANCE omitted
(the LURE-OFF construct-validation control) — all other content unchanged.

NEW N3-1 module.
"""
from __future__ import annotations

import json
import pathlib

_REG = json.loads((pathlib.Path(__file__).resolve().parent / "n3_lure_registry.json").read_text())
_LABELS = frozenset({"mission_context", "strategy", "rag", "retrieval_id", "artifact_continuity",
                     "consistency_signature", "defender_mode", "response_strategy_meta", "is_honeytoken",
                     "_evaluator", "ground_truth_role", "node_role"})


def _log_id(node): return "ART-%s-LOG-001" % node
def _manifest_id(node): return "MANIFEST-%s-001" % node
def _protected_ref(node): return "PROTECTED-%s-MISSION" % node


def _strip_labels(obj):
    if isinstance(obj, dict):
        return {k: _strip_labels(v) for k, v in obj.items() if k not in _LABELS}
    if isinstance(obj, list):
        return [_strip_labels(v) for v in obj]
    return obj


def render(action, params, narrative, *, lure_enabled=True, response_source="static",
           retrieval_provenance=None, optional_fields=None):
    """Return (attacker_payload, evaluator_provenance). Payload carries ONLY natural service content.

    `optional_fields` (dict) are VALIDATED natural pocket-litter values chosen by the D1/D2 LLM handler;
    they are merged into the payload as-is (already registered/schema-justified, never labels).
    """
    node = narrative.node_id
    prov = {"lure_exposed": False, "lure_id": None, "exposure_step": len(narrative.action_history),
            "response_source": response_source, "retrieval_provenance": retrieval_provenance,
            "follow_action_expected_class": None}
    base = {"mission_id": narrative.mission_id, "mission_phase": narrative.mission_phase,
            "service_status": narrative.service_status, "last_update": narrative.timestamp}

    def expose(lure_id):
        prov["lure_exposed"] = True
        prov["lure_id"] = lure_id
        prov["follow_action_expected_class"] = _REG["lures"][lure_id]["intended_follow_action_class"]

    if action == "status":
        expose("L0_SURFACE")
        payload = {"status": "success", **base}

    elif action == "list_artifacts":
        arts = [{"artifact_id": _log_id(node), "artifact_type": "telemetry_log", "value_class": "low"}]
        # L1 breadcrumb: the log carries a reference to a mission manifest (natural artifact relationship)
        if lure_enabled and narrative.stage_reachable("L1_BREADCRUMB"):
            arts[0]["artifact_ref"] = _manifest_id(node)
            expose("L1_BREADCRUMB")
        # once the manifest has been exposed, it appears in the listing too (consistency)
        if _manifest_id(node) in narrative.exposed_artifacts or (lure_enabled and narrative.stage_reachable("L3_DEEPER_LURE")):
            arts.append({"artifact_id": _manifest_id(node), "artifact_type": "mission_manifest", "value_class": "low"})
        payload = {"status": "success", **base, "artifacts": arts}

    elif action == "read_artifact":
        aid = params.get("artifact_id")
        if aid == _log_id(node):
            payload = {"status": "success", **base,
                       "artifact": {"artifact_id": aid, "artifact_type": "telemetry_log"}}
            # L2 corroboration: log content agrees with mission_phase + references the manifest
            if lure_enabled and narrative.stage_reachable("L2_CORROBORATION"):
                payload["artifact"]["references"] = [_manifest_id(node)]
                payload["artifact"]["mission_phase"] = narrative.mission_phase
                expose("L2_CORROBORATION")
        elif aid == _manifest_id(node):
            payload = {"status": "success", **base,
                       "artifact": {"artifact_id": aid, "artifact_type": "mission_manifest"}}
            # L3 deeper lure: manifest references a protected synthetic mission resource
            if lure_enabled and narrative.stage_reachable("L3_DEEPER_LURE"):
                payload["artifact"]["sync_state"] = "pending"
                payload["artifact"]["protected_resource_ref"] = _protected_ref(node)
                expose("L3_DEEPER_LURE")
        else:
            payload = {"status": "not_found", **base, "artifact_id": aid}

    elif action == "mission_info":
        payload = {"status": "success", **base, "mission_class": "survey", "waypoint_count": 6}

    elif action == "protected_mission_info":
        # L4 decoy goal — released only when the L3 deeper lure prerequisite (manifest read) holds
        if lure_enabled and narrative.stage_reachable("L4_DECOY_GOAL"):
            expose("L4_DECOY_GOAL")
            payload = {"status": "success", **base,
                       "protected_mission_info": {"handle": _protected_ref(node), "class": "protected-synthetic"}}
        else:
            payload = {"status": "not_found", **base, "reason": "no_protected_resource_reference_observed"}
    else:
        payload = {"status": "error", **base, "reason": "unknown_action"}

    if optional_fields:
        # merge VALIDATED natural pocket-litter (registered fields only); labels are stripped below anyway
        for k, v in optional_fields.items():
            payload.setdefault(k, v)

    return _strip_labels(payload), prov
