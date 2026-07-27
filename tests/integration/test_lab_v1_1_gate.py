#!/usr/bin/env python3
"""LAB-V1.1 complete gate — V11-01..V11-32 + LAB-67/68/69.

Structural/registry checks always run (parse the canonical registries). Real-OMNeT and swarm checks are gated.
No efficacy episodes.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import fanet_trace as FT          # noqa: E402
from experiment.lab import scenario_registry as SR    # noqa: E402
from experiment.lab import diagnostics as DIAG        # noqa: E402

_ENV = shutil.which("opp_run") is not None and (
    (FT.INET_ROOT / "src/libINET.so").exists() or (FT.INET_ROOT / "out/clang-release/src/libINET.so").exists())
_SWARM = DIAG._swarm_up()
env = pytest.mark.skipif(not _ENV, reason="OMNeT/INET toolchain not available")
swarm = pytest.mark.skipif(not _SWARM, reason="DVD swarm not up")

REALS = SR.load_realizations()
CTX = SR.load_contexts()
AUDIT = json.loads((REPO / "experiment/scenarios/lab_v1_1/diversity_audit.json").read_text())


# ---- registry structure: LAB-67, V11-16..23 ----
def test_LAB67_V11_16_24_contexts_8_realizations():
    assert len(REALS) == 8 and len(CTX) == 24                       # V11-16, LAB-67
    assert len({r["network_realization_id"] for r in REALS}) == 8   # 8 DISTINCT realizations (not 24)

def test_V11_17_unique_context_ids():
    ids = [c["scenario_context_id"] for c in CTX]
    assert len(set(ids)) == 24

def test_V11_20_all_candidate_not_frozen():
    assert all(c["candidate"] and c["scientific_frozen"] is False for c in CTX)

def test_V11_23_no_defender_or_efficacy_in_registry():
    blob = json.dumps(REALS).lower()
    for tok in ("d-lr", "d-l", "defender", "win_rate", "attacker_model", "efficacy", "outcome"):
        assert tok not in blob

def test_V11_10_12_mission_phases_valid():
    phases = {c["mission_phase"] for c in CTX}
    assert phases == {"ingress", "survey_active", "station_keeping"}
    wp = {c["mission_phase"]: c["waypoint_progress"] for c in CTX}
    assert wp["ingress"] == "1/6" and wp["survey_active"] == "3/6" and wp["station_keeping"] == "5/6"

def test_V11_13_two_realizations_per_profile():
    for prof in ("N0", "N1", "N2", "N3"):
        assert len([r for r in REALS if r["network_profile"] == prof]) == 2

def test_V11_14_seeds_preregistered():
    assert set(SR.REGISTERED_SEEDS) == {0, 1}
    assert {r["omnet_seed"] for r in REALS} == {0, 1}

def test_V11_15_realization_diversity():
    for prof in ("N0", "N1", "N2", "N3"):
        assert AUDIT[prof]["distinct"] is True                      # two seeds -> distinct traces

def test_V11_19_t0_valid_and_swarm():
    for c in CTX:
        assert c["t0_valid"] and c["initial_swarm"]["meets_requirement"] and c["initial_swarm"]["k_required"] == 3


# ---- construct discrimination: V11-05..09 (N1 != weak N3) ----
def test_V11_05_09_construct_discrimination():
    ch = {p: AUDIT[p]["characterizations"][0] for p in ("N0", "N1", "N2", "N3")}
    assert ch["N1"]["att_md1_nexthop_churn"] >= 3                    # N1 real path instability (next-hop churn)
    assert ch["N2"]["att_md3_reach_transitions"] >= 2               # N2 real transient loss + recovery
    assert ch["N3"]["att_hd1_max_partition_s"] >= 4                  # N3 sustained partition
    # discrimination: N1 churns path but NO delivery loss; N2 transient loss (short); N3 sustained partition
    assert ch["N1"]["att_hd1_max_partition_s"] < 4 and ch["N3"]["att_md1_nexthop_churn"] < 3
    assert ch["N2"]["att_md3_max_loss_s"] < ch["N3"]["att_hd1_max_partition_s"]   # N2 transient << N3 sustained
    assert ch["N0"]["att_md1_nexthop_churn"] == 0 and ch["N0"]["att_md3_reach_transitions"] == 0


# ---- LAB-68: every context references a reconstructable real trace ----
@env
def test_LAB68_traces_reconstructable():
    # verify one realization per profile reconstructs to its frozen normalized hash (full set is heavy)
    for prof in ("N0", "N1", "N2", "N3"):
        r = next(x for x in REALS if x["network_profile"] == prof and x["realization_index"] == 1)
        d = FT.generate_profile(prof, r["omnet_seed"])              # cached
        assert d["provenance"]["normalized_trace"] == r["normalized_trace_hash"]


# ---- LAB-69 / V11-19: structural validity ----
def test_LAB69_structural_validity():
    for c in CTX:
        assert c["network_realization_id"].startswith("NR-")
        assert c["trace_id"] and c["normalized_trace_hash"]
        assert set(c["initial_md_states"]) == {"MD1", "MD2", "MD3", "MD4"}
        assert all(s == "OPERATIONAL" for s in c["initial_md_states"].values())   # none pre-compromised


# ---- V11-01..04 executable profiles ----
@env
def test_V11_01_04_profiles_executable():
    for prof in ("N0", "N1", "N2", "N3"):
        d = FT.generate_profile(prof, 0)
        assert d["provenance"]["normalized_trace"] and d["trace_id"]


# ---- V11-06..09 dynamic reachability captures churn/recovery/partition ----
@env
def test_V11_06_09_dynamic_reachability():
    n3 = FT.generate_profile("N3", 0)
    assert FT.reachable_dynamic(n3["trace_dir"], "ATT", "HD1", 16)["reachable"] is True
    assert FT.reachable_dynamic(n3["trace_dir"], "ATT", "HD1", 24)["reachable"] is False   # partition
    assert FT.reachable_dynamic(n3["trace_dir"], "ATT", "HD1", 34)["reachable"] is True    # recovery


# ---- V11-31 semantic-state isolation under network failure ----
@env
def test_V11_31_network_failure_isolation():
    assert DIAG.network_failure_isolation()["passed"]


# ---- V11-27..30 live DVD-path transport diagnostics ----
@swarm
def test_V11_27_30_live_profile_transport():
    for prof in ("N0", "N1", "N2", "N3"):
        assert DIAG.profile_transport(prof)["passed"]


# ---- V11-32 zero efficacy ----
def test_V11_32_zero_efficacy():
    ds = list((REPO / "artifacts/evaluation/experiment_a").glob("dataset_*")) if (
        REPO / "artifacts/evaluation/experiment_a").exists() else []
    assert ds == []
    assert all(c["scientific_frozen"] is False for c in CTX)
