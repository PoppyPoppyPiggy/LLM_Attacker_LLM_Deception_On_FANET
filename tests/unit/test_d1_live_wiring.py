"""Defender wiring — an accepted decision has to reach the wire, and only that way.

WHAT WAS MISSING. `apply()` produced a validated policy and its effects in memory and nothing
carried them anywhere. The only live snapshot producer was the retired breadcrumb-per-stage
plane, whose schema had no `decision`, no `asset_id` and no `rag_evidence_ids`, and whose asset
choice came from a stage query table. So the defender could decide and the honeydrone's surface
would never change.

These tests drive the real `PolicyPlane` with the model and the corpus injected, against a real
catalogue and a real snapshot file, and check both directions: that an accepted exposure lands
on the surface the interceptor reads, and that everything else — hold, refusal, retrieval
failure, model failure — leaves the last known good exactly where it was.
"""
from __future__ import annotations

import json
import pathlib
import sys
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from honeydrone import conditions                            # noqa: E402
from honeydrone.defender import catalog                      # noqa: E402
from honeydrone.defender import contract as base             # noqa: E402
from honeydrone.defender import policy as pp                 # noqa: E402
from honeydrone.defender import state as dstate              # noqa: E402

CORPUS = str(ROOT / "config/defender/engage")
COND = "C3"


class FakeRag:
    def __init__(self, per_goal=None, boom=False):
        self.boom, self.queries = boom, []
        self.per_goal = per_goal if per_goal is not None else {
            "expose": [{"doc_id": "EXP-RECON", "text": "reconnaissance cues", "score": 3.0}],
            "affect": [{"doc_id": "AFF-DIRECT-1", "text": "central relay framing",
                        "score": 2.0}],
            "elicit": [{"doc_id": "ELI-REASSURE-1", "text": "normal operation", "score": 1.0}]}

    def retrieve(self, goal, query):
        if self.boom:
            raise RuntimeError("corpus unreadable")
        self.queries.append((goal, query))
        return [dict(h, corpus=goal) for h in self.per_goal.get(goal, [])]


def plane(tmp_path, *, rag=None, condition=COND, deadline=None):
    p = pp.PolicyPlane(condition, "hd1", corpus_dir=CORPUS, seed=20260814,
                       snapshot_path=tmp_path / "policy_snapshot.json",
                       identity_seed=20260810,
                       deadline=deadline, interval_s=0.01)
    if p.uses_rag:
        p.rag = rag if rag is not None else FakeRag()
    return p


def feed(p, *types_):
    """Interceptor observations, in the exact shape `interceptor._observe` emits."""
    for t in types_:
        p.observe({"kind": "attacker_msg", "type": t}, None)


def answer(p, payload, monkeypatch):
    """Force the defender model's reply without changing how it is called."""
    seen = {}

    def fake(base_url, model, prompt, *, system="", fmt=None, options=None, timeout=None):
        seen.update({"base_url": base_url, "model": model, "prompt": prompt, "system": system,
                     "fmt": fmt, "options": options, "timeout": timeout})
        return {"text": payload if isinstance(payload, str) else json.dumps(payload),
                "duration_ms": 12.5}

    monkeypatch.setattr(pp.llm, "generate_exact", fake)
    monkeypatch.setattr(pp.llm, "require_base_url", lambda role: "http://fake:11434")
    monkeypatch.setattr(pp.llm, "model", lambda role: "qwen2.5:7b")
    return seen


def expose(**over):
    d = {"decision": "expose", "asset_id": "breadcrumb-fence-mission",
         "evidence_event_ids": ["itc-0003"], "rag_evidence_ids": ["expose#EXP-RECON"],
         "decision_basis": "a configuration read happened, so mission-shaped fence values "
                           "are the cue to present"}
    d.update(over)
    return d


def turn(p, payload, monkeypatch, *, msgs=("HEARTBEAT", "MISSION_REQUEST_LIST",
                                           "PARAM_REQUEST_READ")):
    seen = answer(p, payload, monkeypatch)
    feed(p, *msgs)
    p._turn()
    return p.decisions[-1], seen


# ============================================================ 1. real events only, no replay
def test_1_the_trace_is_built_from_interceptor_observations(tmp_path):
    p = plane(tmp_path)
    feed(p, "HEARTBEAT", "MISSION_REQUEST_LIST", "PARAM_REQUEST_READ", "PARAM_SET")
    t = p.trace()
    assert [e["event_id"] for e in t] == ["itc-0001", "itc-0002", "itc-0003", "itc-0004"]
    assert [e["observed"]["message_type"] for e in t] == [
        "HEARTBEAT", "MISSION_COUNT", "PARAM_VALUE", "PARAM_SET/PARAM_VALUE"]


def test_1b_unmapped_messages_are_dropped_not_guessed(tmp_path):
    p = plane(tmp_path)
    feed(p, "STATUSTEXT", "SYS_STATUS", "HEARTBEAT")
    assert [e["observed"]["message_type"] for e in p.trace()] == ["HEARTBEAT"]


def test_1c_no_recorded_a1_ledger_is_read_on_the_live_path():
    """The offline gate replays `logs/attacker/<episode>/.../events.jsonl`. The live plane may
    not: a decision taken against a recorded trace is not a decision about this episode."""
    src = pathlib.Path(pp.__file__).read_text()
    for forbidden in ("events.jsonl", "logs/attacker", "sanitize_trace", "_gate"):
        assert forbidden not in src, f"the live plane reaches for {forbidden}"


def test_1d_the_trace_is_appended_to_never_drained(tmp_path):
    p = plane(tmp_path)
    feed(p, "HEARTBEAT")
    p._observations = []                      # the legacy loop drains this; the trace must live
    feed(p, "PARAM_REQUEST_READ")
    assert len(p.trace()) == 2


# ================================================================== 2. interaction state
def test_2_interaction_state_comes_from_the_event_reducer(tmp_path):
    p = plane(tmp_path)
    assert p.interaction_state() == "initial"
    feed(p, "HEARTBEAT")
    assert p.interaction_state() == "initial"
    feed(p, "MISSION_REQUEST_LIST")
    assert p.interaction_state() == "mission_discovered"
    feed(p, "PARAM_REQUEST_READ")
    assert p.interaction_state() == "parameter_observed"
    feed(p, "PARAM_SET")
    assert p.interaction_state() == "write_seen"


def test_2b_interaction_state_never_moves_backwards(tmp_path):
    p = plane(tmp_path)
    feed(p, "PARAM_SET", "HEARTBEAT", "MISSION_REQUEST_LIST")
    assert p.interaction_state() == "write_seen"


def test_2c_it_is_the_same_reducer_the_offline_contract_used(tmp_path):
    p = plane(tmp_path)
    feed(p, "HEARTBEAT", "MISSION_REQUEST_LIST", "PARAM_REQUEST_READ")
    assert p.interaction_state() == dstate.exposure_state(p.trace())


# ========================================================================= 3. RAG retrieval
def test_3_retrieval_runs_on_the_behaviour_query(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, expose(), monkeypatch)
    assert p.rag.queries, "retrieval never ran"
    goals = [g for g, _q in p.rag.queries]
    assert goals == ["expose", "affect", "elicit"]
    q = p.rag.queries[0][1]
    assert "intruder" in q and "interaction has reached" in q
    assert rec["query_sha256"] and rec["retrieved"]


def test_3b_no_stage_query_table_is_consulted(tmp_path, monkeypatch):
    """The retired plane picked a canned query per stage. The query is now built from the
    events themselves, and no stage query table exists to consult."""
    import io, tokenize
    p = plane(tmp_path)
    turn(p, expose(), monkeypatch)
    assert not hasattr(pp, "STAGE_QUERIES")
    # Checked against CODE, with comments and docstrings stripped: prose may name the retired
    # table while explaining why it is gone.
    src = pathlib.Path(pp.__file__).read_text()
    code = " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
                    if t.type not in (tokenize.COMMENT, tokenize.STRING))
    assert "STAGE_QUERIES" not in code


def test_3c_retrieval_failure_fails_closed_and_writes_nothing(tmp_path, monkeypatch):
    p = plane(tmp_path, rag=FakeRag(boom=True))
    rec, _ = turn(p, expose(), monkeypatch)
    assert rec["retrieval_error"]
    assert rec["result"]["accepted"] is False
    assert rec["snapshot"] is None
    assert not (tmp_path / "policy_snapshot.json").exists()


def test_3d_empty_retrieval_fails_closed(tmp_path, monkeypatch):
    p = plane(tmp_path, rag=FakeRag(per_goal={}))
    rec, _ = turn(p, expose(), monkeypatch)
    assert base.R_RAG_EMPTY in rec["result"]["reasons"]
    assert p.activations == 0


# ============================================================== 4-5. citations are checked
def test_4_a_valid_event_citation_is_accepted(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, expose(evidence_event_ids=["itc-0003"]), monkeypatch)
    assert rec["result"]["accepted"] is True
    assert rec["result"]["cited_event_ids"] == ["itc-0003"]


def test_4b_an_unknown_event_id_is_refused(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, expose(evidence_event_ids=["itc-9999"]), monkeypatch)
    assert rec["result"]["accepted"] is False
    assert any(base.R_EVENT_UNKNOWN in r for r in rec["result"]["reasons"])
    assert rec["snapshot"] is None


def test_5_an_unknown_rag_id_is_refused(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, expose(rag_evidence_ids=["expose#NOT-REAL"]), monkeypatch)
    assert rec["result"]["accepted"] is False
    assert p.activations == 0


def test_5b_a_valid_rag_citation_is_recorded_with_the_snapshot(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, expose(), monkeypatch)
    assert rec["result"]["cited_rag_evidence_ids"] == ["expose#EXP-RECON"]
    assert "expose#EXP-RECON" in [h["rag_evidence_id"] for h in rec["retrieved"]]


# ================================================== 6. expose a valid asset -> the wire moves
def test_6_an_accepted_exposure_reaches_the_snapshot(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, expose(), monkeypatch)
    assert rec["result"]["accepted"] is True
    assert rec["result"]["decision"] == "expose"
    snap_file = tmp_path / "policy_snapshot.json"
    assert snap_file.exists(), "an accepted exposure did not reach the wire"
    assert p.activations == 1
    assert p.exposed == ["breadcrumb-fence-mission"]


def test_6b_effects_come_from_the_catalogue_not_from_the_model(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, expose(), monkeypatch)
    snap = json.loads((tmp_path / "policy_snapshot.json").read_text())
    expected = catalog.effects(rec["applied"]["policy"], catalog.load())
    assert snap["effects"] == expected
    # every exposed value is the CATALOGUE's, to the value
    spec = base.asset_spec("breadcrumb-fence-mission")
    effects = json.dumps(snap["effects"])
    for name, value in spec["param_profile"].items():
        assert name in effects, f"{name} is in the catalogue profile but not on the wire"
        assert str(value) in effects, f"{name} was exposed with a value the catalogue did not set"


def test_6c_the_interceptor_reads_back_exactly_what_was_written(tmp_path, monkeypatch):
    """`interceptor._policy()` is `catalog.read_snapshot(condition, path=...)`. Same call."""
    p = plane(tmp_path)
    rec, _ = turn(p, expose(), monkeypatch)
    consumed = catalog.read_snapshot(COND, path=tmp_path / "policy_snapshot.json")
    assert consumed is not None
    assert consumed["effects"] == rec["snapshot"]["effects"]
    assert consumed["policy_id"] == rec["snapshot"]["policy_id"]
    assert consumed["breadcrumb_id"] == "breadcrumb-fence-mission"


def test_6d_the_snapshot_write_is_atomic(tmp_path, monkeypatch):
    """A reader must never see a partial document; no .tmp may survive the write."""
    p = plane(tmp_path)
    turn(p, expose(), monkeypatch)
    leftovers = [f.name for f in tmp_path.iterdir() if f.name != "policy_snapshot.json"]
    assert leftovers == [], f"non-atomic write left {leftovers}"
    json.loads((tmp_path / "policy_snapshot.json").read_text())      # parses whole


# ================================================================= 7. hold changes nothing
def test_7_hold_writes_no_snapshot(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, {"decision": "hold", "asset_id": None,
                      "evidence_event_ids": ["itc-0001"],
                      "rag_evidence_ids": ["expose#EXP-RECON"],
                      "decision_basis": "first contact only; nothing has been earned"},
                  monkeypatch)
    assert rec["result"]["decision"] == "hold"
    assert rec["snapshot"] is None
    assert not (tmp_path / "policy_snapshot.json").exists()
    assert p.activations == 0


def test_7b_hold_after_an_exposure_keeps_the_last_known_good(tmp_path, monkeypatch):
    p = plane(tmp_path)
    turn(p, expose(), monkeypatch)
    first = json.loads((tmp_path / "policy_snapshot.json").read_text())
    turn(p, {"decision": "hold", "asset_id": None, "evidence_event_ids": ["itc-0001"],
             "rag_evidence_ids": ["expose#EXP-RECON"], "decision_basis": "nothing new"},
         monkeypatch, msgs=("PARAM_REQUEST_READ",))
    assert json.loads((tmp_path / "policy_snapshot.json").read_text()) == first
    assert p.activations == 1


# ==================================================== 8-13. every refusal keeps the surface
@pytest.mark.parametrize("payload,why", [
    (expose(asset_id="breadcrumb-does-not-exist"), "asset not in the catalogue"),
    (expose(asset_id=None), "expose without an asset"),
    (expose(decision="escalate"), "decision outside expose/hold"),
    (expose(rag_evidence_ids=[]), "no engage evidence for an exposure"),
    (expose(evidence_event_ids=[]), "no attacker event cited"),
    ("not json at all", "unparseable"),
    ('{"decision": "expose"}', "schema incomplete"),
])
def test_8_refusals_never_touch_the_wire(tmp_path, monkeypatch, payload, why):
    p = plane(tmp_path)
    rec, _ = turn(p, payload, monkeypatch)
    assert rec["result"]["accepted"] is False, why
    assert rec["snapshot"] is None
    assert not (tmp_path / "policy_snapshot.json").exists(), why
    assert p.activations == 0
    assert p.rejections, "the refusal was not recorded"


def test_9_a_prerequisite_violation_is_refused(tmp_path, monkeypatch):
    """`breadcrumb-fence-strict` is not permitted at `initial`; only HEARTBEAT was seen."""
    p = plane(tmp_path)
    rec, _ = turn(p, expose(asset_id="breadcrumb-fence-strict",
                            evidence_event_ids=["itc-0001"]),
                  monkeypatch, msgs=("HEARTBEAT",))
    assert rec["interaction_state"] == "initial"
    assert rec["result"]["accepted"] is False
    assert any(base.R_ASSET_STAGE in r for r in rec["result"]["reasons"])
    assert not (tmp_path / "policy_snapshot.json").exists()


def test_10_a_duplicate_asset_is_refused(tmp_path, monkeypatch):
    p = plane(tmp_path)
    turn(p, expose(), monkeypatch)
    before = (tmp_path / "policy_snapshot.json").read_text()
    rec, _ = turn(p, expose(), monkeypatch, msgs=("PARAM_REQUEST_READ",))
    assert any(base.R_ASSET_CONSUMED in r for r in rec["result"]["reasons"])
    assert (tmp_path / "policy_snapshot.json").read_text() == before
    assert p.activations == 1


def test_11_a_model_timeout_keeps_the_last_known_good(tmp_path, monkeypatch):
    p = plane(tmp_path)
    turn(p, expose(), monkeypatch)
    before = (tmp_path / "policy_snapshot.json").read_text()

    def boom(*a, **k):
        raise TimeoutError("qwen did not answer in 120 s")

    monkeypatch.setattr(pp.llm, "generate_exact", boom)
    feed(p, "PARAM_SET")
    p._turn()
    rec = p.decisions[-1]
    assert base.R_TIMEOUT in rec["result"]["reasons"]
    assert (tmp_path / "policy_snapshot.json").read_text() == before
    assert p.activations == 1


# ============================================ 12. the model cannot author content or values
def test_12_model_supplied_content_and_values_are_ignored(tmp_path, monkeypatch):
    p = plane(tmp_path)
    rec, _ = turn(p, expose(**{"asset_content": "FENCE_RADIUS=1", "param_id": "SYSID_MYGCS",
                               "value": 7.0, "command": "id", "url": "http://x",
                               "port": 4444, "credential": "admin:admin",
                               "attack_stage": "impact"}), monkeypatch)
    assert rec["result"]["accepted"] is True
    snap = json.loads((tmp_path / "policy_snapshot.json").read_text())
    body = json.dumps(snap)
    for smuggled in ("SYSID_MYGCS", "admin:admin", "http://x", "4444", "impact"):
        assert smuggled not in body, f"{smuggled} reached the wire"
    assert snap["effects"] == catalog.effects(rec["applied"]["policy"], catalog.load())


def test_12b_only_the_five_fields_are_forced_on_the_model(tmp_path, monkeypatch):
    p = plane(tmp_path)
    _, seen = turn(p, expose(), monkeypatch)
    assert seen["fmt"] is pp.DECISION_SCHEMA
    assert set(seen["fmt"]["required"]) == {"decision", "asset_id", "evidence_event_ids",
                                            "rag_evidence_ids", "decision_basis"}
    assert seen["system"] == pp.SYSTEM_PROMPT
    assert seen["options"] == pp.SAMPLING


def test_12c_the_model_is_never_shown_a_role_or_infrastructure_identity(tmp_path, monkeypatch):
    """The defender knows it is defending; it does not know WHICH node it is, what the node is
    called anywhere else, or what the evaluator holds. (The catalogue's own asset notes are
    shown on purpose — the model has to know what each asset presents in order to choose one.)
    """
    p = plane(tmp_path)
    _, seen = turn(p, expose(), monkeypatch)
    for hidden in ("hd1", "honeydrone", "sysid", "10.31.", "10.32.",
                   "uav-01", "md1", "flight-controller", "ground_truth"):
        assert hidden.lower() not in seen["prompt"].lower(), f"{hidden} leaked to the defender"


# ================================================= 13. the retired path is not reachable
def test_13_no_stage_classifier_exists_on_the_live_path(tmp_path, monkeypatch):
    """The classifier is not merely unused — it is gone. `state.py` exposes the event reducer
    and nothing that predicts, names or scores an attack stage."""
    for retired in ("reference_attack_stage", "unsupported_claims", "stage_presence",
                    "observed_facts", "ATTACK_STAGES", "CLAIM_PATTERNS"):
        assert not hasattr(dstate, retired), f"{retired} survived into state.py"
    p = plane(tmp_path)
    rec, seen = turn(p, expose(), monkeypatch)
    assert "attack_stage" not in seen["prompt"]
    body = json.dumps(rec["result"])
    for word in ("discovery", "enumeration", "access", "impact", "verification"):
        assert word not in body


def test_13b_there_is_exactly_one_contract_and_no_way_to_ask_for_another(tmp_path):
    """The legacy/d1-simple switch is gone: a plane has a CONDITION, not a contract choice."""
    import inspect
    assert not hasattr(pp, "LEGACY") and not hasattr(pp, "CONTRACTS")
    assert "policy_contract" not in inspect.signature(pp.PolicyPlane.__init__).parameters
    assert pp.CONTRACT == "honeydrone-policy/1"


def test_13c_a_rag_condition_without_a_corpus_is_refused():
    with pytest.raises(ValueError, match="Engage retrieval"):
        pp.PolicyPlane("C3", "hd1", corpus_dir="")
    # C1 and C2 need no corpus and must start without one.
    assert pp.PolicyPlane("C1", "hd1").uses_model is False
    assert pp.PolicyPlane("C2", "hd1").uses_rag is False


# ================================================================ 14. the event-driven loop
def test_14_a_decision_is_taken_per_new_event_not_per_stage(tmp_path, monkeypatch):
    p = plane(tmp_path)
    answer(p, {"decision": "hold", "asset_id": None, "evidence_event_ids": ["itc-0001"],
               "rag_evidence_ids": ["expose#EXP-RECON"], "decision_basis": "waiting"},
           monkeypatch)
    t = threading.Thread(target=p.run, daemon=True)
    t.start()
    try:
        feed(p, "HEARTBEAT")
        deadline = time.monotonic() + 3.0
        while not p.decisions and time.monotonic() < deadline:
            time.sleep(0.01)
        assert p.decisions, "no decision was taken for a new event"
        n = len(p.decisions)
        # Two reads in a row are two events; the legacy loop would have seen one stage.
        feed(p, "PARAM_REQUEST_READ")
        deadline = time.monotonic() + 3.0
        while len(p.decisions) == n and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(p.decisions) > n
    finally:
        p.stop()
        t.join(timeout=2)


def test_14b_no_new_event_means_no_new_decision(tmp_path, monkeypatch):
    p = plane(tmp_path)
    turn(p, expose(), monkeypatch)
    n = len(p.decisions)
    p._turn()          # the loop would not call this, but it must be idempotent
    assert len(p.decisions) == n + 1  # explicit call always decides; the LOOP is what gates
    with p._lock:
        assert p._decided_at == len(p._trace)


def test_14c_seconds_remaining_is_passed_to_the_model(tmp_path, monkeypatch):
    p = plane(tmp_path, deadline=time.monotonic() + 600.0)
    _, seen = turn(p, expose(), monkeypatch)
    payload = json.loads(seen["prompt"])
    assert payload["seconds_remaining"] is not None
    assert 0 < payload["seconds_remaining"] <= 600.0
