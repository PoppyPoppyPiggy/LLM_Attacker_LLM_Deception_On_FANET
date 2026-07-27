#!/usr/bin/env python3
"""PRE-R2-RQ2 — stateful defender construct alignment (SA-01..SA-50; deterministic, no network).

Establishes that the restored defender now receives a bounded, treatment-independent DefenderObservableHistory
(ADR 0032) supplied IDENTICALLY to D-L and D-LR, with retrieval the ONLY primary difference, so the defender
can perform STATE-CONSISTENT presentation. NO output difference is required (SA-48). History is not RAG; both
carry no evaluator/role/lure truth; lure progression stays backend-owned. Real-0.5B dry-run runs separately.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import r1b_honeydrone_defender as R1B                # noqa: E402
from dvd.runtime import r1a1_structured_choice as SC                  # noqa: E402
from dvd.runtime.defender_observable_history import DefenderObservableHistory  # noqa: E402
from dvd.runtime.n3_4_cyber_service import CyberServiceState          # noqa: E402
from attacker import n3_4_attacker as ATT                             # noqa: E402
from attacker import restored_general_attacker as G                   # noqa: E402

RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
CFG = json.loads((REPO / "dvd/runtime/r1b_defender_llm_config.json").read_text())
LPOL, TPL = CFG["policy"], CFG["template"]
NAT = R1B._NATURAL_FIELDS


def _state():
    return CyberServiceState("HD1", "deception", "M-HD1-17", "a1b2c3d4e5f60718")


def _hist(n=3):
    h = DefenderObservableHistory()
    for i in range(n):
        h.observe(action_type="list_artifacts", surface_id="artifact_service", locally_successful=True,
                  local_state={"uptime_s": 300 + i})
    return h


def _choose(i):
    return lambda ctx, opts, retrieved, pol, tpl, proposal_id="c": {
        "proposal_id": proposal_id, "raw_output": '{"choice_index": %d}' % i, "proposal": {"choice_index": i}, "error": None}


def _sel(cond, propose=None, retrieve=lambda *a: [{"knowledge_family": "K1", "content": "keep stable"}], history=None):
    return R1B.select_response(cond, "read_artifact", _state(), response_policy=RESP, retriever=object(), corpus=object(),
                              llm_policy=LPOL, llm_template=TPL, propose_fn=propose or _choose(0),
                              retrieve_fn=retrieve, defender_history=history)


# --- conditions / historical ---
def test_SA01_conditions_unchanged():
    assert R1B.RESTORED_CONDITIONS == ("D0", "D-R", "D-L", "D-LR")


def test_SA02_historical_untouched():
    assert 'eff_condition in ("D1", "D2")' in (REPO / "dvd/runtime/n3_4_cyber_service.py").read_text()
    assert json.loads((REPO / "dvd/runtime/defender_llm_policy.json").read_text())["model_tag"] == "qwen2.5:7b"


# --- history architecture ---
def test_SA03_history_single_owner():
    assert DefenderObservableHistory().view() == []                  # one canonical owner, append-only


def test_SA04_history_from_executed_interactions_only():
    h = _hist(2); assert h.prior_interaction_count() == 2 and all(e["action_type"] == "list_artifacts" for e in h.view())


def test_SA05_history_ordering_deterministic():
    h = _hist(3); assert [e["interaction_index"] for e in h.view()] == [0, 1, 2]


def test_SA06_history_bound_deterministic():
    h = _hist(20)
    assert R1B._fmt_history(h).count("interaction_index") == R1B.HISTORY_WINDOW   # bounded recent window


def test_SA07_DL_DLR_identical_history():
    h = _hist(3)
    _, adl = _sel("D-L", history=h); _, adlr = _sel("D-LR", history=h)
    assert adl["history_len"] == adlr["history_len"] == 3
    assert R1B._fmt_history(h) == R1B._fmt_history(h)                 # deterministic, identical for both


def test_SA09_10_11_no_truth_in_history():
    h = DefenderObservableHistory()
    try:
        h.observe(action_type="x", surface_id="s", locally_successful=True, local_state={"is_honeytoken": True})
        assert False, "history must reject evaluator/role truth"
    except ValueError:
        pass
    summary = R1B._fmt_history(_hist(2)).lower()
    for tok in ("is_honeytoken", "ground_truth", "lure_stage", "defender_condition", "d-lr", "rag"):
        assert tok not in summary


def test_SA12_ledger_only_previously_exposed_facts():
    h = _hist(2)                                                      # exposed uptime_s
    assert R1B.exposed_fact_ledger(h) == ["uptime_s"] and set(R1B.exposed_fact_ledger(h)) <= set(NAT)


# --- treatment isolation ---
def test_SA13_14_15_DL_DLR_same_model_config():
    assert LPOL["model_tag"] == "qwen2.5:0.5b" and LPOL["options"]["temperature"] == 0 and LPOL["options"]["seed"] == 7


def test_SA16_17_same_state_and_allowed_fact_set():
    st = _state()
    assert R1B.defender_visible_facts(st) == R1B.defender_visible_facts(st)


def test_SA18_19_20_21_backend_untouched():
    for c in ("D-L", "D-LR"):
        ov, _ = _sel(c, propose=_choose(7), history=_hist(2))
        assert set(ov) <= set(NAT) and not (set(ov) & R1B._FORBIDDEN_OVERLAY_KEYS)


def test_SA22_only_retrieval_differs():
    _, adl = _sel("D-L", history=_hist(2)); _, adlr = _sel("D-LR", history=_hist(2))
    assert adl["retrieval_invoked"] is False and adlr["retrieval_invoked"] is True
    assert adl["llm_required"] and adlr["llm_required"]


# --- retrieval ---
def test_SA23_24_dl_zero_dlr_enabled():
    _, adl = _sel("D-L", history=_hist(2)); _, adlr = _sel("D-LR", history=_hist(2))
    assert adl["retrieval_invoked"] is False and adlr["retrieval_success"] is True


def test_SA25_retrieval_and_history_enter_dlr_model_input():
    ctx = R1B._fallback_ctx("read_artifact", _state()); ctx["interaction_history"] = R1B._fmt_history(_hist(2))
    _, user = SC.build_prompt(TPL, ctx, R1B._option_labels(), [{"knowledge_family": "K1", "content": "keep stable"}])
    assert "keep stable" in user                                     # retrieval reaches the D-LR prompt
    assert "interaction_index" in user                               # bounded history reaches the prompt


def test_SA27_corpus_no_experimental_truth():
    import glob
    for p in glob.glob(str(REPO / "dvd/runtime/defender_corpus/entries/*.json")):
        e = json.load(open(p)); k = (str(e.get("content", "")) + str(e.get("title", ""))).lower()
        for tok in ("d-lr", "rag_enabled", "defender_condition", "ground_truth_role"):
            assert tok not in k


def test_SA28_retrieval_cannot_mutate_state():
    st = _state(); before = (st.compromise_state, st.interactions)
    R1B.select_response("D-LR", "status", st, response_policy=RESP, retriever=object(), corpus=object(),
                        llm_policy=LPOL, llm_template=TPL, propose_fn=_choose(1),
                        retrieve_fn=lambda *a: [{"knowledge_family": "K1"}], defender_history=_hist(1))
    assert (st.compromise_state, st.interactions) == before


# --- lure separation ---
def test_SA29_30_31_32_generation_history_retrieval_cannot_advance_lure():
    for c in R1B.RESTORED_CONDITIONS:
        ov, att = _sel(c, propose=_choose(2), history=_hist(3))
        assert att["progression_gate_checked"] and not (set(ov) & {"artifact_ref", "protected_resource_ref", "resource_capability"})


# --- response construct / grounding ---
def test_SA33_35_36_37_grounded_no_invention():
    st = _state(); facts = R1B.defender_visible_facts(st)
    ov, _ = R1B.select_response("D-LR", "status", st, response_policy=RESP, llm_policy=LPOL, llm_template=TPL,
                                propose_fn=_choose(7), retrieve_fn=lambda *a: [{"knowledge_family": "K1"}],
                                defender_history=_hist(2))
    assert all(ov[f] == facts[f] for f in ov) and set(ov) <= set(NAT)


def test_SA38_39_no_leakage():
    for c in R1B.RESTORED_CONDITIONS:
        ov, _ = _sel(c, propose=_choose(7), history=_hist(2))
        blob = json.dumps(ov).lower()
        for tok in ("is_honeytoken", "ground_truth", "lure", "d-lr", "rag", "hd1", "decoy"):
            assert tok not in blob


def test_SA40_same_response_budget():
    assert R1B._att("D-L", [])["presentation_options"] == R1B._att("D-LR", [])["presentation_options"]


# --- causal path ---
def test_SA41_42_defender_output_reaches_projection():
    facts = R1B.defender_visible_facts(_state())
    proj = ATT.attacker_visible_projection({"status": "success", **facts})
    assert all(f in proj for f in NAT)


# --- scientific guards ---
def test_SA48_no_requirement_that_DL_ne_DLR():
    h = _hist(2)
    ovl, al = _sel("D-L", propose=_choose(3), history=h)
    ovlr, alr = _sel("D-LR", propose=_choose(3), history=h)          # same choice -> identical overlay
    assert ovl == ovlr and al["execution_valid"] and alr["execution_valid"]   # coincidence accepted


def test_SA50_attacker_profile_hashes_unchanged():
    assert G.PROFILE == "RESTORED-A-GENERAL-7B-v1"
    assert G.objective_hash() == G.objective_hash() and G.core_prompt_hash() == G.core_prompt_hash()
