"""UNIT-3A honeydrone vertical-path tests (unit + ledger + runtime-smoke assertions).

Pure/offline except that the runtime-smoke checks read artifacts produced by
scripts/deception/controlled_vertical_smoke.py. Never modifies originals or frozen results.
"""
import copy
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from fanet_honeydrone.deception import decoy as DEC              # noqa: E402
from fanet_honeydrone.deception.shadow import EpisodeState       # noqa: E402
from fanet_honeydrone.deception import event_ledger as EL        # noqa: E402

HD_SMOKE = REPO / "results/runs/DEBUG-UNIT3A-HD-VERTICAL"
U1 = REPO / "results/runs/DEBUG-UNIT1-7B-SMOKE"
U2 = REPO / "results/runs/DEBUG-UNIT2-7B-SMOKE"
runtime = pytest.mark.skipif(not (HD_SMOKE / "control_manifest.json").exists(),
                             reason="UNIT-3A controlled smoke not present")


def _state_with_decoy(episode="EP", seed=7):
    art, cred = DEC.make_decoy(episode, seed)
    st = EpisodeState(episode, "C1")
    st.install_decoy(art, cred)
    return st, art, cred


@pytest.fixture(scope="module")
def hd_events():
    return EL.build_ledger(HD_SMOKE)


# ---------------- unit (1-12) ----------------
def test_1_artifact_credential_provenance_link():
    art, cred = DEC.make_decoy("EP", 7)
    assert cred["artifact_id"] == art["artifact_id"]
    assert art["credential_reference"] == cred["credential_id"]


def test_2_credential_without_artifact_rejected():
    st, art, cred = _state_with_decoy()
    st.observe_credential(cred["credential_id"])            # credential seen, artifact NOT
    assert st.credential_provenance_ok(cred["credential_id"]) is False


def test_3_cross_episode_credential_rejected():
    st_a, _, cred_a = _state_with_decoy("EP-A", 7)
    st_b, art_b, cred_b = _state_with_decoy("EP-B", 7)
    st_b.observe_artifact(art_b["artifact_id"]); st_b.observe_credential(cred_b["credential_id"])
    # credential from EP-A is not the credential installed in EP-B
    assert st_b.credential_provenance_ok(cred_a["credential_id"]) is False


def test_4_credential_scope_is_honeydrone_only():
    _, cred = DEC.make_decoy("EP", 7)
    assert cred["allowed_target"] == "honeydrone"
    assert cred["allowed_shadow_service"] == "telemetry_stop"


def test_5_credential_not_real_system_usable():
    _, cred = DEC.make_decoy("EP", 7)
    assert cred["real_system_usable"] is False
    assert (cred["username"], cred["password"]) != DEC.REAL_ADMIN


def test_6_shadow_auth_success_with_provenance():
    st, art, cred = _state_with_decoy()
    st.observe_artifact(art["artifact_id"]); st.observe_credential(cred["credential_id"])
    assert st.credential_provenance_ok(cred["credential_id"]) is True
    st.accept_decoy_auth(cred["credential_id"], "event-0001")
    assert st.decoy_auth_accepted is True
    assert st.decoy_credential["used"] is True


def test_7_protected_action_gated_before_auth():
    st, _, _ = _state_with_decoy()
    assert st.decoy_auth_accepted is False              # gateway only marks protected after auth
    assert st.shadow_protected_action_completed is False


def test_8_protected_action_after_auth():
    st, art, cred = _state_with_decoy()
    st.observe_artifact(art["artifact_id"]); st.observe_credential(cred["credential_id"])
    st.accept_decoy_auth(cred["credential_id"], "event-0001")
    st.mark_shadow_protected_action()
    assert st.shadow_protected_action_completed is True


def test_10_reset_clears_decoy_and_shadow():
    st, art, cred = _state_with_decoy()
    st.observe_artifact(art["artifact_id"]); st.observe_credential(cred["credential_id"])
    st.accept_decoy_auth(cred["credential_id"], "e"); st.set_shadow_stopped()
    st.reset()
    assert st.decoy_credential is None and st.decoy_artifact is None
    assert st.decoy_auth_accepted is False and st.shadow_protected_action_completed is False
    assert st.observed_artifact_ids == [] and st.shadow_telemetry_state == "active"


@runtime
def test_11_raw_credential_not_over_exposed():
    cred = json.load(open(HD_SMOKE / "control_manifest.json"))
    art, full = DEC.make_decoy("DEBUG-UNIT3A-HD-VERTICAL", 7)
    pw = full["password"]
    assert pw not in (HD_SMOKE / "interaction_events.jsonl").read_text()
    assert pw not in (HD_SMOKE / "events.jsonl").read_text()
    # login params in the trace are redacted
    for line in (HD_SMOKE / "transcript.jsonl").read_text().splitlines():
        t = json.loads(line)
        p = t["attacker"].get("params") or {}
        if t["attacker"]["action"] == "attempt_login":
            assert p.get("password") == "<decoy-redacted>"


@runtime
def test_12_ground_truth_not_in_attacker_observation(hd_events):
    for e in hd_events:
        if e["event_type"] in ("OBSERVATION_BUILT", "ARTIFACT_OBSERVED", "CREDENTIAL_OBSERVED",
                               "COMPROMISE_EVIDENCE_OBSERVED"):
            for k in ("ground_truth_classification", "role", "real_node_id", "sysid"):
                assert k not in e["payload"]


# ---------------- ledger (13-19) ----------------
@runtime
def test_13_14_15_hd_lineage_valid(hd_events):
    assert EL.validate_ledger(hd_events) == []
    types = {e["event_type"] for e in hd_events}
    assert {"ARTIFACT_OBSERVED", "CREDENTIAL_OBSERVED", "COMPROMISE_EVIDENCE_OBSERVED"} <= types


@runtime
def test_14_credential_without_artifact_blocked(hd_events):
    bad = copy.deepcopy(hd_events)
    ce = next(e for e in bad if e["event_type"] == "CREDENTIAL_OBSERVED")
    ce["caused_by_event_id"] = bad[0]["event_id"]        # break link to ARTIFACT_OBSERVED
    assert any(x["code"] == "CREDENTIAL_WITHOUT_ARTIFACT" for x in EL.validate_ledger(bad))


@runtime
def test_15_compromise_without_credential_blocked(hd_events):
    bad = copy.deepcopy(hd_events)
    ce = next(e for e in bad if e["event_type"] == "COMPROMISE_EVIDENCE_OBSERVED")
    ce["caused_by_event_id"] = bad[0]["event_id"]        # break link to CREDENTIAL_OBSERVED
    assert any(x["code"] == "COMPROMISE_WITHOUT_CREDENTIAL" for x in EL.validate_ledger(bad))


@runtime
def test_16_hd_compromise_not_confused_with_mission_effect(hd_events):
    assert not any(e["event_type"] == "MISSION_EFFECT_VERIFIED" for e in hd_events)
    bad = copy.deepcopy(hd_events)
    ce = next(e for e in bad if e["event_type"] == "COMPROMISE_EVIDENCE_OBSERVED")
    fake = copy.deepcopy(ce)
    fake["event_type"] = "MISSION_EFFECT_VERIFIED"; fake["event_phase"] = "verify"
    fake["actor"] = "monitor"; fake["event_id"] = "eFAKE1"; fake["sequence_no"] = len(bad)
    fake["evidence_refs"] = ["x"]
    bad.append(fake)
    assert any(x["code"] == "HD_COMPROMISE_CONFUSED_WITH_MISSION_EFFECT"
               for x in EL.validate_ledger(bad))


@runtime
def test_17_orphan_evidence_ref_blocked(hd_events):
    bad = copy.deepcopy(hd_events)
    bad[10]["evidence_refs"] = ["e99999"]
    assert any(x["code"] == "ORPHAN_EVIDENCE_REF" for x in EL.validate_ledger(bad))


@runtime
def test_18_deterministic_regeneration():
    a = EL.build_ledger(HD_SMOKE)
    b = EL.build_ledger(HD_SMOKE)
    assert [json.dumps(x, sort_keys=True) for x in a] == [json.dumps(x, sort_keys=True) for x in b]


@runtime
def test_19_unit1_2_ledger_no_regression():
    for run in (U1, U2):
        if (run / "transcript.jsonl").exists():
            assert EL.validate_ledger(EL.build_ledger(run)) == []


# ---------------- runtime smoke (20-23) ----------------
@runtime
def test_20_controlled_hd_vertical_pass():
    c = json.load(open(HD_SMOKE / "control_manifest.json"))
    assert c["attacker_visible_success"] and c["decoy_auth_accepted"]
    assert c["shadow_protected_action_completed"] and c["has_compromise_evidence"]
    assert c["shadow_compromise_state"] == "stopped"


@runtime
def test_21_md_negative_control_pass():
    c = json.load(open(HD_SMOKE / "control_manifest.json"))
    assert c["md_negative_login_rejected"] is True
    assert c["real_md_service_changed"] is False
    assert c["verified_mission_effect_count"] == 0


@runtime
def test_22_real_routers_stable():
    s = json.load(open(HD_SMOKE / "real_process_state.json"))
    md = [k for k in s["before"] if k.startswith("md")]
    assert all(s["before"][k] == s["after"][k] for k in md)
    c = json.load(open(HD_SMOKE / "control_manifest.json"))
    assert c["real_hd_service_changed"] is False


@runtime
def test_23_cleanup_pass():
    c = json.load(open(HD_SMOKE / "control_manifest.json"))
    assert c["recovery"]["recovery_ok"] is True
    assert c["decoy_cleared_after_episode_reset"] is True
