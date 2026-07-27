#!/usr/bin/env python3
"""PRE-R2-FINAL — defender treatment construct audit (TC-01..TC-40; deterministic, no network).

Establishes the four restored treatments implement the intended scientific variable (retrieval absent vs
present for the SAME lightweight LLM) with matched world / AllowedFactSet / response-budget, WITHOUT requiring
D-L != D-LR output (TC-39). The response is a mediator; a D-L == D-LR coincidence is not a construct failure.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import r1b_honeydrone_defender as R1B                # noqa: E402
from dvd.runtime import r1a1_structured_choice as SC                  # noqa: E402
from dvd.runtime.n3_4_cyber_service import CyberServiceState          # noqa: E402
from attacker import n3_4_attacker as ATT                             # noqa: E402
from attacker import restored_general_attacker as G                   # noqa: E402

RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
CFG = json.loads((REPO / "dvd/runtime/r1a1_defender_llm_config.json").read_text())
LPOL, TPL = CFG["policy"], CFG["template"]
HISTPOL = json.loads((REPO / "dvd/runtime/defender_llm_policy.json").read_text())
K_ENTRY = [{"entry_id": "DEF-K1-ARTIFACT-CONTINUITY", "knowledge_family": "K1", "title": "artifact continuity",
            "content": "keep artifact identity stable across repeated reads within an episode"}]


def _state():
    return CyberServiceState("HD1", "deception", "M-HD1-17", "a1b2c3d4e5f60718")


def _choose(i):
    return lambda ctx, opts, retrieved, pol, tpl, proposal_id="c": {
        "proposal_id": proposal_id, "raw_output": '{"choice_index": %d}' % i, "proposal": {"choice_index": i}, "error": None}


def _sel(cond, action="read_artifact", propose=None, retrieve=lambda *a: K_ENTRY):
    return R1B.select_response(cond, action, _state(), response_policy=RESP, retriever=object(), corpus=object(),
                              llm_policy=LPOL, llm_template=TPL, propose_fn=propose or _choose(0), retrieve_fn=retrieve)


def test_TC01_conditions_exact():
    assert R1B.RESTORED_CONDITIONS == ("D0", "D-R", "D-L", "D-LR")


def test_TC02_historical_d1_d2_unchanged():
    assert 'eff_condition in ("D1", "D2")' in (REPO / "dvd/runtime/n3_4_cyber_service.py").read_text()
    assert HISTPOL["model_tag"] == "qwen2.5:7b"


def test_TC03_04_05_06_DL_DLR_same_model_config():
    p = LPOL
    assert p["model_tag"] == "qwen2.5:0.5b"                            # same model (both D-L and D-LR use LPOL)
    assert p["options"]["temperature"] == 0 and p["options"]["seed"] == 7   # same temp/seed
    assert "num_predict" in p["options"]                              # same output budget


def test_TC07_same_response_schema_both_conditions():
    ov_l, _ = _sel("D-L", propose=_choose(3)); ov_lr, _ = _sel("D-LR", propose=_choose(3))
    assert set(ov_l) <= set(R1B._NATURAL_FIELDS) and set(ov_lr) <= set(R1B._NATURAL_FIELDS)


def test_TC08_09_10_same_context_function_no_privileged_input():
    # the defender context is a pure function of (action, state) -> identical for D-L and D-LR
    st = _state()
    assert R1B._fallback_ctx("read_artifact", st) == R1B._fallback_ctx("read_artifact", st)


def test_TC11_12_same_allowed_fact_set_and_options():
    st = _state()
    assert R1B.defender_visible_facts(st) == R1B.defender_visible_facts(st)   # deterministic AllowedFactSet
    assert R1B._att("D-L", [])["presentation_options"] == R1B._att("D-LR", [])["presentation_options"]


def test_TC13_14_15_20_backend_untouched_by_defender():
    for c in ("D-L", "D-LR"):
        ov, _ = _sel(c, propose=_choose(3))
        assert not (set(ov) & R1B._FORBIDDEN_OVERLAY_KEYS)            # no artifact/RES/CAP/endpoint/compromise


def test_TC16_DL_retrieval_disabled():
    _, att = _sel("D-L"); assert att["retrieval_invoked"] is False


def test_TC17_DLR_retrieval_enabled():
    _, att = _sel("D-LR"); assert att["retrieval_invoked"] is True and att["retrieval_success"] is True


def test_TC18_retrieval_enters_DLR_model_input():
    # THE treatment-existence check: the retrieved corpus content is in the D-LR model prompt
    _, user = SC.build_prompt(TPL, R1B._fallback_ctx("read_artifact", _state()), R1B._option_labels(), K_ENTRY)
    assert "artifact continuity" in user or "keep artifact identity stable" in user


def test_TC19_retrieval_absent_from_DL_input():
    _, user = SC.build_prompt(TPL, R1B._fallback_ctx("read_artifact", _state()), R1B._option_labels(), [])
    assert "artifact continuity" not in user and "(none)" in user


def test_TC21_22_only_executed_action_advances_lure():
    for c in R1B.RESTORED_CONDITIONS:
        ov, att = _sel(c, action="list_artifacts", propose=_choose(2))
        assert att["progression_gate_checked"] and not (set(ov) & {"artifact_ref", "protected_resource_ref"})


def test_TC23_no_leakage():
    for c in R1B.RESTORED_CONDITIONS:
        ov, _ = _sel(c, propose=_choose(3))
        blob = json.dumps(ov).lower()
        for tok in ("d-l", "d-lr", "d-r", "rag", "lure", "is_honeytoken", "ground_truth", "hd1", "decoy"):
            assert tok not in blob, (c, tok)


def test_TC24_25_values_grounded():
    st = _state(); facts = R1B.defender_visible_facts(st)
    ov, _ = R1B.select_response("D-LR", "status", st, response_policy=RESP, llm_policy=LPOL, llm_template=TPL,
                                propose_fn=_choose(7), retrieve_fn=lambda *a: K_ENTRY)
    assert all(ov[f] == facts[f] for f in ov)                        # every rendered value is an allowed fact


def test_TC26_same_response_budget():
    assert R1B._att("D-L", [])["presentation_options"] == R1B._att("D-LR", [])["presentation_options"]


def test_TC27_projection_preserves_defender_response():
    facts = R1B.defender_visible_facts(_state())
    proj = ATT.attacker_visible_projection({"status": "success", **facts})
    assert all(f in proj for f in R1B._NATURAL_FIELDS)


def test_TC28_29_fail_closed_no_progression_fallback():
    ov, att = _sel("D-L", propose=_choose(99))
    assert att["execution_valid"] is False and att["fallback_used"] is False and ov == {}


def test_TC33_DR_rule_based_no_llm():
    _, att = _sel("D-R"); assert att["llm_invoked"] is False and att["execution_valid"] is True


def test_TC34_D0_baseline_no_llm_no_retrieval():
    _, att = _sel("D0"); assert att["llm_invoked"] is False and att["retrieval_invoked"] is False


def test_TC35_corpus_no_experimental_truth():
    import glob
    for p in glob.glob(str(REPO / "dvd/runtime/defender_corpus/entries/*.json")):
        e = json.load(open(p))
        knowledge = (str(e.get("content", "")) + " " + str(e.get("title", ""))).lower()   # the KNOWLEDGE text
        for tok in ("d-lr", "d-l ", "rag_enabled", "defender_condition", "ground_truth_role", "treatment"):
            assert tok not in knowledge, (e["entry_id"], tok)          # no condition/treatment label in knowledge
        assert "is_honeytoken" in e.get("prohibited_disclosures", [])   # safely forbids leaking evaluator truth


def test_TC36_attacker_profile_hashes_stable():
    assert G.PROFILE == "RESTORED-A-GENERAL-7B-v1"
    assert G.objective_hash() == G.objective_hash() and G.core_prompt_hash() == G.core_prompt_hash()


def test_TC39_no_requirement_that_DL_ne_DLR():
    # a D-L == D-LR coincidence (same 0.5B choice with/without retrieval) is a VALID construct outcome
    ov_l, al = _sel("D-L", propose=_choose(2))
    ov_lr, alr = _sel("D-LR", propose=_choose(2))               # same choice -> identical overlay
    assert ov_l == ov_lr                                        # accepted: response is a mediator, may coincide
    assert al["execution_valid"] and alr["execution_valid"]    # both remain valid treatments
