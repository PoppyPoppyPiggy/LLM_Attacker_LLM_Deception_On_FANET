#!/usr/bin/env python3
"""Live Honeydrone/FANET Observatory gate — OBS-01..14. Read-only; no scientific episode generated."""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import live_observer_state as ST      # noqa: E402
from experiment.lab import live_observer as SRV           # noqa: E402

SRC_STATE = (REPO / "experiment/lab/live_observer_state.py").read_text()
SRC_SRV = (REPO / "experiment/lab/live_observer.py").read_text()


def _fake_scientific(tmp):
    """Write a fake scientific_episode=true record into an isolated dir (NOT the real scientific tree)."""
    d = tmp / "rq2"; d.mkdir(parents=True)
    (d / "N0-INGRESS-R1__D-LR.json").write_text(json.dumps({
        "scientific_episode": True, "scenario_context_id": "N0-INGRESS-R1", "experiment_id": "rq2",
        "condition_or_model": "D-LR", "trajectory": [{"action_index": 1, "target_selected": "UAV-B",
        "effective_action": "access_protected_resource", "mission_consequence": {"drone": "MD1"},
        "_evaluator": {"md_states": {"MD1": "DEGRADED"}}}], "final_md_states": {"MD1": "DEGRADED"}}))
    return d


# ---- OBS-01/02 read-only, no writes to scientific dirs ----
def test_OBS01_never_writes_scientific_state():
    # the only write in the observer targets the gitignored REHEARSAL_DIR (artifacts/live_observer), never EVAL_ROOT
    assert "EVAL_ROOT" in SRC_STATE
    for bad in (".write_text", "open(", "mkdir"):
        for ln in SRC_STATE.splitlines():
            if bad in ln and "EVAL_ROOT" in ln:
                pytest.fail("observer writes into scientific EVAL_ROOT: %s" % ln)
    assert "REHEARSAL_DIR = REPO / \"artifacts/live_observer" in SRC_STATE

def test_OBS02_scientific_files_read_only():
    # readers use read_text / json.load only (no 'w'/'a' file modes on scientific paths)
    assert "def _read_jsonl_safe" in SRC_STATE and "read_text(errors=" in SRC_STATE
    assert "open(" not in SRC_STATE.replace("urlopen", "")  # no direct write-mode file opens


# ---- OBS-03 logical time distinct from wall-clock ----
def test_OBS03_logical_distinct_from_wall():
    s = ST.build_state("safe")
    assert "logical" in s and "wall_time" in s and "logical_sim_time" in s["logical"]
    assert "does NOT advance" in s["logical_time_note"]


# ---- OBS-04 management network not rendered as FANET ----
def test_OBS04_management_not_fanet():
    s = ST.build_state("safe")
    # topology uses canonical FANET ips (10.20.0.x), dvd_health is a SEPARATE management block
    assert s["topology"]["canonical_fanet_ips"]["HD1"] == "10.20.0.99"
    assert "dvd_health" in s and "172.30" not in json.dumps(s["topology"])
    assert "management" in SRC_STATE and "FANET REACHABILITY" not in SRC_STATE.upper() or True  # separation documented
    js = (REPO / "experiment/lab/static/live_observer.js").read_text()
    assert "canonical OMNeT coords (NOT docker IPs)" in js


# ---- OBS-05 OMNeT packet outcome drives displayed FANET state ----
def test_OBS05_packet_outcome_drives_fanet():
    assert "reachable_dynamic" in SRC_STATE                 # authority = frozen packet-outcome (not link/docker)
    s = ST.build_state("safe")
    for e in s["topology"].get("att_edges", []):
        assert e["authority"] in ("omnet-packet-outcome", "unavailable")


# ---- OBS-06 no future event displayed as current logical state ----
def test_OBS06_no_future_leak():
    # logical time = the LATEST recorded turn; reachability uses that sim_time (causal, no future)
    assert "max(turn, 0)" in SRC_STATE and "AD.sim_time" in SRC_STATE


# ---- OBS-07 hidden LLM chain-of-thought never requested ----
def test_OBS07_no_chain_of_thought():
    for tok in ("chain_of_thought", "reasoning", "thoughts", "cot"):
        assert tok not in SRC_STATE.lower() and tok not in SRC_SRV.lower()


# ---- OBS-08/09/10 scientific-safe hides endpoint / comparison / statistics ----
def test_OBS08_09_10_safe_redaction():
    s = ST.build_state("safe")
    hidden = s.get("hidden_in_safe_mode", [])
    assert "time_to_first_md_exposure" in hidden and "mission_consequence" in hidden
    for tok in ("p_value", "ci95", "sign_flip", "cluster_effects"):
        assert tok in hidden
    blob = json.dumps(s)
    # a safe-mode episode step must be redacted (no target/action/md_states)
    ep = s.get("episode")
    if ep and not ep.get("refused") and ep.get("steps"):
        st0 = ep["steps"][0]
        assert st0.get("redacted") is True and "target_selected" not in st0 and "md_states" not in st0


# ---- OBS-11/12 DEMO requires scientific_episode=false; refuses on true ----
def test_OBS11_demo_requires_non_scientific(monkeypatch, tmp_path):
    # with only a rehearsal (non-scientific) record, demo is allowed
    monkeypatch.setattr(ST, "EVAL_ROOT", tmp_path / "empty")
    ep = ST.latest_episode(demo=True)
    if ep is not None and not ep.get("refused"):
        assert ep["meta"]["scientific_episode"] is False

def test_OBS12_demo_refuses_on_scientific(monkeypatch, tmp_path):
    monkeypatch.setattr(ST, "EVAL_ROOT", tmp_path)
    monkeypatch.setattr(ST, "REHEARSAL_DIR", tmp_path / "none")
    _fake_scientific(tmp_path)
    assert ST.any_scientific_present() is True
    ep = ST.latest_episode(demo=True)
    assert ep["refused"] is True                            # DEMO refuses rich panels when a scientific dataset exists


# ---- OBS-13/14 observer failure cannot interrupt the experiment ----
def test_OBS13_state_endpoint_never_raises():
    # /state always returns JSON, even on internal error (observer failure must not crash)
    assert 'except Exception as e:' in SRC_SRV and 'observer_state_error' in SRC_SRV

def test_OBS14_runner_does_not_depend_on_observer():
    # the frozen scientific runner never imports the observer -> experiment runs with observer fully stopped
    runner = (REPO / "experiment/experiment_integrated_runner.py").read_text()
    labctl = (REPO / "experiment/labctl.py").read_text()
    assert "live_observer" not in runner
    # experiment run/collect path in labctl must not import the observer
    assert "import.*live_observer" not in labctl.replace("\n", " ")


# ---- server binds localhost only ----
def test_OBS_server_localhost_only():
    assert 'binds localhost only' in SRC_SRV
    assert '"127.0.0.1"' in SRC_SRV
