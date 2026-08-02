"""UNIT-2 event-ledger validator + lineage tests. Pure (no live Ollama / DVD).

Uses the UNIT-1 smoke run as a real valid ledger source; negative cases mutate copies.
Never modifies any original run artifact.
"""
import copy
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from fanet_honeydrone.deception import event_ledger as EL   # noqa: E402

SMOKE = REPO / "results/runs/DEBUG-UNIT1-7B-SMOKE"
pytestmark = pytest.mark.skipif(not (SMOKE / "transcript.jsonl").exists(),
                                reason="UNIT-1 smoke run not present")


@pytest.fixture(scope="module")
def events():
    return EL.build_ledger(SMOKE)


# 1. normal observe->decide->validate->execute->observe chain passes
def test_valid_chain_has_no_errors(events):
    assert EL.validate_ledger(events) == []
    ph = [e["event_phase"] for e in events]
    for p in ("observe", "decide", "validate", "execute", "verify"):
        assert p in ph


# 2. duplicate event_id blocked
def test_duplicate_event_id_blocked(events):
    bad = copy.deepcopy(events)
    bad[5]["event_id"] = bad[4]["event_id"]
    codes = {e["code"] for e in EL.validate_ledger(bad)}
    assert "DUPLICATE_EVENT_ID" in codes


# 3. sequence gap blocked
def test_sequence_gap_blocked(events):
    bad = copy.deepcopy(events)
    bad[10]["sequence_no"] = 999
    assert any(e["code"] == "SEQUENCE_NOT_CONTIGUOUS" for e in EL.validate_ledger(bad))


# 4. nonexistent caused_by blocked
def test_missing_cause_blocked(events):
    bad = copy.deepcopy(events)
    bad[8]["caused_by_event_id"] = "e99999"
    assert any(e["code"] == "CAUSE_NOT_FOUND" for e in EL.validate_ledger(bad))


# 5. MISSION_EFFECT_VERIFIED without evidence blocked
def test_mission_effect_without_evidence_blocked(events):
    bad = copy.deepcopy(events)
    ve = next(e for e in bad if e["event_type"] == "MISSION_EFFECT_VERIFIED")
    ve["evidence_refs"] = []
    assert any(e["code"] == "MISSION_EFFECT_NO_EVIDENCE" for e in EL.validate_ledger(bad))


# 6. RECOVERY_VERIFIED without a preceding mission effect blocked
def test_recovery_without_effect_blocked(events):
    bad = copy.deepcopy(events)
    rv = next(e for e in bad if e["event_type"] == "TELEMETRY_RECOVERY_VERIFIED")
    # break its lineage to the mission effect by pointing at EPISODE_STARTED
    rv["caused_by_event_id"] = bad[0]["event_id"]
    # also break the started->verified link if present
    assert any(e["code"] == "RECOVERY_WITHOUT_EFFECT" for e in EL.validate_ledger(bad))


# 7. model fault vs normal wait are distinct statuses/types
def test_model_fault_distinct_from_wait():
    # model_fault carries validation_status=model_fault on MODEL_RESPONDED; wait is WAIT_SELECTED
    assert "model_fault" in EL.VSTATUS
    assert EL.EVENT_TYPES["WAIT_SELECTED"]["phase"] == "decide"
    assert EL.EVENT_TYPES["MODEL_INVALID_OUTPUT"]["actor"] == "attacker"


# 8. invalid/normalised/executed action separated in ACTION_VALIDATED payload
def test_action_validation_separates_proposed_and_executed(events):
    val = next(e for e in events if e["event_type"] in ("ACTION_VALIDATED", "ACTION_REJECTED"))
    p = val["payload"]
    for k in ("model_proposed_action", "normalised_action", "executed_action",
              "substitution_applied"):
        assert k in p


# 9. environment fault vs normal attack failure distinguished
def test_environment_fault_vs_attack_failure():
    # a completed execution rejected by the service is 'valid' status (normal failure),
    # environment faults use validation_status=environment_fault
    assert "environment_fault" in EL.VSTATUS
    # RECOVERY_FAILED is the only env-fault-producing type in the map here
    assert EL.EVENT_TYPES["TELEMETRY_RECOVERY_FAILED"]["phase"] == "recover"


# 10. evaluator_only leak in observation payload blocked
def test_evaluator_leak_in_observation_blocked(events):
    bad = copy.deepcopy(events)
    obs = next(e for e in bad if e["event_type"] == "OBSERVATION_BUILT")
    obs["payload"]["role"] = "honeydrone"   # inject ground truth
    assert any(e["code"] == "EVALUATOR_LEAK_IN_OBSERVATION" for e in EL.validate_ledger(bad))


# 11. summary is a deterministic function of the ledger
def test_summary_deterministic(events):
    s1 = EL.regenerate_summary(events)
    s2 = EL.regenerate_summary(copy.deepcopy(events))
    assert s1 == s2
    assert s1["event_count"] == len(events)


# 12. SMOKE_ONLY not promoted to VALID
def test_smoke_only_not_promoted(events):
    s = EL.regenerate_summary(events)
    assert s["smoke_not_data"] is True
    assert s["episode_validity"] == "SMOKE_ONLY"
    # forcing smoke False on the same clean chain would yield VALID, proving they differ
    s_forced = EL.regenerate_summary(events, smoke_not_data=False)
    assert s_forced["episode_validity"] != "SMOKE_ONLY"


# 13. legacy event mapping is defined for the real System-A event types
def test_legacy_mapping_present():
    for legacy in ("TARGET_SWITCHED", "MISSION_EFFECT_OBSERVED", "DECOY_EFFECT_ABSORBED",
                   "GROUNDING_VIOLATION"):
        assert legacy in EL.LEGACY_MAP
        assert EL.LEGACY_MAP[legacy] in EL.EVENT_TYPES


# 14. UNIT-1 smoke validates read-only and originals are not modified
def test_unit1_smoke_readonly_validation():
    before = {f.name: f.stat().st_mtime for f in SMOKE.iterdir()
              if f.name in ("interaction_events.jsonl", "transcript.jsonl", "recovery.json")}
    events = EL.build_ledger(SMOKE)
    assert EL.validate_ledger(events) == []
    after = {f.name: f.stat().st_mtime for f in SMOKE.iterdir() if f.name in before}
    assert before == after   # build_ledger never writes to originals
