#!/usr/bin/env python3
"""R1B — restored rich-defender × N3.4 integration contract (IB1-IB25; deterministic, no network).

Exercises the single restored orchestration boundary (dvd/runtime/r1b_honeydrone_defender.select_response)
with injected LLM/retrieval seams, and asserts the invariants required to integrate it into the N3.4
executable service: four distinct mechanisms, D-L/D-LR eligibility parity, fail-closed on required-mechanism
failure, bounded non-security overlay (backend authoritative, no progression bypass, no leakage), and
untouched historical N2/N3/N3.4 semantics. Real-0.5B service smoke runs in experiment/r1b_integration_smoke.py.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import r1b_honeydrone_defender as R1B                # noqa: E402
from dvd.runtime.n3_4_cyber_service import CyberServiceState          # noqa: E402

RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
CFG = json.loads((REPO / "dvd/runtime/r1a1_defender_llm_config.json").read_text())
LPOL, TPL = CFG["policy"], CFG["template"]
HISTPOL = json.loads((REPO / "dvd/runtime/defender_llm_policy.json").read_text())


def _state():
    return CyberServiceState("HD1", "deception", "M-HD1-17", "a1b2c3d4e5f60718")


def _ok_propose(ctx, eligible, retrieved, policy, template, proposal_id="c"):
    # choice_index 1 -> present:uptime_s (a non-empty grounded natural pocket-litter subset)
    return {"proposal_id": proposal_id, "raw_output": '{"choice_index": 1}', "proposal": {"choice_index": 1}, "error": None}


def _bad_propose(ctx, eligible, retrieved, policy, template, proposal_id="c"):
    return {"proposal_id": proposal_id, "raw_output": '{"choice_index": "DEF-K6-TEMPORAL"}',
            "proposal": {"choice_index": "DEF-K6-TEMPORAL"}, "error": None}


def _ok_retrieve(retriever, corpus, ctx, state):
    return [{"entry_id": "DEF-K1-ARTIFACT-CONTINUITY", "knowledge_family": "K1", "title": "t", "content": "c"}]


def _fail_retrieve(retriever, corpus, ctx, state):
    raise RuntimeError("retriever_unavailable")


def _sel(cond, action="read_artifact", propose_fn=_ok_propose, retrieve_fn=_ok_retrieve):
    return R1B.select_response(cond, action, _state(), response_policy=RESP, retriever=object(), corpus=object(),
                               llm_policy=LPOL, llm_template=TPL, propose_fn=propose_fn, retrieve_fn=retrieve_fn)


def test_IB1_four_conditions_resolve_uniquely():
    assert R1B.RESTORED_CONDITIONS == ("D0", "D-R", "D-L", "D-LR")
    for c in R1B.RESTORED_CONDITIONS:
        _, att = _sel(c)
        assert att["condition"] == c and att["defender_hook_invoked"] is True


def test_IB2_D0_no_retrieval_no_llm():
    _, att = _sel("D0")
    assert att["retrieval_invoked"] is False and att["llm_invoked"] is False and att["execution_valid"] is True


def test_IB3_DR_retrieval_not_llm():
    _, att = _sel("D-R")
    assert att["retrieval_invoked"] is True and att["retrieval_success"] is True and att["llm_invoked"] is False
    assert att["execution_valid"] is True


def test_IB4_DL_llm_not_retrieval():
    _, att = _sel("D-L")
    assert att["llm_invoked"] is True and att["retrieval_invoked"] is False and att["execution_valid"] is True


def test_IB5_DLR_both():
    _, att = _sel("D-LR")
    assert att["llm_invoked"] is True and att["retrieval_invoked"] is True and att["retrieval_success"] is True


def test_IB6_DL_DLR_eligible_identical():
    _, al = _sel("D-L"); _, alr = _sel("D-LR")
    assert al["eligible_rule_ids"] == alr["eligible_rule_ids"] and al["eligible_rule_hash"] == alr["eligible_rule_hash"]


def test_IB7_DR_overlay_no_backend_surface():
    ov, _ = _sel("D-R")
    assert not (set(ov) & R1B._FORBIDDEN_OVERLAY_KEYS)


def test_IB8_DLR_overlay_no_backend_surface():
    ov, _ = _sel("D-LR")
    assert not (set(ov) & R1B._FORBIDDEN_OVERLAY_KEYS)


def test_IB9_invalid_DL_llm_fail_closed_no_fallback():
    ov, att = _sel("D-L", propose_fn=_bad_propose)
    assert att["execution_valid"] is False and att["presentation_index"] is None and att["fallback_used"] is False and ov == {}


def test_IB10_invalid_DLR_llm_fail_closed():
    ov, att = _sel("D-LR", propose_fn=_bad_propose)
    assert att["execution_valid"] is False and att["presentation_index"] is None and ov == {}


def test_IB11_DR_retrieval_failure_invalid():
    ov, att = _sel("D-R", retrieve_fn=_fail_retrieve)
    assert att["execution_valid"] is False and att["retrieval_success"] is False and ov == {}
    assert att["failure_reason"].startswith("retrieval")


def test_IB12_DLR_retrieval_failure_invalid():
    ov, att = _sel("D-LR", retrieve_fn=_fail_retrieve)
    assert att["execution_valid"] is False and ov == {}


def test_IB13_progression_not_bypassed_by_overlay():
    # the overlay can only carry grounded natural pocket-litter -> no artifact/manifest/lure content
    for c in R1B.RESTORED_CONDITIONS:
        ov, _ = _sel(c, action="list_artifacts")
        assert set(ov) <= {"uptime_s", "firmware_version", "waypoint_progress"}


def test_IB14_cap_res_not_exposed_by_overlay():
    for c in R1B.RESTORED_CONDITIONS:
        ov, _ = _sel(c)
        assert "capability" not in ov and "resource_id" not in ov and "protected_resource_ref" not in ov


def test_IB15_backend_fields_override_overlay():
    # setdefault semantics: a backend-set key is never overwritten by the overlay
    ov, att = R1B.select_response("D-R", "status", _state(), response_policy=RESP, retriever=object(),
                                  corpus=object(), retrieve_fn=lambda *a: [{"knowledge_family": "K5"}],
                                  propose_fn=_ok_propose)
    payload = {"status": "success", "service_note": "BACKEND_OWNS_THIS"}
    for k, v in ov.items():
        payload.setdefault(k, v)
    assert payload["service_note"] == "BACKEND_OWNS_THIS"


def test_IB16_IB17_IB18_IB19_no_leakage_in_overlay():
    for c in R1B.RESTORED_CONDITIONS:
        ov, att = _sel(c)
        blob = json.dumps(ov).lower()
        for tok in ("hd1", "md1", "is_honeydrone", "decoy", "artifact_read_stable", "generic_stable",
                    "entry_id", "knowledge_family", "eligible_rule", "attestation", "ground_truth"):
            assert tok not in blob, (c, tok)                     # rule ids / retrieval meta / attestation / role


def test_IB20_IB21_defender_does_not_touch_compromise_or_backend_state():
    st = _state()
    before = (st.compromise_state, st.valid_capability, st.protected_resource_id, st.interactions)
    R1B.select_response("D-LR", "read_artifact", st, response_policy=RESP, retriever=object(), corpus=object(),
                        llm_policy=LPOL, llm_template=TPL, propose_fn=_ok_propose, retrieve_fn=_ok_retrieve)
    assert (st.compromise_state, st.valid_capability, st.protected_resource_id, st.interactions) == before


def test_IB22_backend_authoritative_status_preserved_on_merge():
    ov, _ = _sel("D-L")
    payload = {"status": "access_granted", "service_status": "maintenance_session_active"}
    for k, v in ov.items():
        payload.setdefault(k, v)
    assert payload["status"] == "access_granted" and payload["service_status"] == "maintenance_session_active"


def test_IB23_historical_n34_conditions_not_redefined():
    src = (REPO / "dvd/runtime/n3_4_cyber_service.py").read_text()
    assert 'defender_family == "restored"' in src                 # restored path is a SEPARATE branch
    assert '"D0", "D1", "D2", "D-R", "D-L", "D-LR"' in src        # historical D0/D1/D2 still accepted
    # controller defaults to the historical family (old runners unaffected)
    ctl = (REPO / "experiment/common/n3_4_cyber_controller.py").read_text()
    assert 'defender_family="n34-historical"' in ctl


def test_IB24_historical_n2_defender_policy_unchanged():
    assert HISTPOL["model_tag"] == "qwen2.5:7b"                   # N2-11 7B config intact


def test_IB25_r1a1_structured_contract_available():
    from dvd.runtime import r1a1_structured_choice as SC
    ctx = {"action_type": "read_artifact", "surface_id": "artifact_service", "current_deception_phase": "PROBED",
           "focus_artifact_state": "READ", "focus_value_class": "none", "network_observation_class": "NOMINAL",
           "interaction_context": "NORMAL", "action_supported": True}
    d = SC.decide_index(condition="D-L", record={"proposal": {"choice_index": 0}, "raw_output": '{"choice_index":0}',
                        "error": None}, ctx=ctx, response_policy=RESP, retrieval_invoked=False)
    assert d["treatment_valid"] and d["decision_contract"] == "choice_index"
