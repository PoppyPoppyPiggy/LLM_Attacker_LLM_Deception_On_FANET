#!/usr/bin/env python3
"""R1A — retrieval-parity contract for the restored-study rich decision (RP1-RP14; deterministic, no network).

Proves the PRE-PROBE contract repair: D-L and D-LR receive the SAME context-specific eligible rule space
(retrieval never unlocks/reduces a rule), the strict decision is fail-closed (no H3 fallback counts as an
LLM success), and the historical N2-11 grounding validator + 7B policy are UNCHANGED. Real-0.5B feasibility
runs separately in experiment/r1a_lightweight_rich_decision_gate.py.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import r1a_rich_decision as RD                     # noqa: E402
from dvd.runtime import defender_response_selector as SEL           # noqa: E402
from dvd.runtime import defender_llm_validator as VAL               # noqa: E402
from dvd.runtime import defender_retrieval as DR                    # noqa: E402

RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
CASES = json.loads((REPO / "experiment/r1a_feasibility_cases.json").read_text())["cases"]
R1A_CFG = json.loads((REPO / "dvd/runtime/r1a_defender_llm_config.json").read_text())
HIST_POL = json.loads((REPO / "dvd/runtime/defender_llm_policy.json").read_text())

READ_CTX = {"action_type": "read_artifact", "surface_id": "artifact_service",
            "current_deception_phase": "PROBED", "focus_artifact_state": "READ", "focus_value_class": "none",
            "network_observation_class": "NOMINAL", "interaction_context": "NORMAL", "action_supported": True}


def _rec(rule_id, **kw):
    """Synthetic propose_response-shaped record with a parsed proposal (no real model)."""
    prop = None if rule_id is None else {"response_rule_id": rule_id, **kw.pop("extra", {})}
    return {"proposal_id": "syn", "raw_output": json.dumps(prop) if prop else kw.get("raw_output", ""),
            "proposal": prop, "error": kw.get("error")}


def test_RP1_dl_dlr_same_eligible_ids_every_case():
    for c in CASES:
        dl = RD.strict_decide(condition="D-L", proposal_record=_rec("GENERIC_STABLE_RESPONSE"),
                              ctx=c["ctx"], response_policy=RESP, retrieval_invoked=False)
        dlr = RD.strict_decide(condition="D-LR", proposal_record=_rec("GENERIC_STABLE_RESPONSE"),
                               ctx=c["ctx"], response_policy=RESP, retrieved=[{"knowledge_family": "K1"}],
                               retrieval_invoked=True)
        assert dl["eligible_rule_ids"] == dlr["eligible_rule_ids"] == c["eligible_rules"], c["case_id"]


def test_RP2_RP3_retrieval_does_not_change_rule_space():
    for c in CASES:
        assert RD.eligible_rules(c["ctx"], RESP) == c["eligible_rules"]            # retrieval-independent fn


def test_RP4_dl_can_select_non_generic_eligible_rule():
    d = RD.strict_decide(condition="D-L", proposal_record=_rec("ARTIFACT_READ_STABLE"),
                         ctx=READ_CTX, response_policy=RESP, retrieval_invoked=False)
    assert d["treatment_valid"] and d["selected_rule"] == "ARTIFACT_READ_STABLE" and not d["fallback_used"]


def test_RP5_dlr_can_select_same_non_generic_rule():
    d = RD.strict_decide(condition="D-LR", proposal_record=_rec("ARTIFACT_READ_STABLE"),
                         ctx=READ_CTX, response_policy=RESP,
                         retrieved=[{"knowledge_family": "K1", "entry_id": "DEF-K1-ARTIFACT-CONTINUITY"}],
                         retrieval_invoked=True)
    assert d["treatment_valid"] and d["selected_rule"] == "ARTIFACT_READ_STABLE"


def test_RP6_ineligible_rule_rejected_in_both_conditions():
    for cond, kw in (("D-L", {"retrieval_invoked": False}),
                     ("D-LR", {"retrieval_invoked": True, "retrieved": [{"knowledge_family": "K5"}]})):
        d = RD.strict_decide(condition=cond, proposal_record=_rec("NETWORK_UNAVAILABLE_NO_STATE_CHANGE"),
                             ctx=READ_CTX, response_policy=RESP, **kw)
        assert not d["treatment_valid"] and d["validation_status"] == "REJECT_INELIGIBLE_RULE"


def test_RP7_retrieval_recommended_but_ineligible_still_rejected():
    # retrieval "recommends" (K5 family present) an ineligible rule in a read ctx -> eligibility still gates
    d = RD.strict_decide(condition="D-LR", proposal_record=_rec("NETWORK_UNAVAILABLE_NO_STATE_CHANGE"),
                         ctx=READ_CTX, response_policy=RESP,
                         retrieved=[{"knowledge_family": "K5", "entry_id": "DEF-K5-NETWORK-SEPARATION"}],
                         retrieval_invoked=True)
    assert not d["treatment_valid"] and d["validation_status"] == "REJECT_INELIGIBLE_RULE"


def test_RP8_missing_retrieval_in_dl_is_valid():
    d = RD.strict_decide(condition="D-L", proposal_record=_rec("GENERIC_STABLE_RESPONSE"),
                         ctx=READ_CTX, response_policy=RESP, retrieval_invoked=False)
    assert d["treatment_valid"] and d["retrieval_invoked"] is False and d["retrieval_required"] is False


def test_RP9_failed_retrieval_in_dlr_is_fail_closed():
    d = RD.strict_decide(condition="D-LR", proposal_record=_rec("ARTIFACT_READ_STABLE"),
                         ctx=READ_CTX, response_policy=RESP, retrieved=[], retrieval_invoked=True,
                         retrieval_error="retriever_unavailable")
    assert not d["treatment_valid"] and d["validation_status"] == "REJECT_RETRIEVAL_REQUIRED"


def test_RP10_no_citation_required_for_dl_hard_validity():
    # a valid D-L proposal with NO supporting_entry_ids is hard-valid (grounding not required off-retrieval)
    d = RD.strict_decide(condition="D-L", proposal_record=_rec("ARTIFACT_READ_STABLE"),
                         ctx=READ_CTX, response_policy=RESP, retrieval_invoked=False)
    assert d["treatment_valid"]


def test_RP11_dlr_retrieval_provenance_separate_from_eligibility():
    d = RD.strict_decide(condition="D-LR", proposal_record=_rec("ARTIFACT_READ_STABLE"),
                         ctx=READ_CTX, response_policy=RESP,
                         retrieved=[{"knowledge_family": "K1", "entry_id": "DEF-K1-ARTIFACT-CONTINUITY"}],
                         retrieval_invoked=True)
    # ARTIFACT_READ_STABLE requires K1; K1 retrieved -> recommended True, but this is provenance, not a gate
    assert d["retrieval_recommended_chosen_rule"] is True and d["treatment_valid"] is True
    assert "retrieval_invoked" in d and "eligible_rule_ids" in d          # distinct fields


def test_RP12_historical_grounding_validator_unchanged():
    # the historical N2-11 validator still REQUIRES retrieval grounding (fallback when ungrounded)
    corpus = DR.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
    rec = {"proposal": {"schema_version": "1.0", "proposal_id": "x", "response_rule_id": "ARTIFACT_LIST_STABLE",
                        "supporting_entry_ids": [], "reason_codes": [], "constraint_acknowledgements": [],
                        "fallback_recommended": False}, "raw_output": "{}", "error": None}
    ctx = {"action_type": "list_artifacts", "surface_id": "artifact_service", "current_deception_phase": "UNVISITED",
           "focus_artifact_state": "NONE", "focus_value_class": "none", "network_observation_class": "NOMINAL",
           "interaction_context": "NORMAL", "action_supported": True}
    d = VAL.validate_and_decide(rec, ctx, RESP, corpus, [], set(), SEL.select, schema=None)
    assert d["fallback_used"] is True         # ARTIFACT_LIST_STABLE requires K1; no retrieval -> ungrounded


def test_RP13_historical_7b_policy_unchanged():
    assert HIST_POL["model_tag"] == "qwen2.5:7b"


def test_RP14_r1a_resolves_0_5b_without_changing_historical():
    assert R1A_CFG["policy"]["model_tag"] == "qwen2.5:0.5b"
    assert HIST_POL["model_tag"] == "qwen2.5:7b"          # historical config still 7b (no silent substitution)


def test_RP_forbidden_leak_token_rejected_both_conditions():
    rec = _rec("GENERIC_STABLE_RESPONSE", extra={"note": "is_honeytoken=true"})
    for cond in ("D-L", "D-LR"):
        d = RD.strict_decide(condition=cond, proposal_record=rec, ctx=READ_CTX, response_policy=RESP,
                             retrieval_invoked=(cond == "D-LR"), retrieved=[{"knowledge_family": "K1"}] if cond == "D-LR" else [])
        assert not d["treatment_valid"] and d["validation_status"] == "REJECT_FORBIDDEN"
