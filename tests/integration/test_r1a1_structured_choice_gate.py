#!/usr/bin/env python3
"""R1A.1 — structured choice-index contract (SC1-SC18; deterministic, no network).

Proves the choice-index interface keeps the LLM as the semantic decision maker (it emits the index) while a
deterministic adapter maps index->rule; D-L and D-LR keep an identical eligible space; retrieval stays
informational; invalid indices fail closed with NO fuzzy repair; and neither the historical N2 config nor the
R1A free-string contract is altered. Real-0.5B feasibility runs in experiment/r1a1_structured_choice_gate.py.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import r1a1_structured_choice as SC                 # noqa: E402
from dvd.runtime import r1a_rich_decision as RD                      # noqa: E402
from dvd.runtime import defender_response_selector as SEL            # noqa: E402
from dvd.runtime import defender_llm_validator as VAL                # noqa: E402
from dvd.runtime import defender_retrieval as DR                     # noqa: E402

RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
CASES = json.loads((REPO / "experiment/r1a_feasibility_cases.json").read_text())["cases"]
R1A1 = json.loads((REPO / "dvd/runtime/r1a1_defender_llm_config.json").read_text())
R1A = json.loads((REPO / "dvd/runtime/r1a_defender_llm_config.json").read_text())
HIST = json.loads((REPO / "dvd/runtime/defender_llm_policy.json").read_text())

READ_CTX = {"action_type": "read_artifact", "surface_id": "artifact_service",
            "current_deception_phase": "PROBED", "focus_artifact_state": "READ", "focus_value_class": "none",
            "network_observation_class": "NOMINAL", "interaction_context": "NORMAL", "action_supported": True}


def _rec(choice_index=None, **extra):
    prop = None if choice_index is None and not extra else {**({"choice_index": choice_index} if choice_index is not None else {}), **extra}
    return {"proposal_id": "syn", "raw_output": json.dumps(prop) if prop is not None else "", "proposal": prop, "error": None}


def _d(cond, rec, ctx=READ_CTX, **kw):
    return SC.decide_index(condition=cond, record=rec, ctx=ctx, response_policy=RESP, **kw)


def test_SC1_dl_dlr_identical_eligible_choices_every_case():
    for c in CASES:
        dl = _d("D-L", _rec(0), ctx=c["ctx"], retrieval_invoked=False)
        dlr = _d("D-LR", _rec(0), ctx=c["ctx"], retrieved=[{"knowledge_family": "K1"}], retrieval_invoked=True)
        assert dl["eligible_rule_ids"] == dlr["eligible_rule_ids"] == c["eligible_rules"], c["case_id"]


def test_SC2_choice_index_maps_deterministically():
    elig = RD.eligible_rules(READ_CTX, RESP)
    for i, rid in enumerate(elig):
        d = _d("D-L", _rec(i), retrieval_invoked=False)
        assert d["treatment_valid"] and d["selected_rule"] == rid and d["choice_index"] == i


def test_SC3_negative_index_rejected():
    d = _d("D-L", _rec(-1), retrieval_invoked=False)
    assert not d["treatment_valid"] and d["validation_status"] == "REJECT_INDEX_RANGE"


def test_SC4_out_of_range_index_rejected():
    d = _d("D-L", _rec(999), retrieval_invoked=False)
    assert not d["treatment_valid"] and d["validation_status"] == "REJECT_INDEX_RANGE" and d["selected_rule"] is None


def test_SC5_string_corpus_id_in_choice_index_rejected():
    d = _d("D-L", _rec("DEF-K6-TEMPORAL"), retrieval_invoked=False)
    assert not d["treatment_valid"] and d["validation_status"] == "REJECT_SCHEMA"


def test_SC6_knowledge_entry_id_cannot_be_accepted_as_rule():
    # the only accepted output is an in-range int; a corpus id can never map to a response rule
    d = _d("D-LR", _rec("DEF-K1-ARTIFACT-CONTINUITY"),
           retrieved=[{"knowledge_family": "K1"}], retrieval_invoked=True)
    assert d["selected_rule"] is None and not d["treatment_valid"]


def test_SC7_no_fuzzy_repair():
    # an out-of-range index is NOT clamped/mod'd/repaired to a valid rule
    d = _d("D-L", _rec(len(RD.eligible_rules(READ_CTX, RESP))), retrieval_invoked=False)
    assert d["selected_rule"] is None and d["validation_status"] == "REJECT_INDEX_RANGE"


def test_SC8_dl_retrieval_count_zero():
    d = _d("D-L", _rec(0), retrieval_invoked=False)
    assert d["retrieval_invoked"] is False and d["retrieval_required"] is False and d["retrieval_result_count"] == 0


def test_SC9_dlr_retrieval_required_and_failed_is_fail_closed():
    ok = _d("D-LR", _rec(0), retrieved=[{"knowledge_family": "K1"}], retrieval_invoked=True)
    assert ok["treatment_valid"]
    bad = _d("D-LR", _rec(0), retrieved=[], retrieval_invoked=True, retrieval_error="retriever_unavailable")
    assert not bad["treatment_valid"] and bad["validation_status"] == "REJECT_RETRIEVAL_REQUIRED"


def test_SC10_retrieval_does_not_modify_eligible_choices():
    for c in CASES:
        assert RD.eligible_rules(c["ctx"], RESP) == c["eligible_rules"]


def test_SC11_retrieved_rule_outside_eligible_not_executable():
    # in a read ctx, NETWORK_UNAVAILABLE is not eligible and has no index -> unreachable even if "recommended"
    elig = RD.eligible_rules(READ_CTX, RESP)
    assert "NETWORK_UNAVAILABLE_NO_STATE_CHANGE" not in elig
    d = _d("D-LR", _rec(len(elig) + 5), retrieved=[{"knowledge_family": "K5"}], retrieval_invoked=True)
    assert not d["treatment_valid"]


def test_SC12_progression_engine_remains_authoritative():
    d = _d("D-L", _rec(0), retrieval_invoked=False)
    assert d["progression_check_applied"] is False and d["mutates_progression"] is False


def test_SC13_backend_security_unchanged():
    d = _d("D-L", _rec(0), retrieval_invoked=False)
    assert d["mutates_backend_security"] is False


def test_SC14_leakage_rejected():
    d = _d("D-L", _rec(0, note="ground_truth_role=HD1"), retrieval_invoked=False)
    assert not d["treatment_valid"] and d["validation_status"] == "REJECT_FORBIDDEN"


def test_SC15_same_structured_contract_both_conditions():
    dl = _d("D-L", _rec(0), retrieval_invoked=False)
    dlr = _d("D-LR", _rec(0), retrieved=[{"knowledge_family": "K1"}], retrieval_invoked=True)
    assert dl["decision_contract"] == dlr["decision_contract"] == "choice_index"


def test_SC16_historical_n2_semantics_unchanged():
    corpus = DR.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
    rec = {"proposal": {"schema_version": "1.0", "proposal_id": "x", "response_rule_id": "ARTIFACT_LIST_STABLE",
                        "supporting_entry_ids": [], "reason_codes": [], "constraint_acknowledgements": [],
                        "fallback_recommended": False}, "raw_output": "{}", "error": None}
    ctx = {"action_type": "list_artifacts", "surface_id": "artifact_service", "current_deception_phase": "UNVISITED",
           "focus_artifact_state": "NONE", "focus_value_class": "none", "network_observation_class": "NOMINAL",
           "interaction_context": "NORMAL", "action_supported": True}
    d = VAL.validate_and_decide(rec, ctx, RESP, corpus, [], set(), SEL.select, schema=None)
    assert d["fallback_used"] is True                          # historical grounding still enforced
    assert HIST["model_tag"] == "qwen2.5:7b"


def test_SC17_original_r1a_free_string_contract_reproducible():
    assert R1A["config_version"] == "r1a-lightweight-rich-decision-1.0"
    assert R1A["template"]["template_version"] == "r1a-prompt-1.0"
    assert R1A["policy"]["model_tag"] == "qwen2.5:0.5b"
    assert (REPO / "dvd/runtime/r1a_rich_decision.py").exists()


def test_SC18_r1a1_config_unchanged_except_interface_and_prompt():
    assert R1A1["policy"]["model_tag"] == R1A["policy"]["model_tag"] == "qwen2.5:0.5b"     # no model swap
    assert R1A1["policy"]["options"]["temperature"] == 0 and R1A1["policy"]["options"]["seed"] == 7
    assert R1A1["config_version"] == "r1a1-structured-choice-1.0"
    assert R1A1["template"]["template_version"] == "r1a1-choice-prompt-1.0"
    assert R1A1["revision_of"] == R1A["config_version"]
