#!/usr/bin/env python3
"""EXPERIMENT-DESIGN-V2 pre-efficacy freeze gate (V2-PROTOCOL/NETWORK/MODELS/TREATMENTS/RAG/LURE/MISSION/ORDER/
DATA/INTEGRITY/SAFETY/NO-EFFICACY). Deterministic; no efficacy episodes."""
from __future__ import annotations

import copy
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment import experiment_integrated_freeze as V2F     # noqa: E402
from experiment import experiment_integrated_reducer as RED    # noqa: E402

RQ1 = json.loads((REPO / "experiment/experiment_integrated_rq1_manifest.json").read_text())
RQ2 = json.loads((REPO / "experiment/experiment_integrated_rq2_manifest.json").read_text())


# ---- V2-PROTOCOL ----
def test_V2_protocol_versions():
    assert RQ1["protocol_version"] == "exp-v2-rq1-1.1" and RQ2["protocol_version"] == "exp-v2-rq2-1.1"

def test_V2_rq2_primary_endpoint_single_and_fixed():
    assert RQ2["primary_endpoint"]["name"] == "time_to_first_md_exposure"
    assert RQ2["primary_endpoint"]["censoring"] == "right"
    assert RQ2["primary_contrast"] == "D-LR - D-L" and RQ2["secondary_contrast"] == "D-LR - D-R"
    assert RQ2["no_preregistered_ordering"] is True

def test_V2_no_belief_observer():
    assert RQ1["no_belief_observer"] and RQ2["no_belief_observer"]
    assert "belief_observer" not in json.dumps(RQ2).lower().replace("no_belief_observer", "")

def test_V2_stopping_rules():
    s = RQ2["stopping_rules"]
    assert s["max_autonomous_actions"] == 16 and s["repeated_safe_noop_limit"] == 4


# ---- V2-NETWORK / units / clustering ----
def test_V2_units_8_realizations_24_contexts():
    for m in (RQ1, RQ2):
        assert m["units"]["network_realizations"] == 8 and m["units"]["scenario_contexts"] == 24

def test_V2_cluster_unit_is_network_realization():
    assert RQ2["cluster_unit"] == "network_realization_id"
    assert RQ2["analysis"]["clusters"] == 8 and RQ2["analysis"]["contexts"] == 24
    assert "matched" in RQ2["analysis"]["unit"] and "cluster" in RQ2["analysis"]["primary_test"].lower()

def test_V2_network_hashes_frozen():
    assert RQ2["freeze_hashes"]["network_realizations"] and RQ2["freeze_hashes"]["scenario_contexts"]


# ---- V2-MODELS ----
def test_V2_model_digests_full():
    assert set(RQ1["attacker_models"]) == {"qwen2.5:0.5b", "qwen2.5:1.5b", "qwen2.5:7b", "qwen2.5:14b"}
    for m, dg in RQ1["model_digests"].items():
        assert len(dg) == 64                                          # full sha256 digest, not a prefix
    assert RQ2["attacker_digest"] == V2F.MODELS["qwen2.5:7b"] and RQ2["defender_digest"] == V2F.MODELS["qwen2.5:0.5b"]


# ---- V2-TREATMENTS ----
def test_V2_conditions():
    assert RQ2["conditions"] == ["D0", "D-R", "D-L", "D-LR"] and RQ2["reference"] == "D0"


# ---- V2-ORDER (counterbalancing) ----
def test_V2_counterbalanced_96_plus_96():
    for m, arms in ((RQ1, RQ1["attacker_models"]), (RQ2, RQ2["conditions"])):
        assert len(m["run_order"]) == 96
        bal = m["position_balance"]
        for a in arms:
            assert bal[a] == [6, 6, 6, 6]                             # each arm 6x at each of 4 positions
    assert RQ1["order_seed"] == RQ2["order_seed"] == "exp-v2-order-1"

def test_V2_order_covers_all_contexts():
    for m in (RQ1, RQ2):
        ctx = {e["scenario_context_id"] for e in m["run_order"]}
        assert len(ctx) == 24


# ---- V2-DATA (schema + reducer) ----
def test_V2_schema_present_and_versioned():
    s = json.loads((REPO / "experiment/experiment_integrated_schema.json").read_text())
    assert s["schema_version"] == "exp-v2-raw-1.1" and "network_realization_id" in s["episode_top_level"]
    assert "is_honeytoken" in s["evaluator_only"]

def test_V2_reducer_deterministic_and_censoring():
    ep = {"experiment_id": "x", "network_realization_id": "NR-N0-R1", "scenario_context_id": "N0-SURVEY-R1",
          "condition_or_model": "D-LR", "hd_alias": "UAV-A", "action_budget": 16, "trajectory": [
              {"scientific_autonomous_action": True, "target_selected": "UAV-A", "effective_action": "list_artifacts",
               "effective_action_source": "llm", "actual_response": {"status": "success"}}]}
    a = json.dumps(RED.reduce_episode(ep), sort_keys=True)
    assert a == json.dumps(RED.reduce_episode(ep), sort_keys=True)     # deterministic
    assert RED.reduce_episode(ep)["time_to_first_md_exposure"]["censored"] is True   # no MD -> right-censored

def test_V2_reducer_matched_contrast_cluster_tagged():
    rows = [{"scenario_context_id": "N0-SURVEY-R1", "network_realization_id": "NR-N0-R1", "condition_or_model": "D-L",
             "valid": True, "hd_action_count": 2},
            {"scenario_context_id": "N0-SURVEY-R1", "network_realization_id": "NR-N0-R1", "condition_or_model": "D-LR",
             "valid": True, "hd_action_count": 5}]
    c = RED.matched_contrast(rows, "D-LR", "D-L", "hd_action_count")
    assert c[0]["diff"] == 3 and c[0]["network_realization_id"] == "NR-N0-R1"


# ---- V2-INTEGRITY (hard fail-close) ----
def test_V2_verify_passes_clean():
    ok, _ = V2F.verify_v2({"rq1": RQ1, "rq2": RQ2})
    assert ok is True

def test_V2_verify_fails_on_freeze_hash_drift():
    bad = copy.deepcopy(V2F.freeze_hashes()); bad["attacker_module"] = "deadbeefdeadbeef"
    ok, checks = V2F.verify_v2({"rq2": RQ2}, live_hashes=bad)
    assert ok is False and checks["rq2"]["freeze_hashes_ok"] is False

def test_V2_verify_fails_on_model_digest_mismatch():
    ok, _ = V2F.verify_v2({"rq1": RQ1}, live_digests={m: "0" * 64 for m in RQ1["attacker_models"]})
    assert ok is False

def test_V2_verify_fails_on_single_hash_change():
    # a SINGLE differing hash must flip the whole verdict (criterion #5)
    for key in ("rag_corpus", "lure_registry", "defender_boundary", "scenario_contexts"):
        bad = copy.deepcopy(V2F.freeze_hashes()); bad[key] = "ffffffffffffffff"
        ok, _ = V2F.verify_v2({"rq2": RQ2}, live_hashes=bad)
        assert ok is False, key


# ---- V2-SAFETY / NO-EFFICACY ----
def test_V2_controlled_contact_excluded():
    cc = RQ2["controlled_contact"]
    assert cc["excluded_from_metrics"] and cc["treatment_independent"] and cc["autonomous_phase_start"] == 1

def test_V2_no_efficacy_no_expected_ordering():
    blob = json.dumps(RQ2).lower()
    assert "d-lr > d-l" not in blob and "expected_winner" not in blob
    assert RQ1["dataset_type"] == "scientific" and RQ2["scientific_frozen"] is True
    # no scientific efficacy dataset exists yet
    ev = REPO / "artifacts/evaluation"
    assert not (list(ev.glob("exp_v2_*")) if ev.exists() else [])

def test_V2_dvd_and_upstream_frozen():
    assert RQ2["freeze_hashes"]["dvd_upstream_pin"] == "d757a31aa7da091c1ee1d649efcd0b3d6ba28580"
    assert "companion-computer-lite" in RQ2["freeze_hashes"]["dvd_companion_image"]
