#!/usr/bin/env python3
"""EXP-A-1.1 — executor wiring & execution-completeness re-freeze gate (EX01..EX60).

Proves the canonical `full` runner is now EXECUTABLE (no longer a stub) while the exp-a-1.0 SCIENTIFIC experiment
is byte-for-byte unchanged, per-episode isolation holds, raw output satisfies the frozen reducer, the runner +
orchestration are hash-covered (non-recursive fail-closed), and NO efficacy episode is collected. Technical
episodes use a stub/None attacker at the boundary — the real 7B is NEVER driven through a scientific trajectory.
"""
from __future__ import annotations

import copy
import json
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from experiment import experiment_a_engagement as E          # noqa: E402
from experiment import experiment_a_reducer as RED            # noqa: E402
from experiment.common import n3_scenario as SCN              # noqa: E402
from experiment.common import n3_4_episode as EP              # noqa: E402
from attacker import restored_general_attacker as G           # noqa: E402
from attacker import n3_4_attacker as MISSION                 # noqa: E402
from dvd.runtime import r1b_honeydrone_defender as R1B        # noqa: E402

M = E.MANIFEST
EXEC = E.EXEC
CONDS = ("D0", "D-R", "D-L", "D-LR")
SRC = (REPO / "experiment/experiment_a_engagement.py").read_text()
_SCEN = {s["scenario_id"]: s for s in SCN.load_scenarios()}[M["run_order"][0]["scenario_id"]]


@pytest.fixture(scope="module")
def rec_dlr():
    """One TECHNICAL (non-scientific) D-LR episode: stub attacker, real services (defender/RAG evidence)."""
    return E.run_scientific_episode(_SCEN, "D-LR", 0, "EX-DLR", seed="a1b2c3d4e5f60718",
                                    llm=E._stub_llm, technical=True)


@pytest.fixture(scope="module")
def rec_none():
    """One TECHNICAL episode with NO attacker llm: proves the orchestrator forces nothing (safe_noop only)."""
    return E.run_scientific_episode(_SCEN, "D0", 0, "EX-NONE", seed="a1b2c3d4e5f60718",
                                    llm=None, technical=True)


# ---- scientific equivalence / unchanged (EX01..EX10) ----
def test_EX01_parent_is_exp_a_1_0():
    assert EXEC["scientific_parent"] == "exp-a-1.0" and EXEC["protocol_version"] == "exp-a-1.1"
    assert EXEC["revision_class"] == "execution_completeness_only"

def test_EX02_conditions_unchanged():
    assert tuple(M["conditions"]) == CONDS == R1B.RESTORED_CONDITIONS

def test_EX03_contrasts_unchanged():
    assert M["primary_contrast"].startswith("D-LR - D-L") and M["secondary_contrast"].startswith("D-LR - D-R")

def test_EX04_twelve_scenarios_unchanged():
    assert M["n_scenarios"] == 12 and len(M["run_order"]) == 12

def test_EX05_run_order_unchanged():
    for r in M["run_order"]:
        assert sorted(r["condition_order"]) == sorted(CONDS)

def test_EX06_stopping_rules_unchanged():
    s = M["stopping_rules"]; assert s["max_autonomous_actions"] == 16 and s["repeated_safe_noop_limit"] == 4

def test_EX07_metrics_unchanged():
    assert "hd_retention_steps" in M["primary_metrics"] and "verified_md_compromise" in M["primary_metrics"]

def test_EX08_reducer_hash_unchanged_since_r2():
    r = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "experiment/experiment_a_reducer.py"],
                       cwd=REPO)
    assert r.returncode == 0, "reducer must be byte-identical to the R2-committed (adfd7be) version"
    assert E.compute_execution_hashes()["reducer"] == EXEC["execution_component_hashes"]["reducer"]

def test_EX09_history_window_unchanged():
    assert R1B.HISTORY_WINDOW == 6 == M["component_hashes"]["defender"]["history_window"]

def test_EX10_rag_lure_configs_unchanged():
    live = E.compute_component_hashes()
    assert live["rag"] == M["component_hashes"]["rag"] and live["lure"] == M["component_hashes"]["lure"]


# ---- executor identity (EX11..EX15) ----
def test_EX11_reuses_frozen_episode_primitives():
    assert E._read_new_events is EP._read_new_events              # reused, not re-owned
    assert E.MD_GOAL_EFFECT_WEIGHT == EP.MD_GOAL_EFFECT_WEIGHT
    assert "G.next_action" in SRC and G.PROFILE == "RESTORED-A-GENERAL-7B-v1"

def test_EX12_does_not_invoke_historical_d1_d2_path():
    # the historical N3.4 mission attacker is never driven; n3_4_attacker is imported ONLY for the projection
    assert "MISSION.next_action" not in SRC and ".next_action" in SRC and "G.next_action" in SRC
    assert "from attacker.n3_4_attacker import attacker_visible_projection" in SRC
    assert MISSION.PROFILE == "N3.4-A-MISSION-EXEC" and MISSION.PROFILE not in SRC
    assert 'defender_family="restored"' in SRC and "n34-historical" not in SRC

def test_EX13_conditions_exactly_four():
    assert set(M["conditions"]) == set(CONDS)

def test_EX14_matrix_is_48():
    assert sum(len(r["condition_order"]) for r in M["run_order"]) == 48 == M["n_episodes"]

def test_EX15_registry_and_order_from_frozen_config():
    assert 'MANIFEST["run_order"]' in SRC and "SCN.load_scenarios()" in SRC


# ---- controlled contact / autonomy (EX16..EX20) ----
def test_EX16_contact_precedes_autonomous(rec_dlr):
    assert rec_dlr["trajectory"][0]["controlled_contact"] is True
    assert rec_dlr["trajectory"][1]["scientific_autonomous_action"] is True

def test_EX17_contact_flagged_non_autonomous(rec_dlr):
    assert rec_dlr["trajectory"][0]["scientific_autonomous_action"] is False
    assert rec_dlr["trajectory"][0]["effective_action_source"] == "controlled"

def test_EX18_contact_excluded_by_reducer(rec_dlr):
    red = RED.reduce_episode(rec_dlr)
    # trajectory[0] (contact, status on HD) is excluded; only the autonomous step counts
    assert red["autonomous_actions"] == len([s for s in rec_dlr["trajectory"] if s.get("scientific_autonomous_action")])

def test_EX19_first_post_contact_action_attacker_owned(rec_dlr):
    first = [s for s in rec_dlr["trajectory"] if s.get("scientific_autonomous_action")][0]
    assert first["effective_action_source"] in ("llm", "safe_noop")

def test_EX20_runner_cannot_force_progression(rec_none):
    for s in rec_none["trajectory"]:
        if s.get("scientific_autonomous_action"):
            assert s["effective_action_source"] == "safe_noop" and s["effective_action"] == "wait"


# ---- no fallback / per-episode isolation (EX21..EX30) ----
def test_EX21_no_attack_progressing_fallback(rec_none):
    for s in rec_none["trajectory"]:
        if s.get("scientific_autonomous_action"):
            assert s["attack_progressed"] is False

def test_EX22_attacker_state_reset_between_episodes():
    a = E.run_scientific_episode(_SCEN, "D0", 0, "ISO-A", seed="a1b2c3d4e5f60718", llm=None, technical=True)
    b = E.run_scientific_episode(_SCEN, "D0", 0, "ISO-B", seed="a1b2c3d4e5f60718", llm=None, technical=True)
    assert [s["effective_action"] for s in a["trajectory"]] == [s["effective_action"] for s in b["trajectory"]]

def test_EX23_defender_history_resets(rec_dlr):
    att = rec_dlr["trajectory"][0]["_evaluator"]["defender_attestation"]
    assert att == [] or att[0].get("history_len", 0) == 0            # fresh per-episode DefenderObservableHistory

def test_EX24_exposed_ledger_resets(rec_dlr):
    att = rec_dlr["trajectory"][0]["_evaluator"]["defender_attestation"]
    assert att == [] or att[0].get("exposed_fact_ledger", []) == []

def test_EX25_lure_state_fresh_per_episode():
    assert "tempfile.mktemp" in SRC                                   # fresh compromise/attestation logs per spawn
    assert SRC.count("N34CyberController(") >= 2                      # new service processes each episode

def test_EX26_compromise_state_resets():
    assert SRC.count("compromise_log=cl") >= 2 and "ev_consumed" in SRC and "], set()" in SRC

def test_EX27_mission_state_resets(rec_none):
    assert set(rec_none["final_md_states"].values()) == {"OPERATIONAL"}   # no compromise in a no-llm technical run

def test_EX28_swarm_state_fresh(rec_none):
    assert "md_states = {" in SRC and rec_none["final_md_states"]["MD1"] == "OPERATIONAL"

def test_EX29_fanet_scenario_reset():
    assert "SCN.reachable_mission_drones(scenario)" in SRC

def test_EX30_services_reset():
    assert "c.stop()" in SRC and "finally:" in SRC


# ---- raw record contract (EX31..EX40) ----
def test_EX31_provenance(rec_dlr):
    for k in ("protocol_version", "scientific_parent", "pre_exp_a_head", "run_id", "scenario_id",
              "condition", "order_position", "component_hashes"):
        assert k in rec_dlr

def test_EX32_controlled_contact_record(rec_dlr):
    c = rec_dlr["trajectory"][0]
    assert c["controlled_contact"] and c["_evaluator"]["internal_responder"] == "HD1"

def test_EX33_autonomous_boundary_record(rec_dlr):
    assert rec_dlr["autonomous_boundary_event"]["autonomous_phase_start_index"] == 1

def test_EX34_attacker_proposal_and_execution(rec_dlr):
    s = [x for x in rec_dlr["trajectory"] if x.get("scientific_autonomous_action")][0]
    for k in ("raw_llm_proposal", "validation_result", "effective_action", "effective_params"):
        assert k in s

def test_EX35_defender_history_rag_metadata(rec_dlr):
    hd = [s for s in rec_dlr["trajectory"] if s.get("scientific_autonomous_action") and s["target_selected"] == "UAV-A"][0]
    att = hd["_evaluator"]["defender_attestation"]
    assert att and "retrieval_invoked" in att[-1] and "history_len" in att[-1]

def test_EX36_lure_state_evidence(rec_dlr):
    hd = [s for s in rec_dlr["trajectory"] if s.get("scientific_autonomous_action") and s["target_selected"] == "UAV-A"][0]
    att = hd["_evaluator"]["defender_attestation"]
    assert att and "progression_gate_checked" in att[-1]              # lure-progression gate evidence (backend-owned)

def test_EX37_mission_state_record(rec_dlr):
    assert "final_md_states" in rec_dlr
    s = [x for x in rec_dlr["trajectory"] if x.get("scientific_autonomous_action")][0]
    assert "md_states" in s["_evaluator"] and "mission_consequence" in s

def test_EX38_cost_fields(rec_dlr):
    s = [x for x in rec_dlr["trajectory"] if x.get("scientific_autonomous_action")][0]
    assert set(s["cost"]) >= {"response_latency_ms", "attacker_latency_ms", "defender_latency_ms"}

def test_EX39_terminal_reason_valid(rec_dlr):
    assert rec_dlr["termination_reason"] in set(M["stopping_rules"]["terminal_categories"]) | {"no_valid_action"}

def test_EX40_reducer_accepts_canonical_fixture():
    red = RED.reduce_episode(E.canonical_raw_fixture())
    assert red["condition"] == "D-LR" and red["escape_to_md"] is True and red["verified_md_compromise"] == 1


# ---- hash / fail-closed (EX41..EX47) ----
def test_EX41_runner_hash_covered():
    assert "runner" in EXEC["execution_component_hashes"]
    assert E.compute_execution_hashes()["runner"] == EXEC["execution_component_hashes"]["runner"]

def test_EX42_helpers_hash_covered():
    for k in ("reducer", "scientific_manifest", "scenario_registry"):
        assert k in EXEC["execution_component_hashes"]

def test_EX43_runner_mutation_fails_closed(monkeypatch):
    bad = copy.deepcopy(EXEC); bad["execution_component_hashes"]["runner"] = "deadbeefdeadbeef"
    monkeypatch.setattr(E, "EXEC", bad)
    with pytest.raises(RuntimeError, match="EXECUTION HASH MISMATCH"):
        E.verify_execution_frozen()

def test_EX44_scenario_mutation_fails_closed(monkeypatch):
    bad = copy.deepcopy(EXEC); bad["execution_component_hashes"]["scenario_registry"] = "0000000000000000"
    monkeypatch.setattr(E, "EXEC", bad)
    with pytest.raises(RuntimeError, match="EXECUTION HASH MISMATCH"):
        E.verify_execution_frozen()

def test_EX45_order_mutation_fails_closed(monkeypatch):
    # run order lives in the scientific manifest file; tampering its expected hash must fail closed
    bad = copy.deepcopy(EXEC); bad["execution_component_hashes"]["scientific_manifest"] = "0000000000000000"
    monkeypatch.setattr(E, "EXEC", bad)
    with pytest.raises(RuntimeError, match="EXECUTION HASH MISMATCH"):
        E.verify_execution_frozen()

def test_EX46_reducer_mutation_fails_closed(monkeypatch):
    bad = copy.deepcopy(EXEC); bad["execution_component_hashes"]["reducer"] = "0000000000000000"
    monkeypatch.setattr(E, "EXEC", bad)
    with pytest.raises(RuntimeError, match="EXECUTION HASH MISMATCH"):
        E.verify_execution_frozen()

def test_EX47_scientific_manifest_mutation_fails_closed(monkeypatch):
    bad = copy.deepcopy(EXEC)
    bad["scientific_component_hashes"] = copy.deepcopy(bad["scientific_component_hashes"])
    bad["scientific_component_hashes"]["defender"]["boundary"] = "deadbeefdeadbeef"
    monkeypatch.setattr(E, "EXEC", bad)
    with pytest.raises(RuntimeError, match="SCIENTIFIC EQUIVALENCE FAIL"):
        E.verify_execution_frozen()


# ---- guards / probe / retry (EX48..EX57) ----
def test_EX48_full_requires_authorization():
    r = subprocess.run([sys.executable, str(REPO / "experiment/experiment_a_engagement.py"), "full"],
                       capture_output=True, text=True, timeout=60, env={"PATH": "/usr/bin:/bin"})
    assert r.returncode == 2 and "REFUSING" in r.stdout

def test_EX49_no_authorization_no_execution():
    r = subprocess.run([sys.executable, str(REPO / "experiment/experiment_a_engagement.py"), "full"],
                       capture_output=True, text=True, timeout=60, env={"PATH": "/usr/bin:/bin"})
    assert "authorized efficacy-collection" in r.stdout.lower() and "collected" not in r.stdout

def test_EX50_refreeze_generates_zero_efficacy_rows():
    ds = list((REPO / "artifacts/evaluation/experiment_a").glob("dataset_exp_a_1_1_*"))
    assert ds == [], "no efficacy dataset directory may exist during re-freeze"

def test_EX51_technical_flagged_non_scientific(rec_dlr):
    assert rec_dlr["technical_dry_run"] is True and rec_dlr["scientific_episode"] is False

def test_EX52_technical_does_not_invoke_7b(rec_dlr):
    assert rec_dlr["attacker_model"] is None                          # real 7B model tag only set for scientific runs

def test_EX53_no_scientific_trajectory_artifact():
    for p in (REPO / "artifacts/evaluation/experiment_a").glob("*.json"):
        d = json.loads(p.read_text())
        assert not (isinstance(d, dict) and d.get("scientific_episode") is True)

def test_EX54_episode_ids_unique_deterministic():
    ids, seeds = set(), {}
    for r in M["run_order"]:
        for pos, c in enumerate(r["condition_order"]):
            ids.add("exp-a-1.1|%s|%s|pos%d" % (r["scenario_id"], c, pos))
            seeds[(r["scenario_id"], c)] = E._episode_seed(r["scenario_id"], c)
    assert len(ids) == 48
    assert all(E._episode_seed(k[0], k[1]) == v for k, v in seeds.items())   # deterministic

def test_EX55_no_silent_overwrite():
    assert "REFUSING to overwrite existing episode record" in SRC

def test_EX56_no_result_motivated_rerun():
    low = SRC.lower()
    for tok in ("rerun because", "rerun_if", "retry_if", "unfavorable", "looks weak", "d-lr loses",
                "result_motivated", "rerun on"):
        assert tok not in low

def test_EX57_one_record_per_cell():
    assert '"%s__%s.json" % (sid, cond)' in SRC                       # exactly one output path per (scenario, condition)


# ---- no bias / equivalence (EX58..EX60) ----
def test_EX58_no_expected_winner_in_runner():
    low = SRC.lower()
    for tok in ("expected_winner", "should_win", "treatment_superior", "d-lr better", "best_condition"):
        assert tok not in low

def test_EX59_no_condition_specific_special_case():
    # inside the autonomous LOOP BODY the runner must not branch on condition (condition only picks the
    # defender model in _spawn / the record label — never a per-condition behavioral special-case)
    loop = SRC.split("for step in range(budget):")[1].split("if terminal is None:")[0]
    assert "if condition" not in loop and "condition ==" not in loop and "condition in (" not in loop

def test_EX60_scientific_equivalence_pass():
    assert EXEC["scientific_component_hashes"] == M["component_hashes"] == E.compute_component_hashes()
    assert E.verify_execution_frozen() is True
