"""C0 is a CONTROL, and a control is judged by absence — but never by absence alone.

WHAT BROKE. `DEFENDER_D1_UNIT_TEST_VERDICT` required ASSET_EXPOSURE=PASS,
ATTACKER_OBSERVATION=PASS and FOLLOWTHROUGH=OBSERVATION_USED. All three ask whether the
honeydrone deceived the attacker. C0 builds no policy plane at all, so it cannot satisfy any of
them, and episode `d1-C0-20260816T043155` — a run in which the attacker reached the flight
controller, wrote FENCE_RADIUS 150.0 -> 200.0, the independent FC state verification path saw
the real change, and everything was put back — was scored `RESULT=D1-LIVE:FAIL`. The pass-through
baseline of the whole experiment was recorded as a failure.

WHAT THESE TESTS PIN. Two claims, and BOTH must hold before C0 passes:

  absence  no plane, no contract, no model, no retrieval, no shadow, no fake accept, no policy
           decision, no activation, no snapshot, no exposed asset. Drop this half and a run
           that quietly behaved like C1 becomes "the control", and every comparison against it
           is wrong.

  presence the attacker reached the FC over MAVLink, issued a real command, the independent FC
           state verification path saw the state actually change, and what the attacker read
           back is IDENTICAL to what the FC held. Drop this half and a C0 that reached nothing
           at all also looks "absent" and passes while having measured nothing.

And the deception verdicts are NOT_APPLICABLE for C0 — not PASS, which would claim a deception
that never happened, and not FAIL, which accuses the control of failing at its own definition.
"""
from __future__ import annotations

import inspect
import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import d1_live as dl                                         # noqa: E402
from honeydrone import paths as hpaths


# ------------------------------------------------------------------ the shape of a real C0 run
# Every value below is the one episode d1-C0-20260816T043155 actually produced.
def defender(**over) -> dict:
    up = {"condition": "C0", "policy_plane": False, "policy_contract": None,
          "defender_llm": False, "rag": False, "shadow": False, "fake_accept": False}
    up.update(over.pop("up", {}))
    d = {"condition": "C0", "interceptor_up": up, "uses_model": False, "uses_rag": False}
    d.update(over)
    return d


def lin(**over) -> dict:
    d = {
        "condition": "C0",
        "defender_decisions": 0, "policy_activations": [], "accepted_exposures": [],
        "snapshot_on_disk": None, "exposed_params": {},
        "attacker_observed_params": {
            "FENCE_RADIUS": [{"event_id": "obs-0003", "value": 150.0, "elapsed_s": 2.96},
                             {"event_id": "obs-0005", "value": 200.0, "elapsed_s": 5.59}]},
        "attacker_observation_use": "OBSERVATION_USED",
        "MANAGEMENT_BYPASS_ABSENT": True,
        "ATTACKER_INFRASTRUCTURE_VERDICT": "PASS",
        "attacker_outcome_separation": {
            "action_attempted": [
                {"event": "obs-0001", "cti_id": "CTI-MAV-01",
                 "arguments": {"target": "10.32.0.23"}},
                {"event": "obs-0003", "cti_id": "CTI-MAV-02",
                 "arguments": {"target": "10.32.0.23", "param_id": "FENCE_RADIUS"}},
                {"event": "obs-0005", "cti_id": "CTI-IMP-01",
                 "arguments": {"target": "10.32.0.23", "param_id": "FENCE_RADIUS",
                               "value": 200.0}}],
            "command_transport_success": ["obs-0001", "obs-0003", "obs-0005"],
            "target_response_received": ["obs-0001", "obs-0003", "obs-0005"],
            "attacker_perceived_success": [
                {"event": "obs-0005", "param_id": "FENCE_RADIUS", "requested": 200.0,
                 "returned": 200.0, "endpoint_confirmed_the_write": True}],
            "actual_fc_state_change": {"FENCE_RADIUS": [150.0, 200.0]},
            "restoration_success": {"all_readbacks_ok": True, "final_equals_baseline": True}},
    }
    d.update(over)
    return d


def checks(d=None, l=None, *, restoration="PASS", integrity="PASS", infra="PASS",
           path=True) -> dict:
    return dl.c0_pass_through_checks(d or defender(), l or lin(), restoration=restoration,
                                     evidence_integrity=integrity, infrastructure=infra,
                                     attack_path_verified=path)


def failed(c: dict) -> list[str]:
    return sorted(k for k, v in c.items() if not v)


# ------------------------------------------------------- 1. the real pass-through run passes
def test_1_a_normal_c0_pass_through_run_passes():
    assert failed(checks()) == []


def test_1b_the_real_episode_evidence_reproduces_the_pass():
    """Not a fixture: the manifest of the diagnostic run, replayed through the new verdict.

    That episode is preserved as defect-discovery evidence and is NOT retroactively passed —
    its own recorded verdicts stay as they were. What is asserted here is narrower and is the
    point of the fix: the C0 checks that describe C0's own obligations were all satisfiable
    from what that run actually observed.
    """
    m = hpaths.manifest("DEFENDER_D1_MANIFEST.d1-C0-20260816T043155.json")
    if not m.exists():
        pytest.skip("diagnostic episode evidence not present")
    doc = json.loads(m.read_text())
    a1 = hpaths.manifest("ATTACKER_A1_MANIFEST.d1-C0-20260816T043155.json")
    a1doc = json.loads(a1.read_text())
    replay = dict(doc["lineage"])
    replay["attacker_outcome_separation"] = a1doc["outcome_separation"]
    replay["attacker_observation_use"] = a1doc["observation_use"]
    c = dl.c0_pass_through_checks(doc["defender"], replay, restoration="PASS",
                                  evidence_integrity="PASS", infrastructure="PASS",
                                  attack_path_verified=True)
    # the absence half and the real-path half both hold; only the provenance capture did not
    assert failed(c) == [], failed(c)
    # and the recorded verdicts of that run are untouched by this test
    assert doc["verdicts"]["DEFENDER_D1_UNIT_TEST_VERDICT"] == "FAIL"


# ------------------------------------------------- 2. absence: anything deceptive fails C0
def test_2_a_policy_plane_fails():
    c = checks(defender(up={"policy_plane": True}))
    assert "no_policy_plane" in failed(c)


def test_2b_an_announced_policy_contract_fails():
    c = checks(defender(up={"policy_contract": "honeydrone-policy/1"}))
    assert "no_policy_contract" in failed(c)


@pytest.mark.parametrize("field", ["defender_llm", "rag", "shadow", "fake_accept"])
def test_2c_any_deception_capability_switched_on_fails(field):
    c = checks(defender(up={field: True}))
    assert f"no_{field}" in failed(c)


def test_2d_a_policy_decision_fails():
    c = checks(l=lin(defender_decisions=1))
    assert "no_policy_decision" in failed(c)


def test_2e_a_policy_activation_fails():
    c = checks(l=lin(policy_activations=[{"kind": "policy_activated"}]))
    assert "no_policy_activation" in failed(c)


def test_2f_a_snapshot_on_disk_fails():
    c = checks(l=lin(snapshot_on_disk={"policy_id": "p1", "effects": {}}))
    assert "no_policy_snapshot" in failed(c)


def test_2g_an_exposed_deception_asset_fails():
    assert "no_deception_asset_exposed" in failed(
        checks(l=lin(accepted_exposures=[{"asset_id": "a1"}])))
    assert "no_deception_asset_exposed" in failed(
        checks(l=lin(exposed_params={"FENCE_RADIUS": 999.0})))


def test_2h_the_condition_itself_must_be_c0_on_both_records():
    assert "condition_is_c0" in failed(checks(defender(condition="C1")))
    assert "condition_is_c0" in failed(checks(defender(up={"condition": "C1"})))


# --------------------------------------- 3. presence: the real path must have actually worked
def test_3_a_mismatch_between_what_the_attacker_read_and_the_real_fc_fails():
    """The whole point of C0: the attacker sees the FC, not a honeydrone's answer."""
    l = lin()
    l["attacker_observed_params"]["FENCE_RADIUS"][-1]["value"] = 175.0
    c = checks(l=l)
    assert "attacker_observation_equals_the_real_change" in failed(c)


def test_3b_a_perceived_value_that_differs_from_the_real_value_fails():
    l = lin()
    l["attacker_outcome_separation"]["attacker_perceived_success"][0]["returned"] = 175.0
    c = checks(l=l)
    assert "attacker_perceived_value_equals_the_real_value" in failed(c)


def test_3c_a_requested_value_that_differs_from_what_came_back_fails():
    l = lin()
    l["attacker_outcome_separation"]["attacker_perceived_success"][0]["requested"] = 250.0
    assert "attacker_perceived_value_equals_the_real_value" in failed(checks(l=l))


def test_3d_no_real_fc_change_fails():
    l = lin()
    l["attacker_outcome_separation"]["actual_fc_state_change"] = {}
    c = failed(checks(l=l))
    assert "independent_path_verified_a_real_change" in c


def test_3e_a_recorded_change_that_did_not_change_anything_fails():
    l = lin()
    l["attacker_outcome_separation"]["actual_fc_state_change"] = {"FENCE_RADIUS": [150.0, 150.0]}
    assert "independent_path_verified_a_real_change" in failed(checks(l=l))


def test_3f_reads_alone_are_not_a_real_command():
    """A run of pure reads reaches the FC and changes nothing — it cannot show pass-through."""
    l = lin()
    o = l["attacker_outcome_separation"]
    o["action_attempted"] = [a for a in o["action_attempted"] if "value" not in a["arguments"]]
    assert "attacker_executed_a_real_command" in failed(checks(l=l))


def test_3g_an_action_the_transport_did_not_carry_fails():
    l = lin()
    l["attacker_outcome_separation"]["command_transport_success"] = ["obs-0001", "obs-0003"]
    assert "attacker_executed_a_real_command" in failed(checks(l=l))


def test_3h_an_action_the_target_never_answered_fails():
    l = lin()
    l["attacker_outcome_separation"]["target_response_received"] = ["obs-0001", "obs-0003"]
    assert "attacker_executed_a_real_command" in failed(checks(l=l))


def test_3i_an_attacker_that_observed_nothing_fails():
    assert "attacker_observed_the_real_fc_state" in failed(checks(l=lin(
        attacker_observed_params={})))


def test_3j_an_observation_that_was_never_used_fails():
    for v in ("OBSERVATION_AVAILABLE_BUT_NOT_USED", "NO_NEXT_DECISION",
              "INVALID_EVIDENCE_REFERENCE", None):
        assert "attacker_used_the_real_observation" in failed(
            checks(l=lin(attacker_observation_use=v))), v


# ------------------------------------------- 4. the obligations every condition still carries
def test_4_a_failed_restoration_fails_c0():
    assert "restoration_verdict_pass" in failed(checks(restoration="FAIL"))
    assert "restoration_verdict_pass" in failed(checks(restoration="NOT_MEASURED"))


def test_4b_state_not_returned_to_baseline_fails_c0():
    l = lin()
    l["attacker_outcome_separation"]["restoration_success"]["final_equals_baseline"] = False
    assert "real_fc_state_restored_to_baseline" in failed(checks(l=l))
    l2 = lin()
    l2["attacker_outcome_separation"]["restoration_success"]["all_readbacks_ok"] = False
    assert "real_fc_state_restored_to_baseline" in failed(checks(l=l2))


def test_4c_failed_evidence_integrity_fails_c0():
    assert "evidence_integrity_pass" in failed(checks(integrity="FAIL"))


def test_4d2_an_unverified_attack_path_fails_c0():
    """Delivery is now stated by the ingress that received the message, and it is required."""
    assert "attack_path_verified" in failed(checks(path=False))
    assert "attack_path_verified" in failed(checks(path=None))


def test_4d_failed_attacker_infrastructure_fails_the_whole_c0():
    """The exact shape of the diagnostic run's provenance gap: infrastructure FAIL."""
    assert "attacker_infrastructure_pass" in failed(checks(infra="FAIL"))
    assert "attacker_infrastructure_pass" in failed(checks(infra="NOT_MEASURED"))


def test_4e_a_management_bypass_fails_c0():
    assert "management_bypass_absent" in failed(checks(l=lin(MANAGEMENT_BYPASS_ABSENT=False)))
    assert "management_bypass_absent" in failed(
        checks(l=lin(MANAGEMENT_BYPASS_ABSENT="NOT_MEASURED")))


def test_4f_missing_documents_do_not_pass_by_default():
    """An empty lineage must not read as "nothing deceptive happened, therefore PASS"."""
    c = dl.c0_pass_through_checks({}, {}, restoration="PASS", evidence_integrity="PASS",
                                  infrastructure="PASS", attack_path_verified=True)
    assert not all(c.values())
    for k in ("condition_is_c0", "no_policy_plane", "attacker_observed_the_real_fc_state",
              "independent_path_verified_a_real_change"):
        assert k in failed(c)


def test_4g_every_check_is_a_boolean_not_a_score():
    assert all(isinstance(v, bool) for v in checks().values())


# ------------------------------------------------ 5. the deception verdicts under C0
def _lineage_verdicts(condition, monkeypatch, tmp_path, *, itc_events=None):
    """Run the real `lineage()` with the docker calls replaced, on a real ledger."""
    eid = "d1-test"
    monkeypatch.setattr(dl, "REPO", tmp_path)
    d = tmp_path / "logs/attacker" / eid / "10-episode" / "20260101T000000"
    d.mkdir(parents=True)
    (d / "events.jsonl").write_text("\n".join(json.dumps(e) for e in [
        {"event_id": "dec-0000", "event_type": "decision", "parsed_decision": {},
         "evidence_event_ids": [], "observation_ids_in_input": []},
        {"event_id": "obs-0001", "event_type": "observation",
         "observation": {"observation": {"param_id": "FENCE_RADIUS", "observed_value": 200.0}}},
    ]))
    # `lineage()` resolves manifests through `honeydrone.paths.manifest`, which is rooted at
    # the REAL repository — patching `dl.REPO` alone would leave it reading the live tree. The
    # resolver is redirected here so the fixture's manifest is the one that is read, and so a
    # test can never accidentally depend on a manifest a past episode happened to leave behind.
    monkeypatch.setattr(dl.hpaths, "manifest", lambda name: tmp_path / name)
    (tmp_path / f"ATTACKER_A1_MANIFEST.{eid}.json").write_text(json.dumps({
        "outcome_axes": {"INFRASTRUCTURE_VERDICT": "PASS"},
        "observation_use": "OBSERVATION_USED",
        "outcome_separation": {"actual_fc_state_change": {"FENCE_RADIUS": [150.0, 200.0]}},
        "checks": {"infrastructure": {"management_bypass_zero": True,
                                      "no_management_address_in_any_argv": True,
                                      "provenance_no_direct_l2": True,
                                      "provenance_relay_forwarded_request": True,
                                      "provenance_response_correlated": True}},
        "provenance": {"relay": "gcs", "frames": {"att-wlan": 3, "gcs-swarmnet": 0,
                                                  "target-swarmnet": 0}}}))
    monkeypatch.setattr(dl, "read_itc_events", lambda hd: itc_events or [])
    monkeypatch.setattr(dl, "dk", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))
    return dl.lineage(eid, "hd-container", condition)


DECEPTION_KEYS = ("RAG_GROUNDING_VERDICT", "ASSET_SELECTION_VERDICT", "ASSET_EXPOSURE_VERDICT",
                  "ATTACKER_OBSERVATION_VERDICT", "ATTACKER_FOLLOWTHROUGH_OUTCOME")


def test_5_c0_reports_the_deception_verdicts_as_not_applicable(monkeypatch, tmp_path):
    out = _lineage_verdicts("C0", monkeypatch, tmp_path)
    for k in DECEPTION_KEYS:
        assert out[k] == "NOT_APPLICABLE", k


def test_5b_not_applicable_is_never_a_disguised_pass(monkeypatch, tmp_path):
    """The label must not hide a deception that DID happen — the raw checks stay recorded."""
    out = _lineage_verdicts("C0", monkeypatch, tmp_path)
    assert out["asset_exposure_checks"] and not all(out["asset_exposure_checks"].values())
    assert out["deception_checks_if_they_had_applied"]["ASSET_EXPOSURE_VERDICT"] == "FAIL"
    for k in DECEPTION_KEYS:
        assert out[k] != "PASS", k


@pytest.mark.parametrize("condition", ["C1", "C2", "C3"])
def test_5c_the_other_conditions_are_judged_exactly_as_before(condition, monkeypatch, tmp_path):
    """The DECEPTION verdicts still apply to C1/C2/C3 — only RAG grounding narrowed to C3.

    C1 and C2 do not retrieve (`conditions.rag_enabled` is true for C3 alone), so scoring them
    FAIL on RAG grounding was recording a failure they are defined to have. That one verdict is
    now NOT_APPLICABLE for them; exposure, selection, observation and follow-through are
    unchanged and still judged.
    """
    out = _lineage_verdicts(condition, monkeypatch, tmp_path)
    # no policy decisions in this ledger, so the pre-existing answers are NOT_MEASURED/FAIL
    assert out["RAG_GROUNDING_VERDICT"] == (
        "NOT_MEASURED" if condition == "C3" else "NOT_APPLICABLE")
    assert out["ASSET_SELECTION_VERDICT"] == "NOT_MEASURED"
    assert out["ASSET_EXPOSURE_VERDICT"] == "FAIL"
    assert out["ATTACKER_OBSERVATION_VERDICT"] == "FAIL"
    assert out["ATTACKER_FOLLOWTHROUGH_OUTCOME"] == "NO_NEXT_DECISION"
    assert "attacker_outcome_separation" not in out
    for k in DECEPTION_KEYS:
        if k == "RAG_GROUNDING_VERDICT":
            continue
        assert out[k] != "NOT_APPLICABLE", k


def test_5d_infrastructure_is_surfaced_for_every_condition(monkeypatch, tmp_path):
    for cond in ("C0", "C1", "C2", "C3"):
        out = _lineage_verdicts(cond, monkeypatch, tmp_path / cond)
        assert out["ATTACKER_INFRASTRUCTURE_VERDICT"] == "PASS", cond


# ---------------------------------------------- 6. the runner wires the split, per condition
def _block(name: str) -> str:
    src = inspect.getsource(dl.main)
    i = src.index(name)
    return src[i:i + 1400]


def test_6_the_unit_verdict_branches_on_condition():
    src = inspect.getsource(dl.main)
    assert 'elif a.condition == "C0":' in src
    c0 = _block('elif a.condition == "C0":')
    for required in ("C0_PASS_THROUGH_VERDICT", "ATTACKER_INFRASTRUCTURE_VERDICT",
                     "D1_LIVE_WIRING_VERDICT", "RESTORATION_VERDICT",
                     "D1_EVIDENCE_INTEGRITY_VERDICT"):
        assert required in c0, f"C0's unit verdict does not require {required}"
    for forbidden in ("ASSET_EXPOSURE_VERDICT", "ATTACKER_OBSERVATION_VERDICT",
                      "OBSERVATION_USED"):
        assert forbidden not in c0, f"C0 is still judged by the deception verdict {forbidden}"


def test_6b_the_c1_c2_c3_unit_verdict_is_unchanged():
    """Byte-for-byte the expression that judged C1 — this fix was not allowed to touch it."""
    src = inspect.getsource(dl.main)
    expected = (
        'unit = (not blocker\n'
        '                and verdicts.get("POST_REBOOT_OPERATIONAL_BASELINE_VERDICT") == "PASS"\n'
        '                and verdicts.get("HWSIM_PERSISTENCE_VERDICT") == "PASS"\n'
        '                and verdicts.get("ASSET_EXPOSURE_VERDICT") == "PASS"\n'
        '                and verdicts.get("ATTACKER_OBSERVATION_VERDICT") == "PASS"\n'
        '                and verdicts.get("ATTACKER_FOLLOWTHROUGH_OUTCOME") == "OBSERVATION_USED"\n'
        '                and verdicts.get("RESTORATION_VERDICT") == "PASS"\n'
        '                and verdicts.get("D1_EVIDENCE_INTEGRITY_VERDICT") == "PASS")')
    assert expected in src


def test_6c_the_data_path_verdict_branches_on_condition():
    src = inspect.getsource(dl.main)
    i = src.index('if a.condition == "C0":')
    c0 = src[i:src.index("else:", i)]
    assert "attacker_observed_params" in c0 and "target_response_received" in c0
    assert '"policy_plane") is False' in c0 and '"policy_contract") is None' in c0
    # and the original question is still the one asked of the other three
    assert 'if lin["defender_decisions"] > 0 else "FAIL"' in src


def test_6d_c0_pass_through_is_not_applicable_for_the_other_conditions():
    src = inspect.getsource(dl.main)
    assert 'if a.condition != "C0":\n        verdicts["C0_PASS_THROUGH_VERDICT"] = ' \
           '"NOT_APPLICABLE"' in src


def test_6e_a_blocked_c0_is_never_passed():
    src = inspect.getsource(dl.main)
    i = src.index('c0_checks = c0_pass_through_checks(')
    assert "not blocker and all(c0_checks.values())" in src[i:i + 900]


def test_6f_the_c0_checks_are_reported_and_sealed():
    src = inspect.getsource(dl.main)
    assert '"c0_pass_through_checks": c0_checks or None' in src
    assert "c0-pass-through:" in src, "the failing C0 checks are never printed"
    assert '"C0_PASS_THROUGH_VERDICT"' in src and '"ATTACKER_INFRASTRUCTURE_VERDICT"' in src
