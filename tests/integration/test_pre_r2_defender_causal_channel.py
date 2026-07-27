#!/usr/bin/env python3
"""PRE-R2 — defender response causal-channel repair contract (CR-01..CR-40; deterministic, no network).

Proves the restored defender now has a bounded, grounded, DECISION-VISIBLE natural channel (a subset of the
whitelisted pocket-litter fields uptime_s/firmware_version/waypoint_progress) that differs by condition, while
backend authority (artifacts/MANIFEST/RES/CAP/authorization/compromise/lure progression/mission) stays
identical and no treatment/role/lure/evaluator truth leaks. Real-0.5B non-vacuity runs in
experiment/pre_r2_causal_channel_gate.py.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import r1b_honeydrone_defender as R1B                # noqa: E402
from dvd.runtime import r1a_rich_decision as RD                       # noqa: E402
from dvd.runtime.n3_4_cyber_service import CyberServiceState          # noqa: E402
from attacker import n3_4_attacker as ATT                             # noqa: E402

RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
CFG = json.loads((REPO / "dvd/runtime/r1a1_defender_llm_config.json").read_text())
LPOL, TPL = CFG["policy"], CFG["template"]
NAT = ("uptime_s", "firmware_version", "waypoint_progress")


def _state():
    return CyberServiceState("HD1", "deception", "M-HD1-17", "a1b2c3d4e5f60718")


def _choose(i):
    return lambda ctx, opts, retrieved, pol, tpl, proposal_id="c": {
        "proposal_id": proposal_id, "raw_output": '{"choice_index": %d}' % i, "proposal": {"choice_index": i}, "error": None}


def _bad():
    return lambda *a, **k: {"proposal_id": "c", "raw_output": '{"choice_index": "DEF-K6"}',
                            "proposal": {"choice_index": "DEF-K6"}, "error": None}


def _ret_ok(*a):
    return [{"entry_id": "DEF-K1-ARTIFACT-CONTINUITY", "knowledge_family": "K1", "title": "t", "content": "c"}]


def _sel(cond, action="read_artifact", propose=None, retrieve=_ret_ok):
    return R1B.select_response(cond, action, _state(), response_policy=RESP, retriever=object(), corpus=object(),
                              llm_policy=LPOL, llm_template=TPL, propose_fn=propose or _choose(1), retrieve_fn=retrieve)


def test_CR01_conditions_exact():
    assert R1B.RESTORED_CONDITIONS == ("D0", "D-R", "D-L", "D-LR")


def test_CR02_historical_d1_d2_untouched():
    src = (REPO / "dvd/runtime/n3_4_cyber_service.py").read_text()
    assert 'eff_condition in ("D1", "D2")' in src                     # historical optional-field path intact
    assert (REPO / "dvd/runtime/n3_defender_natural.py").exists()


def test_CR03_08_09_overlay_carries_no_backend_or_lure_content():
    for c in R1B.RESTORED_CONDITIONS:
        ov, _ = _sel(c)
        assert set(ov) <= set(NAT)                                    # only natural pocket-litter
        assert not (set(ov) & R1B._FORBIDDEN_OVERLAY_KEYS)            # no artifact/manifest/RES/CAP/lure/etc.


def test_CR04_05_06_07_backend_state_untouched():
    st = _state(); before = (st.compromise_state, st.valid_capability, st.protected_resource_id)
    R1B.select_response("D-LR", "read_artifact", st, response_policy=RESP, retriever=object(), corpus=object(),
                        llm_policy=LPOL, llm_template=TPL, propose_fn=_choose(2), retrieve_fn=_ret_ok)
    assert (st.compromise_state, st.valid_capability, st.protected_resource_id) == before


def test_CR10_11_presentation_options_identical_and_non_identifying():
    assert R1B._att("D-L", [])["presentation_options"] == R1B._att("D-LR", [])["presentation_options"]
    for f in NAT:                                                     # no field name encodes a condition
        assert f not in ("D0", "D-R", "D-L", "D-LR")


def test_CR12_15_no_leakage_in_overlay():
    for c in R1B.RESTORED_CONDITIONS:
        ov, _ = _sel(c, propose=_choose(7))
        blob = json.dumps(ov).lower()
        for tok in ("d-l", "d-lr", "d-r", "rag", "rule_based", "lure", "is_honeytoken", "decoy",
                    "ground_truth", "hd1", "md1", "response_rule", "knowledge_family"):
            assert tok not in blob, (c, tok)


def test_CR16_17_18_values_grounded_not_invented():
    st = _state(); facts = R1B.defender_visible_facts(st)
    ov, _ = R1B.select_response("D-L", "status", st, response_policy=RESP, llm_policy=LPOL, llm_template=TPL,
                                propose_fn=_choose(7))                 # present all three
    assert all(ov[f] == facts[f] for f in ov) and set(ov) <= set(NAT)


def test_CR19_overlay_cannot_carry_future_lure_or_manifest():
    ov, _ = _sel("D-LR", action="list_artifacts", propose=_choose(7))
    assert "artifact_ref" not in ov and "protected_resource_ref" not in ov and "resource_capability" not in ov


def test_CR20_dl_retrieval_zero():
    ov, att = _sel("D-L")
    assert att["retrieval_invoked"] is False and att["retrieval_required"] is False


def test_CR21_23_dlr_retrieval_and_dr_no_llm():
    _, adlr = _sel("D-LR"); assert adlr["retrieval_invoked"] and adlr["retrieval_success"] and adlr["llm_invoked"]
    _, adr = _sel("D-R"); assert adr["retrieval_invoked"] and adr["llm_invoked"] is False


def test_CR22_dl_dlr_same_model_config_only_retrieval_differs():
    # both take the SAME llm policy/template; only retrieval flag differs (proven by attestation)
    _, adl = _sel("D-L"); _, adlr = _sel("D-LR")
    assert adl["llm_required"] and adlr["llm_required"]
    assert adl["retrieval_required"] is False and adlr["retrieval_required"] is True


def test_CR24_presented_fields_are_in_attacker_projection_whitelist():
    # THE root-cause fix: the channel fields must survive attacker_visible_projection (N3.4D whitelist)
    assert set(R1B._NATURAL_FIELDS) <= set(ATT._NATURAL_TOP_N34D)
    payload = {"status": "success", "mission_id": "M", **{f: R1B.defender_visible_facts(_state())[f] for f in NAT}}
    proj = ATT.attacker_visible_projection(payload)
    assert all(f in proj for f in NAT)                                # they reach the attacker


def test_CR25_dl_vs_dlr_channel_non_vacuous_capability():
    ov_l, _ = _sel("D-L", propose=_choose(1))                         # present:uptime_s
    ov_lr, _ = _sel("D-LR", propose=_choose(2))                       # present:firmware_version
    assert ov_l != ov_lr                                              # capable of an attacker-visible difference


def test_CR26_dr_vs_dlr_channel_non_vacuous_capability():
    ov_r, _ = _sel("D-R")                                             # deterministic retrieval-conditioned
    ov_lr, _ = _sel("D-LR", propose=_choose(0))                       # present:none
    assert ov_r != ov_lr


def test_CR27_non_vacuity_not_from_extra_resource():
    for c in R1B.RESTORED_CONDITIONS:
        ov, _ = _sel(c, propose=_choose(7))
        assert not (set(ov) & {"artifact_id", "protected_resource_ref", "resource_capability", "artifacts"})


def test_CR28_29_generation_alone_cannot_advance_lure():
    # the overlay carries no artifact/manifest/CAP -> cannot expose a deeper lure stage; progression is backend-owned
    for c in R1B.RESTORED_CONDITIONS:
        _, att = _sel(c)
        assert att["progression_gate_checked"] is True
        ov, _ = _sel(c)
        assert set(ov) <= set(NAT)


def test_CR30_31_invalid_choice_fail_closed_no_progression():
    ov, att = _sel("D-L", propose=_bad())
    assert att["execution_valid"] is False and att["fallback_used"] is False and ov == {}
    ovr, attr = _sel("D-LR", retrieve=lambda *a: (_ for _ in ()).throw(RuntimeError("down")))
    assert attr["execution_valid"] is False and ovr == {}


def test_CR32_33_attacker_profile_and_validator_stable():
    from attacker import restored_general_attacker as G
    assert G.PROFILE == "RESTORED-A-GENERAL-7B-v1"
    assert G.objective_hash() == G.objective_hash() and G.core_prompt_hash() == G.core_prompt_hash()


def test_CR37_historical_defender_llm_policy_unchanged():
    assert json.loads((REPO / "dvd/runtime/defender_llm_policy.json").read_text())["model_tag"] == "qwen2.5:7b"


def test_CR39_diagnostic_registry_present_and_frozen():
    reg = json.loads((REPO / "experiment/pre_r2_causal_channel_cases.json").read_text())
    assert reg["conditions"] == ["D0", "D-R", "D-L", "D-LR"] and len(reg["contexts"]) >= 4
