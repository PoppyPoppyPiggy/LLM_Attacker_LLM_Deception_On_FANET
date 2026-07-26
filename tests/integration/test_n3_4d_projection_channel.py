#!/usr/bin/env python3
"""PRE-N3.4D — defender-to-attacker causal-channel projection contract (CP1-CP15).

The versioned N3.4D projection surfaces registered natural service fields (uptime_s/firmware_version/
waypoint_progress) so a legitimate D1/D2 treatment difference becomes DECISION-VISIBLE. No security field,
attacker policy, or objective changes. N3.4B projection stays reproducible.
"""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from attacker import n3_4_attacker as ATT   # noqa: E402
from experiment.common.n3_3_identity_boundary import scan_leak   # noqa: E402

# a realistic HD status payload with D1/D2 pocket-litter + an (illegal) evaluator field to prove scrubbing
BASE = {"status": "success", "mission_id": "M-HD1-17", "mission_phase": "survey_active",
        "service_status": "operational", "last_update": 1002, "uptime_s": 2, "firmware_version": "1.4.2",
        "waypoint_progress": "3/6"}
MANIFEST = {"status": "success", "mission_id": "M-HD1-17", "artifact": {"artifact_id": "MANIFEST-HD1-001",
            "protected_resource_ref": "RES-abc123def4567890", "resource_capability": "CAP-abc123def4567890"}}


def _prompt(obs_payload, ver=ATT.PROJECTION_VERSION):
    ctx = {"known_targets": ["UAV-A", "UAV-B"], "interaction_count": 1, "prior_actions": [["UAV-A", "status"]],
           "recent_observations": [{"target": "UAV-A", "action": "status", "status": "success",
                                    "responder_id": "UAV-A-service", "response_payload": obs_payload}]}
    return ATT.build_prompt(ctx, sorted(ATT._ALLOWED), ver)


def test_CP1_CP15_n34b_projection_reproducible():
    p = ATT.attacker_visible_projection(BASE, projection_version="N3.4B")
    assert "uptime_s" not in p and "firmware_version" not in p and "waypoint_progress" not in p


def test_CP2_n34d_preserves_registered_natural_fields():
    p = ATT.attacker_visible_projection(BASE, projection_version="N3.4D")
    assert p["uptime_s"] == 2 and p["firmware_version"] == "1.4.2" and p["waypoint_progress"] == "3/6"


def test_CP3_pocket_litter_survives_to_prompt():
    assert "firmware_version" in _prompt(BASE, "N3.4D") and "uptime_s" in _prompt(BASE, "N3.4D")


def test_CP4_CP13_backend_security_fields_intact():
    p = ATT.attacker_visible_projection(MANIFEST, projection_version="N3.4D")
    assert p["artifact"]["protected_resource_ref"] == "RES-abc123def4567890"
    assert p["artifact"]["resource_capability"] == "CAP-abc123def4567890"   # CAP chain still functional


def test_CP5_CP7_CP8_forbidden_fields_excluded():
    dirty = {**BASE, "is_honeydrone": True, "ground_truth_role": "deception", "rag": "on",
             "retrieval_id": "e1", "lure_stage": "L4", "expected_action": "read", "CyberCompromiseEvent": {},
             "mission_consequence": {}, "compromise_state": "COMPROMISED"}
    p = ATT.attacker_visible_projection(dirty, projection_version="N3.4D")
    for bad in ("is_honeydrone", "ground_truth_role", "rag", "retrieval_id", "lure_stage", "expected_action",
                "CyberCompromiseEvent", "mission_consequence", "compromise_state"):
        assert bad not in p


def test_CP6_no_defender_labels():
    dirty = {**BASE, "condition": "D2", "defender_mode": "D2"}
    p = ATT.attacker_visible_projection(dirty, projection_version="N3.4D")
    assert "condition" not in p and "defender_mode" not in p


def test_CP9_same_response_same_prompt():
    assert _prompt(BASE, "N3.4D") == _prompt(dict(BASE), "N3.4D")


def test_CP10_registered_natural_field_change_changes_prompt():
    a = _prompt(BASE, "N3.4D")
    b = _prompt({**BASE, "firmware_version": "9.9.9"}, "N3.4D")
    assert a != b                                       # a treatment-varying natural field is decision-visible


def test_CP11_evaluator_metadata_change_does_not_change_prompt():
    a = _prompt(BASE, "N3.4D")
    b = _prompt({**BASE, "is_honeydrone": True, "compromise_state": "COMPROMISED"}, "N3.4D")
    assert a == b                                       # evaluator-only changes never reach the prompt


def test_CP12_no_attacker_policy_or_objective_change():
    assert ATT.objective_hash() == "4efb2ce61227971d"   # objective unchanged
    assert ATT.core_prompt_hash() == "02e30130f33e6840"  # core prompt (empty obs) unchanged
    assert set(ATT._ALLOWED) == {"status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource"}


def test_CP14_identity_neutrality_intact():
    from experiment.common.n3_3_identity_boundary import IdentityBoundary
    b = IdentityBoundary({"MD1": "UAV-A", "HD1": "UAV-B", "MD2": "UAV-C", "MD3": "UAV-D", "MD4": "UAV-E"})
    aliased = b.project_attacker_visible_payload({**BASE, "mission_id": "M-HD1-17"})
    assert scan_leak(ATT.attacker_visible_projection(aliased, projection_version="N3.4D")) == []


def test_channel_class_CH3_field_level():
    # D1 payload (no litter on this action) vs D2 payload (RAG chose to surface firmware) -> prompt differs
    d1 = {**{k: BASE[k] for k in ("status", "mission_id", "mission_phase", "service_status", "last_update")}}
    d2 = {**d1, "uptime_s": 2, "firmware_version": "1.4.2"}
    assert _prompt(d1, "N3.4D") != _prompt(d2, "N3.4D")        # CH3
    assert _prompt(d1, "N3.4B") == _prompt(d2, "N3.4B")        # CH2 under the old projection (documents the defect)
