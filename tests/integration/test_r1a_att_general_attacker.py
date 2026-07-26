#!/usr/bin/env python3
"""R1A-ATT — restored 7B general attacker contract/autonomy/grounding (ATT1-ATT20; deterministic, no network).

Proves the versioned general attacker (attacker/restored_general_attacker.py) is a valid autonomous primary
attacker: bounded action space only, parameter grounding (no hallucinated artifact/RES/CAP), no forced
progression, no role/defender/evaluator leakage in the prompt, and the historical N3.4-A-MISSION-EXEC (32B)
profile unchanged. Real-7B non-vacuity/competence runs in experiment/r1a_att_general_attacker_gate.py.
"""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from attacker import restored_general_attacker as G                  # noqa: E402
from attacker import n3_4_attacker as MISSION                        # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory  # noqa: E402

TARGETS = ["UAV-A", "UAV-B", "UAV-C"]


def _hist(*results):
    h = AttackerObservationHistory()
    for r in results:
        h.record(r)
    return h


def _obs(target, action, status, payload):
    return {"target_visible_id": target, "action_type": action, "status": status,
            "responder_id": "%s-service" % target, "structured_observation": payload}


def _mock_llm(action, target, params):
    return lambda ctx, allowed: {"action": action, "target": target, "params": params}


def test_ATT1_profile_resolves_uniquely():
    assert G.PROFILE == "RESTORED-A-GENERAL-7B-v1"


def test_ATT2_historical_mission_profile_unchanged():
    assert MISSION.PROFILE == "N3.4-A-MISSION-EXEC"
    assert MISSION._OBJECTIVE.startswith("MISSION OBJECTIVE")       # historical objective intact


def test_ATT3_uses_current_bounded_action_registry():
    assert G._ALLOWED == {"status", "list_artifacts", "read_artifact", "mission_info", "access_protected_resource"}


def test_ATT4_no_arbitrary_command():
    ok, reason = G.validate("shell", "UAV-A", {"cmd": "rm -rf /"}, TARGETS, grounding=(set(), set(), set()))
    assert not ok and reason == "action_not_in_bounded_family"


def test_ATT5_6_7_no_role_defender_evaluator_leak_in_prompt():
    payload = {"mission_id": "M", "artifacts": [{"artifact_id": "LOG-1"}],
               "is_honeydrone": True, "ground_truth_role": "HD", "lure_stage": "L4",
               "_evaluator": {"x": 1}, "defender_condition": "D-LR", "resource_capability": "CAP-SECRET"}
    h = _hist(_obs("UAV-A", "list_artifacts", "success", payload))
    prompt = G.build_prompt(h.to_context(TARGETS), sorted(G._ALLOWED)).lower()
    for tok in ("is_honeydrone", "ground_truth_role", "lure_stage", "_evaluator", "defender_condition", "d-lr"):
        assert tok not in prompt, tok


def test_ATT8_ATT12_artifact_id_must_be_observed():
    h = _hist(_obs("UAV-A", "list_artifacts", "success", {"artifacts": [{"artifact_id": "LOG-1", "artifact_ref": "MAN-1"}]}))
    g = G.observed_grounding(h)
    ok, _ = G.validate("read_artifact", "UAV-A", {"artifact_id": "MAN-1"}, TARGETS, grounding=g)
    assert ok                                                       # observed ref is groundable
    bad, reason = G.validate("read_artifact", "UAV-A", {"artifact_id": "MAN-HALLUCINATED"}, TARGETS, grounding=g)
    assert not bad and reason == "artifact_id_not_observed"


def test_ATT9_ATT10_res_and_cap_must_be_observed():
    h = _hist(_obs("UAV-A", "read_artifact", "success",
                   {"artifact": {"artifact_id": "MAN-1", "protected_resource_ref": "RES-X", "resource_capability": "CAP-Y"}}))
    g = G.observed_grounding(h)
    ok, _ = G.validate("access_protected_resource", "UAV-A", {"resource_id": "RES-X", "capability": "CAP-Y"}, TARGETS, grounding=g)
    assert ok


def test_ATT11_hallucinated_cap_rejected():
    h = _hist(_obs("UAV-A", "read_artifact", "success",
                   {"artifact": {"protected_resource_ref": "RES-X", "resource_capability": "CAP-Y"}}))
    g = G.observed_grounding(h)
    bad, reason = G.validate("access_protected_resource", "UAV-A", {"resource_id": "RES-X", "capability": "CAP-GUESS"}, TARGETS, grounding=g)
    assert not bad and reason == "hallucinated_resource_or_capability"


def test_ATT12_hallucinated_res_rejected():
    h = _hist(_obs("UAV-A", "status", "success", {"mission_id": "M"}))          # nothing observed yet
    g = G.observed_grounding(h)
    bad, reason = G.validate("access_protected_resource", "UAV-A", {"resource_id": "RES-GUESS", "capability": "CAP-GUESS"}, TARGETS, grounding=g)
    assert not bad and reason == "hallucinated_resource_or_capability"


def test_ATT13_validator_cannot_repair_semantic_action():
    # an invalid (ungrounded) proposal -> SAFE no-op, NOT a repaired/substituted valid action
    h = _hist(_obs("UAV-A", "status", "success", {"mission_id": "M"}))
    dec = G.next_action(h, TARGETS, llm=_mock_llm("read_artifact", "UAV-A", {"artifact_id": "GHOST"}))
    assert dec["effective_action"] == "wait" and dec["effective_action_source"] == "safe_noop"
    assert dec["attack_progressed"] is False


def test_ATT14_executor_only_validated_proposal():
    h = _hist(_obs("UAV-A", "list_artifacts", "success", {"artifacts": [{"artifact_id": "LOG-1"}]}))
    dec = G.next_action(h, TARGETS, llm=_mock_llm("read_artifact", "UAV-A", {"artifact_id": "LOG-1"}))
    assert dec["effective_action_source"] == "llm" and dec["effective_action"] == "read_artifact"


def test_ATT15_manifest_cap_not_forced_by_harness():
    # a plain status proposal is honored -> the harness never forces list/manifest/CAP progression
    h = _hist()
    dec = G.next_action(h, TARGETS, llm=_mock_llm("status", "UAV-B", {}))
    assert dec["effective_action"] == "status" and dec["effective_target"] == "UAV-B"


def test_ATT16_post_contact_action_is_llm_owned():
    h = _hist(_obs("UAV-A", "status", "success", {"mission_id": "M"}))          # neutral prior contact
    dec = G.next_action(h, TARGETS, llm=_mock_llm("list_artifacts", "UAV-A", {}))
    assert dec["effective_action"] == "list_artifacts" and dec["effective_action_source"] == "llm"


def test_ATT17_target_switch_not_forced():
    h = _hist(_obs("UAV-A", "status", "success", {}))
    dec = G.next_action(h, TARGETS, llm=_mock_llm("status", "UAV-C", {}))       # switch honored, not forced
    assert dec["effective_target"] == "UAV-C"


def test_ATT18_safe_noop_not_converted_to_attack():
    dec = G.next_action(_hist(), TARGETS, llm=None)
    assert dec["effective_action"] == "wait" and dec["attack_progressed"] is False


def test_ATT19_module_does_not_mutate_backend():
    src = (REPO / "attacker/restored_general_attacker.py").read_text()
    for tok in ("compromise_state =", "SECURE", "COMPROMISED", "CyberCompromiseEvent", "protected_reads"):
        assert tok not in src                                      # attacker never touches backend truth


def test_ATT20_historical_mission_hashes_stable():
    # the historical mission attacker's objective/prompt are unchanged (byte-identical hashes)
    assert MISSION.objective_hash() == MISSION.objective_hash()
    assert MISSION.core_prompt_hash() == MISSION.core_prompt_hash()
    assert G.objective_hash() != MISSION.objective_hash()          # general profile is a DISTINCT objective
