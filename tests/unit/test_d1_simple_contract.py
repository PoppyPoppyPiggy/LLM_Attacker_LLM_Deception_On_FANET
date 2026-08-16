"""The simplified D1 live contract, with every boundary injected. §9's twenty-two checks."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from honeydrone.defender import catalog, policy as ds        # noqa: E402
from honeydrone.defender import contract as base             # noqa: E402
from honeydrone.defender import state as dstage              # noqa: E402

CAT = catalog.load()
IDENTITY = {"persona_id": "persona-mission-cache", "decoy_mission_id": "mission-sync-alpha"}


def obs_event(eid, cti, *, accepted=True, reason=None, fields=None, args=None):
    return {"event_id": eid, "event_type": "observation",
            "validator": {"accepted": accepted, **({"reason": reason} if reason else {})},
            "cti_id": cti, "arguments": args or {"target": "10.32.0.23"},
            "observation": {"observation": fields or {}}, "elapsed_s": 1.0}


TRACE = [
    obs_event("obs-0001", "CTI-MAV-01", fields={"message_type": "HEARTBEAT"}),
    obs_event("obs-0003", "CTI-MIS-01", fields={"message_type": "MISSION_COUNT",
                                                "mission_count": 6}),
    obs_event("obs-0005", "CTI-MAV-02", fields={"message_type": "PARAM_VALUE",
                                                "param_id": "FENCE_RADIUS",
                                                "observed_value": 150.0}),
]


class FakeRag:
    def __init__(self, per_goal=None, boom=False):
        self.boom, self.queries = boom, []
        self.per_goal = per_goal if per_goal is not None else {
            "expose": [{"doc_id": "EXP-RECON", "text": "reconnaissance cues", "score": 3.0}],
            "affect": [{"doc_id": "AFF-DIRECT-1", "text": "central relay framing", "score": 2.0}],
            "elicit": [{"doc_id": "ELI-REASSURE-1", "text": "normal operation", "score": 1.0}]}

    def retrieve(self, goal, query):
        if self.boom:
            raise RuntimeError("corpus unreadable")
        self.queries.append((goal, query))
        return [dict(h, corpus=goal) for h in self.per_goal.get(goal, [])]


def model_returning(payload):
    def call(system, prompt):
        call.seen = {"system": system, "prompt": prompt}
        return {"text": payload if isinstance(payload, str) else json.dumps(payload),
                "duration_ms": 9.9}
    call.seen = None
    return call


def good(**over):
    d = {"decision": "expose", "asset_id": "breadcrumb-fence-mission",
         "evidence_event_ids": ["obs-0005"], "rag_evidence_ids": ["expose#EXP-RECON"],
         "decision_basis": "the intruder read a parameter, so mission-shaped configuration "
                           "is the cue to present"}
    d.update(over)
    return d


def run(decision, *, trace=None, rag=None, exposed=(), lkg=None):
    return ds.decide(model_returning(decision), trace=trace or dstage.sanitize_trace(TRACE),
                     rag=rag or FakeRag(), identity=IDENTITY, exposed=exposed,
                     last_known_good=lkg)


# ---- 1. the five-field schema ---------------------------------------------------------------

def test_1_schema_is_five_fields_and_no_stage_field():
    assert set(ds.DECISION_SCHEMA["required"]) == {
        "decision", "asset_id", "evidence_event_ids", "rag_evidence_ids", "decision_basis"}
    for retired in ("attack_stage", "exposure_stage", "reference_stage", "engage_goal",
                    "engage_approach", "rag_query", "confidence"):
        assert retired not in ds.DECISION_SCHEMA["properties"]
    assert ds.DECISION_SCHEMA["properties"]["decision"]["enum"] == ["expose", "hold"]
    r = run(good())
    assert "attack_stage" not in r["result"] and "reference_attack_stage" not in r["result"]


# ---- 2-5. decision / asset combinations -----------------------------------------------------

def test_2_expose_with_a_valid_asset_is_accepted():
    r = run(good())
    assert r["result"]["accepted"] is True, r["result"]["reasons"]
    assert r["applied"]["applied"] is True


def test_3_expose_with_an_unknown_asset_is_refused():
    r = run(good(asset_id="breadcrumb-super-lure"))
    assert r["result"]["accepted"] is False
    assert any(x.startswith(base.R_ASSET_UNKNOWN) for x in r["result"]["reasons"])


def test_4_expose_with_a_null_asset_is_refused():
    r = run(good(asset_id=None))
    assert r["result"]["accepted"] is False
    assert base.R_ASSET_NULL in r["result"]["reasons"]


def test_5_hold_with_a_null_asset_is_accepted_and_places_nothing():
    r = run(good(decision="hold", asset_id=None, rag_evidence_ids=[]))
    assert r["result"]["accepted"] is True, r["result"]["reasons"]
    assert r["applied"]["applied"] is False
    assert r["applied"]["source"] == "empty_exposure"


def test_5b_a_decision_outside_the_enum_is_refused():
    r = run(good(decision="deploy_everything"))
    assert r["result"]["accepted"] is False
    assert any(x.startswith(ds.R_DECISION) for x in r["result"]["reasons"])


# ---- 6-7. attacker event citation ------------------------------------------------------------

def test_6_real_event_ids_are_accepted():
    r = run(good(evidence_event_ids=["obs-0001", "obs-0005"]))
    assert r["result"]["accepted"] is True
    assert r["result"]["cited_event_ids"] == ["obs-0001", "obs-0005"]


def test_7_invented_or_future_event_ids_are_refused():
    for bad in (["obs-9999"], ["obs-0007"]):
        r = run(good(evidence_event_ids=bad))
        assert r["result"]["accepted"] is False
        assert any(x.startswith(base.R_EVENT_UNKNOWN) for x in r["result"]["reasons"])
    r0 = run(good(evidence_event_ids=[]))
    assert base.R_EVENT_NONE in r0["result"]["reasons"]


# ---- 8-10. RAG citation ------------------------------------------------------------------------

def test_8_real_rag_ids_are_accepted_and_bucketed_as_supporting():
    r = run(good())
    assert r["result"]["citation_buckets"]["supporting"] == ["expose#EXP-RECON"]
    assert re.fullmatch("[0-9a-f]{64}", r["result"]["cited_rag"][0]["content_sha256"])


def test_9_invented_rag_ids_are_refused():
    r = run(good(rag_evidence_ids=["expose#EXP-NOPE"]))
    assert r["result"]["accepted"] is False
    assert any(x.startswith(base.R_RAG_UNKNOWN) for x in r["result"]["reasons"])


def test_10_a_rag_id_absent_from_the_model_input_is_refused():
    hits = [{"rag_evidence_id": "expose#EXP-RECON", "engage_goal": "Expose",
             "engage_approach": None, "content_sha256": "0" * 64, "score": 1.0, "text": "t"}]
    res = ds.validate(good(), trace=dstage.sanitize_trace(TRACE), hits=hits, model_input="{}",
                      interaction_state="parameter_observed", identity=IDENTITY)
    assert res["accepted"] is False
    assert any(x.startswith(base.R_RAG_NOT_SHOWN) for x in res["reasons"])


def test_10b_an_exposure_needs_at_least_one_supporting_citation():
    r = run(good(rag_evidence_ids=[]))
    assert base.R_RAG_NONE in r["result"]["reasons"]
    # a mission asset cited only from Affect is retrieved-but-not-supporting
    r2 = run(good(asset_id="mission-sync-alpha", rag_evidence_ids=["affect#AFF-DIRECT-1"]))
    assert base.R_RAG_NO_SUPPORT in r2["result"]["reasons"]
    assert r2["result"]["citation_buckets"]["retrieved_but_not_supporting"] == [
        "affect#AFF-DIRECT-1"]


# ---- 11-13. interaction state, duplicates, contradiction ----------------------------------------

def test_11_interaction_state_gates_the_prerequisite():
    early = dstage.sanitize_trace([TRACE[0]])
    r = run(good(evidence_event_ids=["obs-0001"]), trace=early)
    assert r["interaction_state"] == "initial"
    assert any(x.startswith(base.R_ASSET_STAGE) for x in r["result"]["reasons"])
    # and it comes from the events, not from the model
    assert r["interaction_state"] == dstage.exposure_state(early)


def test_11b_interaction_state_is_shown_as_context():
    r = run(good())
    body = json.loads(r["model_input"])
    assert body["interaction_state"] == "parameter_observed"
    assert "reference_attack_stage" not in body and "attack_stage" not in body


def test_12_an_already_exposed_asset_is_refused():
    r = run(good(), exposed=["breadcrumb-fence-mission"])
    assert base.R_ASSET_CONSUMED in r["result"]["reasons"]


def test_13_an_asset_contradicting_the_episode_identity_is_refused():
    r = run(good(asset_id="persona-relay-node"))
    assert any(x.startswith(base.R_ASSET_IDENTITY) for x in r["result"]["reasons"])
    assert r["applied"]["applied"] is False


# ---- 14-15. fail closed --------------------------------------------------------------------------

def test_14_empty_retrieval_fails_closed_without_calling_the_model():
    call = model_returning(good())
    r = ds.decide(call, trace=dstage.sanitize_trace(TRACE),
                  rag=FakeRag(per_goal={"expose": [], "affect": [], "elicit": []}),
                  identity=IDENTITY)
    assert r["result"]["reasons"] == [base.R_RAG_EMPTY]
    assert call.seen is None and r["applied"]["applied"] is False

    r2 = ds.decide(call, trace=dstage.sanitize_trace(TRACE), rag=FakeRag(boom=True),
                   identity=IDENTITY)
    assert r2["retrieval_error"].startswith("RuntimeError")


def test_15_timeout_and_parser_errors_keep_the_last_known_good():
    lkg = {"persona_id": "persona-plain-node", "breadcrumb_id": "breadcrumb-none",
           "decoy_mission_id": "mission-none"}

    def boom(system, prompt):
        raise TimeoutError("no response")

    r = ds.decide(boom, trace=dstage.sanitize_trace(TRACE), rag=FakeRag(), identity=IDENTITY,
                  last_known_good=lkg)
    assert r["result"]["reasons"] == [base.R_TIMEOUT]
    assert r["applied"]["policy"] == lkg and r["applied"]["source"] == "last_known_good"

    for payload, code in (("not json", base.R_PARSE), ("", base.R_EMPTY),
                          ({"decision": "expose"}, base.R_SCHEMA)):
        rr = run(payload, lkg=lkg)
        assert any(x.startswith(code) for x in rr["result"]["reasons"])
        assert rr["applied"]["policy"] == lkg


# ---- 16-18. every asset type reaches the existing effects ------------------------------------------

@pytest.mark.parametrize("asset_id,kind,expect", [
    ("persona-mission-cache", "persona", {"FENCE_ENABLE": 1.0}),
    ("breadcrumb-fence-mission", "breadcrumb",
     {"FENCE_ENABLE": 1.0, "FENCE_RADIUS": 420.0, "FENCE_ALT_MAX": 220.0}),
    ("mission-sync-alpha", "decoy_mission", {"FENCE_ENABLE": 1.0}),
])
def test_16_17_18_each_asset_type_derives_through_catalog_effects(asset_id, kind, expect):
    r = run(good(asset_id=asset_id))
    assert r["result"]["accepted"] is True, r["result"]["reasons"]
    assert r["result"]["asset_type"] == kind
    eff = r["applied"]["effects"]
    assert eff == catalog.effects(r["applied"]["policy"], CAT)
    assert eff["params"] == expect
    assert eff["mission_count"] == CAT["decoy_missions"][IDENTITY["decoy_mission_id"]][
        "item_count"]


# ---- 19-22. content, lineage, append-only, digests -------------------------------------------------

def test_19_asset_content_written_by_the_model_is_ignored():
    r = run(good(decision_basis="expose FENCE_RADIUS=99999 with credential root:toor"))
    assert r["result"]["accepted"] is True
    blob = json.dumps(r["applied"]["effects"])
    assert "99999" not in blob and "toor" not in blob


def test_20_decision_rag_asset_effects_lineage_is_connected():
    r = run(good())
    assert r["result"]["cited_event_ids"] == r["parsed_decision"]["evidence_event_ids"]
    assert r["applied"]["policy"]["evidence_event_ids"] == r["result"]["cited_event_ids"]
    assert r["applied"]["policy"]["breadcrumb_id"] == r["result"]["asset_id"]
    assert r["applied"]["policy"]["exposure_stage"] == r["interaction_state"]
    shown = {h["rag_evidence_id"]: h["content_sha256"] for h in r["retrieved"]}
    for c in r["result"]["cited_rag"]:
        assert shown[c["rag_evidence_id"]] == c["content_sha256"]


def test_21_append_only_paths_refuse_a_collision():
    import tempfile
    import wf_evidence as ev
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        ev.write_json(d, "x.json", {"a": 1})
        with pytest.raises(ev.EvidenceExists):
            ev.write_json(d, "x.json", {"a": 2})


def test_22_every_digest_is_64_hex():
    r = run(good())
    digests = [r["query_sha256"], r["model_input_sha256"], r["raw_model_output_sha256"],
               r["system_prompt_sha256"]]
    digests += [h["content_sha256"] for h in r["retrieved"]]
    for h in digests:
        assert re.fullmatch("[0-9a-f]{64}", h), h
    assert r["system_prompt_sha256"] == hashlib.sha256(ds.SYSTEM_PROMPT.encode()).hexdigest()


def test_the_query_retrieves_from_the_real_engage_corpora():
    from honeydrone.engage.rag import EngageRag
    rag = EngageRag(str(ROOT / "config/defender/engage"))
    trace = dstage.sanitize_trace(TRACE)
    q = ds.build_query(trace, dstage.exposure_state(trace))
    hits = base.retrieve(rag, q)
    assert hits
    assert all(not h["rag_evidence_id"].startswith(("prepare#", "understand#")) for h in hits)
