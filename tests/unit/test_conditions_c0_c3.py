"""C0-C3 on the canonical defender — the conditions differ in WHO CHOOSES, nothing else.

`docs/RESEARCH_CONTRACT.md` §4 fixes the comparison: all four share the same FANET, attacker,
target interface, event schema, catalogue, ground truth, episode clock and restoration. If a
condition also validated differently, or reached the wire by a different route, the comparison
would not isolate the thing it claims to isolate.

The sharpest of these is C1. It is a CONTROL, not a rescue: nothing in C2 or C3 may fall back
to it when an inference fails, because a rule table that catches failed model turns would make
C2/C3 partly C1.
"""
from __future__ import annotations

import inspect
import io
import json
import pathlib
import sys
import tokenize

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from honeydrone import conditions                            # noqa: E402
from honeydrone.defender import catalog                      # noqa: E402
from honeydrone.defender import contract as base             # noqa: E402
from honeydrone.defender import policy as pp                 # noqa: E402
from honeydrone.defender import state                        # noqa: E402

CORPUS = str(ROOT / "config/defender/engage")
ALL = ("C0", "C1", "C2", "C3")


class FakeRag:
    def __init__(self):
        self.queries = []
        self.per_goal = {
            "expose": [{"doc_id": "EXP-RECON", "text": "reconnaissance cues", "score": 3.0}],
            "affect": [{"doc_id": "AFF-DIRECT-1", "text": "relay framing", "score": 2.0}],
            "elicit": [{"doc_id": "ELI-REASSURE-1", "text": "normal operation", "score": 1.0}]}

    def retrieve(self, goal, query):
        self.queries.append((goal, query))
        return [dict(h, corpus=goal) for h in self.per_goal.get(goal, [])]


def plane(tmp_path, condition, *, rag=None):
    p = pp.PolicyPlane(condition, "hd1",
                       corpus_dir=CORPUS if condition in pp.RAG_CONDITIONS else "",
                       seed=20260814, snapshot_path=tmp_path / "policy_snapshot.json",
                       identity_seed=20260810, interval_s=0.01)
    if p.uses_rag:
        p.rag = rag or FakeRag()
    return p


def feed(p, *types_):
    for t in types_:
        p.observe({"kind": "attacker_msg", "type": t}, None)


def answer(monkeypatch, payload):
    seen = {}

    def fake(base_url, model, prompt, *, system="", fmt=None, options=None, timeout=None):
        seen.update({"prompt": prompt, "system": system, "fmt": fmt, "options": options})
        return {"text": payload if isinstance(payload, str) else json.dumps(payload),
                "duration_ms": 5.0}

    monkeypatch.setattr(pp.llm, "generate_exact", fake)
    monkeypatch.setattr(pp.llm, "require_base_url", lambda role: "http://fake:11434")
    monkeypatch.setattr(pp.llm, "model", lambda role: "qwen2.5:7b")
    return seen


def expose(**over):
    d = {"decision": "expose", "asset_id": "breadcrumb-fence-strict",
         "evidence_event_ids": ["itc-0003"], "rag_evidence_ids": ["expose#EXP-RECON"],
         "decision_basis": "a configuration read happened"}
    d.update(over)
    return d


RECON = ("HEARTBEAT", "MISSION_REQUEST_LIST", "PARAM_REQUEST_READ")


# ------------------------------------------------------------------ 1. the condition table
def test_1_all_four_conditions_construct():
    for c in ALL:
        p = pp.PolicyPlane(c, "hd1", corpus_dir=CORPUS)
        assert p.condition == c


def test_1b_who_chooses_matches_the_contract_table():
    table = {"C0": (False, False), "C1": (False, False),
             "C2": (True, False), "C3": (True, True)}
    for c, (model, rag) in table.items():
        p = pp.PolicyPlane(c, "hd1", corpus_dir=CORPUS)
        assert (p.uses_model, p.uses_rag) == (model, rag), c


def test_1c_the_plane_and_conditions_py_cannot_disagree():
    """Two sources for 'does this condition use the model' is one too many; the plane refuses
    to start if they diverge."""
    for c in ALL:
        p = pp.PolicyPlane(c, "hd1", corpus_dir=CORPUS)
        assert p.uses_model == conditions.defender_llm_enabled(c)
        assert p.uses_rag == conditions.rag_enabled(c)


def test_1d_conditions_are_exactly_c0_to_c3():
    assert conditions.CONDITIONS == ALL
    assert pp.MODEL_CONDITIONS == ("C2", "C3")
    assert pp.RAG_CONDITIONS == ("C3",)


# ------------------------------------------------------------------------------ 2. C0
def test_2_c0_prepares_nothing_and_writes_nothing(tmp_path, monkeypatch):
    p = plane(tmp_path, "C0")
    assert p.prepare() is None
    feed(p, *RECON)
    p.run()                                   # returns immediately for C0
    assert p.decisions == []
    assert p.activations == 0
    assert not (tmp_path / "policy_snapshot.json").exists()


def test_2b_c0_never_calls_the_model(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(pp.llm, "generate_exact",
                        lambda *a, **k: called.append(1) or {"text": "{}", "duration_ms": 1})
    p = plane(tmp_path, "C0")
    feed(p, *RECON)
    p.run()
    assert called == []


# ------------------------------------------------------------------------------ 3. C1
def test_3_c1_exposes_a_fixed_asset_without_a_model(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(pp.llm, "generate_exact",
                        lambda *a, **k: called.append(1) or {"text": "{}", "duration_ms": 1})
    p = plane(tmp_path, "C1")
    p.prepare()
    feed(p, *RECON)
    p._turn()
    rec = p.decisions[-1]
    assert called == [], "C1 called the model"
    assert rec["source"] == "fixed_policy"
    assert rec["result"]["asset_id"] == pp.C1_FIXED_ASSET["parameter_observed"]
    assert rec["result"]["accepted"] is True
    assert rec["snapshot"] is not None


def test_3b_c1_uses_no_retrieval(tmp_path):
    p = plane(tmp_path, "C1")
    assert p.rag is None
    p.prepare(); feed(p, *RECON); p._turn()
    rec = p.decisions[-1]
    assert rec["retrieved"] == [] and rec["query"] is None
    assert rec["result"]["cited_rag_evidence_ids"] == []


def test_3c_c1_reaches_the_wire_through_the_same_catalogue(tmp_path):
    p = plane(tmp_path, "C1")
    p.prepare(); feed(p, *RECON); p._turn()
    snap = json.loads((tmp_path / "policy_snapshot.json").read_text())
    rec = p.decisions[-1]
    assert snap["effects"] == catalog.effects(rec["applied"]["policy"], catalog.load())
    assert snap["breadcrumb_id"] == pp.C1_FIXED_ASSET["parameter_observed"]


def test_3d_every_c1_asset_id_exists_in_the_catalogue():
    known = {a["asset_id"] for a in base.selectable_assets(catalog.load())}
    for istate, asset in pp.C1_FIXED_ASSET.items():
        assert istate in catalog.STAGE_ORDER, istate
        assert asset is None or asset in known, f"{istate} -> {asset}"


def test_3e_c1_holds_where_no_asset_is_declared(tmp_path):
    p = plane(tmp_path, "C1")
    p.prepare()
    feed(p, "HEARTBEAT")                       # stays at `initial`, which declares None
    p._turn()
    rec = p.decisions[-1]
    assert rec["interaction_state"] == "initial"
    assert rec["result"]["decision"] == "hold"
    assert rec["snapshot"] is None


# ------------------------------------------------------------------------------ 4. C2
def test_4_c2_calls_the_model_with_an_empty_retrieval_result(tmp_path, monkeypatch):
    seen = answer(monkeypatch, expose(rag_evidence_ids=[]))
    p = plane(tmp_path, "C2")
    p.prepare(); feed(p, *RECON); p._turn()
    rec = p.decisions[-1]
    assert p.rag is None
    assert rec["retrieved"] == []
    assert json.loads(seen["prompt"])["retrieved_guidance"] == []
    assert rec["result"]["accepted"] is True, rec["result"]["reasons"]
    assert rec["snapshot"] is not None


def test_4b_c2_does_not_fail_closed_on_the_absence_of_retrieval(tmp_path, monkeypatch):
    """`RETRIEVAL_RETURNED_NOTHING` is a C3 failure. In C2 it is the condition."""
    answer(monkeypatch, expose(rag_evidence_ids=[]))
    p = plane(tmp_path, "C2")
    p.prepare(); feed(p, *RECON); p._turn()
    assert base.R_RAG_EMPTY not in p.decisions[-1]["result"]["reasons"]
    assert base.R_RAG_NONE not in p.decisions[-1]["result"]["reasons"]


def test_4c_c2_still_refuses_a_citation_it_was_never_shown(tmp_path, monkeypatch):
    answer(monkeypatch, expose(rag_evidence_ids=["expose#EXP-RECON"]))
    p = plane(tmp_path, "C2")
    p.prepare(); feed(p, *RECON); p._turn()
    r = p.decisions[-1]["result"]
    assert r["accepted"] is False
    assert any(base.R_RAG_UNKNOWN in x for x in r["reasons"])
    assert not (tmp_path / "policy_snapshot.json").read_text().count("fence-strict")


def test_4d_c2_and_c3_share_every_other_rule(tmp_path, monkeypatch):
    """Unknown asset, unknown event, prerequisite, duplicate, identity — identical in both."""
    for cond in ("C2", "C3"):
        answer(monkeypatch, expose(asset_id="breadcrumb-not-real"))
        p = plane(tmp_path / cond, cond)
        (tmp_path / cond).mkdir(exist_ok=True)
        p.prepare(); feed(p, *RECON); p._turn()
        r = p.decisions[-1]["result"]
        assert r["accepted"] is False, cond
        assert any(base.R_ASSET_UNKNOWN in x for x in r["reasons"]), cond


# ------------------------------------------------------------------------------ 5. C3
def test_5_c3_retrieves_and_requires_support(tmp_path, monkeypatch):
    answer(monkeypatch, expose())
    p = plane(tmp_path, "C3")
    p.prepare(); feed(p, *RECON); p._turn()
    rec = p.decisions[-1]
    assert p.rag.queries, "C3 did not retrieve"
    assert rec["result"]["accepted"] is True, rec["result"]["reasons"]
    assert rec["result"]["cited_rag_evidence_ids"] == ["expose#EXP-RECON"]


def test_5b_c3_refuses_an_exposure_with_no_engage_evidence(tmp_path, monkeypatch):
    answer(monkeypatch, expose(rag_evidence_ids=[]))
    p = plane(tmp_path, "C3")
    p.prepare(); feed(p, *RECON); p._turn()
    r = p.decisions[-1]["result"]
    assert r["accepted"] is False
    assert base.R_RAG_NONE in r["reasons"]


# --------------------------------------------------- 6. C1 is a control, never a fallback
def test_6_a_failed_model_turn_never_falls_back_to_the_fixed_policy(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise TimeoutError("qwen did not answer")

    monkeypatch.setattr(pp.llm, "generate_exact", boom)
    monkeypatch.setattr(pp.llm, "require_base_url", lambda role: "http://fake:11434")
    monkeypatch.setattr(pp.llm, "model", lambda role: "qwen2.5:7b")
    p = plane(tmp_path, "C3")
    prepared = p.prepare()
    feed(p, *RECON)
    p._turn()
    rec = p.decisions[-1]
    assert base.R_TIMEOUT in rec["result"]["reasons"]
    assert rec["snapshot"] is None
    assert rec.get("source") != "fixed_policy"
    # the wire still carries the PREPARED baseline, not a C1 asset
    snap = json.loads((tmp_path / "policy_snapshot.json").read_text())
    assert snap["policy_id"] == prepared["policy_id"]
    assert snap["breadcrumb_id"] == "breadcrumb-none"


def test_6b_the_fixed_policy_is_only_reachable_from_c1():
    """`_fixed_turn` must be called on exactly one branch, guarded by `uses_model`."""
    src = inspect.getsource(pp.PolicyPlane._turn)
    assert "self._fixed_turn(" in src
    assert src.index("if self.uses_model:") < src.index("self._fixed_turn(")
    assert src.count("_fixed_turn(") == 1


def test_6c_no_decision_table_fallback_survives_anywhere_in_the_policy():
    src = pathlib.Path(pp.__file__).read_text()
    code = " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
                    if t.type not in (tokenize.COMMENT, tokenize.STRING))
    for retired in ("deterministic", "STAGE_QUERIES", "reference_attack_stage",
                    "unsupported_claims", "POLICY_SCHEMA"):
        assert retired not in code, f"{retired} survived into policy.py"


# --------------------------------------------------------- 7. what all four hold in common
@pytest.mark.parametrize("cond", ["C1", "C2", "C3"])
def test_7_every_exposing_condition_uses_the_same_catalogue_and_writer(tmp_path, monkeypatch,
                                                                      cond):
    # C2 is shown no guidance, so a correct C2 answer cites none. Anything else would be
    # refused for citing what it was never shown — which `test_4c` covers on purpose.
    answer(monkeypatch, expose(rag_evidence_ids=[]) if cond == "C2" else expose())
    d = tmp_path / cond
    d.mkdir()
    p = pp.PolicyPlane(cond, "hd1", corpus_dir=CORPUS if cond == "C3" else "",
                       snapshot_path=d / "policy_snapshot.json",
                       identity_seed=20260810, interval_s=0.01)
    if p.uses_rag:
        p.rag = FakeRag()
    p.prepare(); feed(p, *RECON); p._turn()
    rec = p.decisions[-1]
    assert rec["snapshot"] is not None, f"{cond} did not expose: {rec['result']['reasons']}"
    snap = json.loads((d / "policy_snapshot.json").read_text())
    assert snap["effects"] == catalog.effects(rec["applied"]["policy"], catalog.load())
    assert snap["condition"] == cond


@pytest.mark.parametrize("cond", ["C0", "C1", "C2", "C3"])
def test_7b_the_interaction_state_reducer_is_the_same_in_every_condition(tmp_path, cond):
    p = plane(tmp_path, cond)
    feed(p, *RECON)
    assert p.interaction_state() == state.exposure_state(p.trace()) == "parameter_observed"


@pytest.mark.parametrize("cond", ["C1", "C2", "C3"])
def test_7c_the_prepared_identity_is_the_same_across_conditions(tmp_path, cond):
    d = tmp_path / cond
    d.mkdir()
    p = pp.PolicyPlane(cond, "hd1", corpus_dir=CORPUS if cond == "C3" else "",
                       snapshot_path=d / "policy_snapshot.json", identity_seed=20260810)
    prepared = p.prepare()
    assert prepared["persona_id"] == "persona-relay-node"
    assert prepared["decoy_mission_id"] == "mission-survey-bravo"
    assert prepared["breadcrumb_id"] == "breadcrumb-none"
