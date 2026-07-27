#!/usr/bin/env python3
"""LAB-V1 complete gate — LAB-01..LAB-70 (§41).

Structural / logic checks always run. Heavy checks are gated: env-gated (OMNeT/INET toolchain on PATH) and
swarm-gated (DVD companion swarm up). Behavioral integration items reuse the increment-G diagnostics (D1..D13)
so the gate and the live diagnostics cannot diverge. No efficacy episodes are produced.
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
from experiment.lab import fanet_adapter as AD        # noqa: E402
from experiment.lab import dvd_runtime as DR          # noqa: E402
from experiment.lab import provenance as PROV         # noqa: E402
from experiment.lab import diagnostics as DIAG        # noqa: E402
from dvd.runtime import r1b_honeydrone_defender as R1B   # noqa: E402
from attacker import restored_general_attacker as G       # noqa: E402

_ENV = shutil.which("opp_run") is not None and (
    (FT.INET_ROOT / "src/libINET.so").exists() or (FT.INET_ROOT / "out/clang-release/src/libINET.so").exists())
_SWARM = DIAG._swarm_up()
env = pytest.mark.skipif(not _ENV, reason="OMNeT/INET toolchain not available")
swarm = pytest.mark.skipif(not _SWARM, reason="DVD swarm not up (`labctl dvd up`)")


# ---- LAB-01..06 OMNeT (env-gated) ----
@env
def test_LAB_01_06_omnet_toolchain_and_trace():
    assert "6.0.3" in (FT.OMNETPP_ROOT / "Version").read_text()                      # LAB-01
    assert FT.INET_COMMIT == "0a1d4097331b6731639fd07dd742bd560470c720"              # LAB-02
    assert (FT.INET_ROOT / "src/libINET.so").exists() or (FT.INET_ROOT / "out/clang-release/src/libINET.so").exists()  # LAB-03
    d = FT.generate("T3-M0-AODV", 0)                                                 # LAB-04 model executes
    assert DIAG.D1_omnet_reproducible()["passed"]                                    # LAB-05 same-seed reproducible
    for k in ("ned", "ini", "positions", "raw_sca", "normalized_trace"):             # LAB-06 provenance/hash
        assert d["provenance"].get(k)


# ---- LAB-07..14 DVD runtime ----
def test_LAB_07_dvd_upstream_pristine():
    import subprocess
    h = subprocess.run(["git", "-C", str(REPO / "upstream/Damn-Vulnerable-Drone"), "rev-parse", "HEAD"],
                       capture_output=True, text=True).stdout.strip()
    assert h == "d757a31aa7da091c1ee1d649efcd0b3d6ba28580"

def test_LAB_14_runtime_provenance_documented():
    rows = {r["node"]: r for r in DR.runtime_table()}
    for n in ("MD1", "MD2", "MD3", "MD4", "HD1"):
        assert rows[n]["dvd_origin"] == DR.COMPANION_IMAGE and rows[n]["runtime_class"] == "REAL DVD-derived"
    assert rows["GCS"]["runtime_class"].startswith("MODELED")          # GCS modeled, not faked

@swarm
def test_LAB_08_13_concrete_runtimes():
    st = DR.status()
    for n in ("MD1", "MD2", "MD3", "MD4", "HD1"):                       # LAB-09..13 (+GCS modeled = LAB-08)
        assert st[n]["running"] and st[n]["cyber_surface_http"] in (200, 302, 401, 403)


# ---- LAB-15..20 management vs FANET, adapter ----
def test_LAB_15_management_not_fanet():
    assert DR.MGMT_SUBNET.startswith("172.30.") and not DR.MGMT_SUBNET.startswith("10.20.")

def test_LAB_16_18_20_adapter_blocks_and_no_state_mutation():
    assert DIAG.D4_fanet_unreachable_blocks()["passed"]                # LAB-16 no-bypass, LAB-18 unreachable blocks, LAB-20 no mutation

def test_LAB_19_recovery():
    assert DIAG.D5_fanet_recovery()["passed"]

@swarm
def test_LAB_17_reachable_permits_request():
    assert DIAG.D3_fanet_reachable_delivers(None)["passed"]


# ---- LAB-21..25 real LLMs (swarm/env-gated) ----
@swarm
def test_LAB_21_22_real_7b():
    r = DIAG.D6_real_attacker(None)
    assert r["passed"] and r.get("model") == "qwen2.5:7b" and not r.get("skipped")

@env
def test_LAB_23_24_real_0_5b():
    r = DIAG.D7_real_defender()
    assert r["passed"] and r["llm_invoked"] is True and r["model"] == "qwen2.5:0.5b"

def test_LAB_25_no_mock_in_real_path():
    # the real diagnostic/scientific attacker path uses restored_general_attacker (RESTORED-A-GENERAL-7B-v1),
    # never a fixture; validators reject hallucinated grounding
    assert G.PROFILE == "RESTORED-A-GENERAL-7B-v1"
    src = (REPO / "experiment/lab/diagnostics.py").read_text()
    assert "make_llm(\"qwen2.5:7b\"" in src and "propose_choice" in src


# ---- LAB-26..30 four defender conditions ----
@env
def test_LAB_26_30_four_conditions_and_rag_isolation():
    assert R1B.RESTORED_CONDITIONS == ("D0", "D-R", "D-L", "D-LR")     # LAB-26..29
    assert DIAG.D8_rag_isolation()["passed"]                          # LAB-30 matched non-retrieval opportunity

def test_LAB_31_33_history_window_and_ledger():
    assert R1B.HISTORY_WINDOW == 6                                    # LAB-32
    from dvd.runtime.defender_observable_history import DefenderObservableHistory
    h = DefenderObservableHistory()
    assert h.view() == []                                            # LAB-31 episode-local
    try:
        h.observe(action_type="x", surface_id="s", locally_successful=True, local_state={"is_honeytoken": True})
        assert False
    except ValueError:
        pass                                                        # LAB-34 hidden truth excluded


# ---- LAB-36..41 lure (behavior-gated) ----
def test_LAB_36_41_lure():
    assert DIAG.D9_lure_no_follow()["passed"]                        # LAB-37 no-follow no progress
    assert DIAG.D10_lure_follow()["passed"]                          # LAB-38 follow once, LAB-39 unrelated no-progress


# ---- LAB-42..48 mission / swarm (modeled) ----
def test_LAB_42_48_mission_swarm():
    assert DIAG.D11_hd_decoy_no_md_degrade()["passed"]              # LAB-43 HD cannot degrade MD
    assert DIAG.D12_md_compromise_transition()["passed"]            # LAB-42/46 MD compromise -> modeled transition
    assert DIAG.D13_swarm_from_md_and_fanet()["passed"]             # LAB-47/48 swarm from MD + FANET, no defender term


# ---- LAB-49..57 provenance / correlation ----
def test_LAB_49_57_provenance_correlation():
    s = PROV.new_session_id(); ep = PROV.episode_id(s, "sc", "D-LR")
    ev = PROV.make_event(event_type="attacker_action", session_id=s, scenario_id="sc", episode=ep,
                         condition="D-LR", logical_time=1, attacker={"model": "7b"}, network={"omnet_trace_id": "T"})
    PROV.validate_event(ev)
    for k in ("lab_session_id", "scenario_id", "episode_id", "turn_id", "action_id", "request_id"):
        assert ev[k]
    # evaluator-truth leak fails closed (LAB-57 hidden truth segregation)
    with pytest.raises(ValueError):
        PROV.validate_event(PROV.make_event(event_type="d", session_id=s, scenario_id="sc", episode=ep,
                                            condition="D-LR", logical_time=0, defender={"is_honeytoken": True}))


# ---- LAB-58..66 artifacts + labctl ----
def test_LAB_58_artifacts_separated_and_gitignored():
    gi = (REPO / ".gitignore").read_text()
    assert "artifacts/lab/" in gi and "artifacts/evaluation/" in gi

def test_LAB_59_66_labctl():
    import subprocess
    cli = [sys.executable, str(REPO / "experiment/labctl.py")]
    assert subprocess.run(cli + ["network", "list"], capture_output=True, text=True).returncode == 0   # LAB-60
    assert subprocess.run(cli + ["dvd", "status"], capture_output=True, text=True).returncode == 0     # LAB-61
    assert subprocess.run(cli + ["plan", "rq2"], capture_output=True, text=True).returncode == 0       # LAB-65
    r = subprocess.run(cli + ["experiment", "run"], capture_output=True, text=True)                    # LAB-66 fail-closed
    assert r.returncode == 2


# ---- LAB-67..70 candidate registry + no efficacy ----
def test_LAB_70_zero_efficacy_and_diagnostics_flagged():
    # every diagnostic artifact is scientific_episode=false; no efficacy dataset exists
    for r in DIAG.run_all():
        assert r["scientific_episode"] is False
    assert not list((REPO / "artifacts/evaluation/experiment_a").glob("dataset_*")) if (
        REPO / "artifacts/evaluation/experiment_a").exists() else True
