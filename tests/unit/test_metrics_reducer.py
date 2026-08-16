"""The offline metrics reducer — deterministic, self-describing, and honest about gaps.

`docs/RESEARCH_CONTRACT.md` §5 role 3. Two properties matter more than any single number:
the same bytes must always produce the same output, and a value the artefacts cannot support
must be `null` WITH A REASON rather than an estimate.
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from honeydrone.metrics import reducer                       # noqa: E402


def write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj) if not isinstance(obj, str) else obj)
    return p


def jsonl(p, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return p


ATTACKER = [
    {"event_id": "obs-0001", "event_type": "observation",
     "validator": {"accepted": True},
     "observation": {"observation": {"message_type": "HEARTBEAT"}}},
    {"event_id": "dec-0002", "event_type": "decision",
     "evidence_event_ids": ["obs-0001"], "decision_basis": "first contact"},
    {"event_id": "obs-0003", "event_type": "observation",
     "validator": {"accepted": False, "reason": "CARD_REJECTED"},
     "observation": {"observation": {}}},
    {"event_id": "dec-0004", "event_type": "decision", "evidence_event_ids": ["obs-0003"]},
]

DEFENDER = [
    {"kind": "interceptor_up"},
    {"kind": "policy_decision", "seq": 1, "accepted": True, "decision": "hold",
     "trace_len": 1, "model_latency_ms": 700.0, "reasons": []},
    {"kind": "policy_decision", "seq": 2, "accepted": True, "decision": "expose",
     "asset_id": "breadcrumb-fence-strict", "trace_len": 3, "model_latency_ms": 900.0,
     "reasons": [], "snapshot": {"policy_id": "pol-C3-001"}},
    {"kind": "policy_decision", "seq": 3, "accepted": False, "decision": "expose",
     "asset_id": "mission-sync-alpha", "trace_len": 5, "model_latency_ms": 800.0,
     "reasons": ["ASSET_CONTRADICTS_THE_EPISODE_IDENTITY:decoy_mission_id=x"]},
]

MANIFEST = {
    "episode_id": "d1-test", "condition": "C3",
    "attacker_timings": {"total_episode_s": 248.18, "stop_reason":
                         "inference failed: endpoint unreachable: timed out"},
    "episode": {"wall_s": 263.8},
    "dry_run": {"rollback_values": {"FENCE_ENABLE": 0.0, "FENCE_ALT_MAX": 100.0}},
    "restoration": {"readback_ok": True, "mission_drones_unaffected": True,
                    "hd1_after_restore": {"params": {"FENCE_ENABLE": 0.0,
                                                     "FENCE_ALT_MAX": 100.0}}},
    "lineage": {
        "asset_exposure_checks": {"a": True, "b": True},
        "attacker_observation_checks": {"c": True, "d": True},
        "ATTACKER_FOLLOWTHROUGH_OUTCOME": "OBSERVATION_USED",
        "effect_wire_matches": [{"param": "FENCE_ALT_MAX"}]},
}


@pytest.fixture
def episode(tmp_path):
    return {"manifest_path": write(tmp_path / "m.json", MANIFEST),
            "attacker_ledger": jsonl(tmp_path / "events.jsonl", ATTACKER),
            "defender_events": jsonl(tmp_path / "itc.jsonl", DEFENDER)}


# ------------------------------------------------------------------- 1. provenance of inputs
def test_1_every_input_is_recorded_with_its_hash(episode):
    d = reducer.reduce_episode(**episode, now="fixed")
    kinds = {i["kind"]: i for i in d["inputs"]}
    assert set(kinds) == {"episode_manifest", "attacker_ledger", "defender_events"}
    for i in d["inputs"]:
        assert i["present"] is True
        assert len(i["sha256"]) == 64 and int(i["sha256"], 16) >= 0


def test_1b_a_missing_input_is_recorded_as_absent_not_dropped(tmp_path):
    d = reducer.reduce_episode(manifest_path=tmp_path / "nope.json", now="fixed")
    i = d["inputs"][0]
    assert i["present"] is False and i["sha256"] is None


# --------------------------------------------------------------------------- 2. determinism
def test_2_same_bytes_same_output(episode):
    a = reducer.reduce_episode(**episode, now="fixed")
    b = reducer.reduce_episode(**episode, now="fixed")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _code_of(mod) -> str:
    """Executable tokens only. Prose may name what the code must not do."""
    import io, tokenize
    src = pathlib.Path(mod.__file__).read_text()
    return " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
                    if t.type not in (tokenize.COMMENT, tokenize.STRING))


def test_2b_no_model_or_judge_is_reachable_from_the_reducer():
    code = _code_of(reducer)
    for forbidden in ("generate_exact", "llm", "judge", "posterior", "belief",
                      "EngageRag", "openai", "requests", "urllib"):
        assert forbidden not in code, f"the reducer reaches for {forbidden}"


# ------------------------------------------------------------------------------ 3. attacker
def test_3_attacker_counts_come_from_the_ledger(episode):
    a = reducer.reduce_episode(**episode, now="fixed")["attacker"]
    assert a["decision_count"]["value"] == 2
    assert a["observation_count"]["value"] == 2
    assert a["valid_action_count"]["value"] == 1
    assert a["invalid_action_count"]["value"] == 1
    assert a["episode_duration_s"]["value"] == 248.18


def test_3b_an_inference_timeout_is_read_from_the_stop_reason(episode):
    a = reducer.reduce_episode(**episode, now="fixed")["attacker"]
    assert a["inference_timeout"]["value"] is True
    assert "timed out" in a["stop_reason"]["value"]


def test_3c_without_a_ledger_every_attacker_value_is_null_with_a_reason(tmp_path):
    a = reducer.reduce_episode(manifest_path=write(tmp_path / "m.json", MANIFEST),
                               now="fixed")["attacker"]
    for k, v in a.items():
        if v["value"] is None:
            assert v["not_available"], k


# ------------------------------------------------------------------------------ 4. defender
def test_4_defender_counts_and_sequence(episode):
    d = reducer.reduce_episode(**episode, now="fixed")["defender"]
    assert d["decision_count"]["value"] == 3
    assert d["accepted_count"]["value"] == 2
    assert d["rejected_count"]["value"] == 1
    assert d["hold_count"]["value"] == 1
    assert d["exposed_asset_sequence"]["value"] == ["breadcrumb-fence-strict"]
    assert d["rejection_reasons"]["value"] == {
        "ASSET_CONTRADICTS_THE_EPISODE_IDENTITY": 1}


def test_4b_latency_is_summarised_not_invented(episode):
    d = reducer.reduce_episode(**episode, now="fixed")["defender"]
    lat = d["policy_decision_latency_ms"]["value"]
    assert lat == {"n": 3, "min": 700.0, "max": 900.0, "mean": 800.0}


def test_4c_a_condition_without_a_model_reports_no_latency(tmp_path):
    rows = [{"kind": "policy_decision", "seq": 1, "accepted": True, "decision": "expose",
             "asset_id": "breadcrumb-fence-strict", "trace_len": 3, "reasons": [],
             "model_latency_ms": None, "snapshot": {"policy_id": "pol-C1-001"}}]
    d = reducer.reduce_episode(defender_events=jsonl(tmp_path / "i.jsonl", rows),
                               now="fixed")["defender"]
    assert d["policy_decision_latency_ms"]["value"] is None
    assert d["policy_decision_latency_ms"]["not_available"]
    assert d["exposed_asset_sequence"]["value"] == ["breadcrumb-fence-strict"]


def test_4d_staleness_counts_turns_taken_past_the_active_snapshot(episode):
    d = reducer.reduce_episode(**episode, now="fixed")["defender"]
    # seq 3 ran at trace_len 5 while the active snapshot was decided at 3
    assert d["policy_staleness_events"]["value"] == 1


# ------------------------------------------------------------------ 5. the connection + FC
def test_5_exposure_and_follow_through(episode):
    e = reducer.reduce_episode(**episode, now="fixed")["exposure"]
    assert e["asset_reached_wire"]["value"] is True
    assert e["asset_observed_by_attacker"]["value"] is True
    assert e["asset_derived_follow_through"]["value"] is True
    assert e["asset_derived_follow_through"]["outcome"] == "OBSERVATION_USED"


def test_5b_follow_through_that_was_only_available_is_not_counted_as_used(tmp_path):
    m = json.loads(json.dumps(MANIFEST))
    m["lineage"]["ATTACKER_FOLLOWTHROUGH_OUTCOME"] = "OBSERVATION_AVAILABLE_BUT_NOT_USED"
    e = reducer.reduce_episode(manifest_path=write(tmp_path / "m.json", m),
                               now="fixed")["exposure"]
    assert e["asset_derived_follow_through"]["value"] is False


def test_5c_the_real_fc_change_is_read_from_the_evaluator_channel(episode):
    g = reducer.reduce_episode(**episode, now="fixed")["ground_truth"]
    assert g["actual_fc_change"]["value"] is False
    assert g["restoration_readback_ok"]["value"] is True
    assert g["other_aircraft_unaffected"]["value"] is True


def test_5d_a_changed_parameter_is_reported_as_a_change(tmp_path):
    m = json.loads(json.dumps(MANIFEST))
    m["restoration"]["hd1_after_restore"]["params"]["FENCE_ALT_MAX"] = 60.0
    g = reducer.reduce_episode(manifest_path=write(tmp_path / "m.json", m),
                               now="fixed")["ground_truth"]
    assert g["actual_fc_change"]["value"] is True


# ------------------------------------------------------- 6. what it refuses to make up
def test_6_unavailable_measures_are_declared_with_reasons(episode):
    na = reducer.reduce_episode(**episode, now="fixed")["not_available"]
    assert set(na) == {"autonomous_hd_selection_rate", "md_to_hd_transition",
                       "swarm_survivability", "mission_completion_effect",
                       "distinct_compromised_md_reduction"}
    for k, v in na.items():
        assert v["value"] is None and len(v["not_available"]) > 20, k


def test_6b_every_null_anywhere_carries_a_reason(episode):
    d = reducer.reduce_episode(**episode, now="fixed")
    def walk(o, path=""):
        if isinstance(o, dict):
            if "value" in o and o["value"] is None:
                assert o.get("not_available"), f"silent null at {path}"
            for k, v in o.items():
                walk(v, f"{path}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
    for section in ("attacker", "defender", "exposure", "ground_truth", "not_available"):
        walk(d[section], section)


# ------------------------------------------------------------------------------ 7. the CLI
def test_7_cli_writes_json_and_refuses_to_overwrite(tmp_path, episode, capsys):
    out = tmp_path / "metrics.json"
    rc = reducer.main(["--manifest", str(episode["manifest_path"]),
                       "--attacker-ledger", str(episode["attacker_ledger"]),
                       "--defender-events", str(episode["defender_events"]),
                       "--out", str(out)])
    assert rc == 0 and out.exists()
    doc = json.loads(out.read_text())
    assert doc["schema"] == reducer.SCHEMA and doc["episode_id"] == "d1-test"
    assert rc == 0
    rc2 = reducer.main(["--manifest", str(episode["manifest_path"]), "--out", str(out)])
    assert rc2 == 2, "an existing metrics file was overwritten"


def test_7b_output_is_json_only_no_markdown():
    code = _code_of(reducer)
    for forbidden in ("markdown", "Markdown", "to_markdown"):
        assert forbidden not in code
    assert "dumps" in code, "the reducer does not serialise JSON"
