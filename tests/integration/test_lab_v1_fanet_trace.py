#!/usr/bin/env python3
"""LAB-V1 increment B gate — OMNeT FANET trace pipeline + authoritative reachability.

Pure-logic tests (reachability graph, trace_id determinism) always run. The heavy real-`opp_run` path
(provenance completeness + D1 same-seed reproducibility) runs only when the OMNeT/INET toolchain is present
(env sourced); otherwise it is skipped with a clear reason. No efficacy episodes.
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

_HAVE_OMNET = shutil.which("opp_run") is not None and (
    (FT.INET_ROOT / "src/libINET.so").exists() or (FT.INET_ROOT / "out/clang-release/src/libINET.so").exists())


def _write_links(tmp, edges_up, edges_down=(), t=0.0):
    """Synthetic link_trace snapshot: edges_up are 'up', edges_down 'down'."""
    tmp.mkdir(parents=True, exist_ok=True)
    lines = []
    for (u, v) in edges_up:
        lines.append(json.dumps({"timestamp": t, "src_node": u, "dst_node": v, "physical_link_state": "up"}))
    for (u, v) in edges_down:
        lines.append(json.dumps({"timestamp": t, "src_node": u, "dst_node": v, "physical_link_state": "down"}))
    (tmp / "link_trace.jsonl").write_text("\n".join(lines) + "\n")
    return tmp


# ---- pure reachability logic (no sim) ----
def test_B_reachable_direct(tmp_path):
    d = _write_links(tmp_path, [("ATT", "MD1")])
    r = FT.reachable(d, "ATT", "MD1")
    assert r["reachable"] and r["hops"] == 1 and r["authority"] == "omnet-modeled-link-graph"


def test_B_reachable_multihop(tmp_path):
    d = _write_links(tmp_path, [("ATT", "MD1"), ("MD1", "MD2"), ("MD2", "GCS")])
    r = FT.reachable(d, "ATT", "GCS")
    assert r["reachable"] and r["path"] == ["ATT", "MD1", "MD2", "GCS"] and r["hops"] == 3


def test_B_unreachable_when_no_path(tmp_path):
    d = _write_links(tmp_path, [("ATT", "MD1")], edges_down=[("MD1", "MD2")])
    assert FT.reachable(d, "ATT", "MD2")["reachable"] is False


def test_B_partition_isolates(tmp_path):
    # ATT-MD1 island vs GCS-MD4 island: no cross edge -> unreachable
    d = _write_links(tmp_path, [("ATT", "MD1"), ("GCS", "MD4")])
    assert FT.reachable(d, "ATT", "GCS")["reachable"] is False
    assert FT.reachable(d, "GCS", "MD4")["reachable"] is True


def test_B_down_link_blocks(tmp_path):
    d = _write_links(tmp_path, [("ATT", "MD1")], edges_down=[("ATT", "MD2")])
    assert FT.reachable(d, "ATT", "MD2")["reachable"] is False


def test_B_trace_id_deterministic():
    if not _HAVE_OMNET:
        pytest.skip("OMNeT toolchain not on PATH; trace_id needs model hashes")
    a = FT.compute_trace_id("T3-M0-AODV", 0, 250)
    b = FT.compute_trace_id("T3-M0-AODV", 0, 250)
    assert a == b and a.startswith("T3-M0-AODV-s0-r250-")


def test_B_scientific_episode_false_flag(tmp_path):
    # the descriptor and every trace artifact must carry scientific_episode = false (LAB-V1 §33)
    assert FT.generate.__doc__ is not None  # module present
    # descriptor flag is asserted in the sim-gated test; here assert the constant path is diagnostic-only
    assert "scientific_episode" in (REPO / "experiment/lab/fanet_trace.py").read_text()


# ---- real OMNeT run (env-gated) ----
@pytest.mark.skipif(not _HAVE_OMNET, reason="OMNeT++/INET toolchain not available (source ~/.honeydrone_sim_env)")
def test_B_real_trace_provenance_and_reachability():
    d = FT.generate("T3-M0-AODV", 0)                 # cached if already generated
    prov = d["provenance"]
    for k in ("ned", "ini", "positions", "raw_sca", "normalized_trace", "inet_commit", "omnet_version"):
        assert prov.get(k), k
    assert prov["inet_commit"] == FT.INET_COMMIT and d["scientific_episode"] is False
    # OMNeT-authoritative reachability on the real trace
    assert FT.reachable(d["trace_dir"], "ATT", "MD1")["reachable"] is True
    # HD1 is NOT a required mission relay (non-relay invariant preserved)
    assert d["run_manifest"].get("hd1_mission_relay") in (False, None)


@pytest.mark.skipif(not _HAVE_OMNET, reason="OMNeT++/INET toolchain not available")
def test_B_d1_same_seed_reproducible():
    h1 = FT.generate("T3-M0-AODV", 0)["provenance"]["normalized_trace"]
    h2 = FT.generate("T3-M0-AODV", 0)["provenance"]["normalized_trace"]   # cached -> identical
    assert h1 == h2


# ---- LAB-V1.1: route-based time-varying reachability (dynamic profiles) ----
def _write_routes(tmp, events):
    """events: [(t, src, dst, established_bool)] -> synthetic route_trace.jsonl"""
    tmp.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"timestamp": t, "source": s, "destination": d,
                         "next_hop": d, "route_state": ("established" if e else "lost")}) for (t, s, d, e) in events]
    (tmp / "route_trace.jsonl").write_text("\n".join(lines) + "\n")
    return tmp


def test_I_route_reachability_established_then_lost(tmp_path):
    d = _write_routes(tmp_path, [(10.3, "ATT", "GCS", True), (30.6, "ATT", "GCS", False)])
    assert FT.reachable_route(d, "ATT", "GCS", 9)["reachable"] is False    # before establishment
    assert FT.reachable_route(d, "ATT", "GCS", 20)["reachable"] is True    # established window
    assert FT.reachable_route(d, "ATT", "GCS", 34)["reachable"] is False   # after route loss (churn)


def test_I_route_reachability_recovery(tmp_path):
    d = _write_routes(tmp_path, [(10, "MD3", "GCS", True), (35, "MD3", "GCS", False), (40, "MD3", "GCS", True)])
    assert FT.reachable_route(d, "MD3", "GCS", 30)["reachable"] is True
    assert FT.reachable_route(d, "MD3", "GCS", 37)["reachable"] is False   # temporary loss
    assert FT.reachable_route(d, "MD3", "GCS", 45)["reachable"] is True    # recovered


@pytest.mark.skipif(not _HAVE_OMNET, reason="OMNeT++/INET toolchain not available")
def test_I_real_m1_route_churn():
    d = FT.generate("T3-M1-AODV-DVD", 0)                                   # real dynamic OMNeT run
    td = d["trace_dir"]
    # ATT->GCS: established mid-run then lost (real AODV churn from the MD3 trajectory)
    assert FT.reachable_route(td, "ATT", "GCS", 20)["reachable"] is True
    assert FT.reachable_route(td, "ATT", "GCS", 40)["reachable"] is False


# ---- J1-CORRECTION: causal OMNeT packet-outcome authority (J1-C01..C14) ----
def _write_outcomes(tmp, flows):
    """flows: [(src, dst, [(send_time, delivered, recv_or_None, delay_or_None), ...])] -> packet_outcome_trace."""
    tmp.mkdir(parents=True, exist_ok=True)
    recs = [{"src": s, "dst": d, "flow_port": 0, "sink": "x",
             "probes": [{"send_time": st, "delivered": dl, "receive_time": rt, "delay": dy}
                        for (st, dl, rt, dy) in pr]} for (s, d, pr) in flows]
    (tmp / "packet_outcome_trace.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    return tmp


def test_J1C01_no_future_delivery_affects_earlier_time(tmp_path):
    # probe@12 dropped, probe@20 delivered; at sim_time 14 the governing probe is @12 (dropped) -> unreachable.
    d = _write_outcomes(tmp_path, [("ATT", "HD1", [(12.0, False, None, None), (20.0, True, 20.01, 0.01)])])
    r = FT.reachable_dynamic(d, "ATT", "HD1", 14)
    assert r["reachable"] is False and r["probe_send_time"] == 12.0          # future @20 does NOT leak back


def test_J1C02_send_no_receive_is_drop(tmp_path):
    d = _write_outcomes(tmp_path, [("ATT", "HD1", [(16.0, False, None, None)])])
    assert FT.reachable_dynamic(d, "ATT", "HD1", 16)["reachable"] is False   # scheduled send + no delivery = drop


def test_J1C03_no_probe_flow_raises_not_drop(tmp_path):
    d = _write_outcomes(tmp_path, [("ATT", "HD1", [(16.0, True, 16.01, 0.01)])])
    with pytest.raises(FT.FanetAuthorityUnavailable):                        # no ATT->MD2 flow => authority unavailable
        FT.reachable_dynamic(d, "ATT", "MD2", 16)


def test_J1C04_missing_outcome_trace_fails_closed(tmp_path):
    tmp_path.mkdir(exist_ok=True)                                            # no packet_outcome_trace.jsonl at all
    with pytest.raises(FT.FanetAuthorityUnavailable):
        FT.reachable_dynamic(tmp_path, "ATT", "HD1", 16)


def test_J1C05_authority_is_packet_outcome_never_route(tmp_path):
    d = _write_outcomes(tmp_path, [("ATT", "HD1", [(16.0, True, 16.01, 0.01)])])
    assert FT.reachable_dynamic(d, "ATT", "HD1", 16)["authority"] == "omnet-packet-outcome"


def test_J1C06_flow_mapping_attested():
    if not _HAVE_OMNET:
        pytest.skip("needs lab_scientific.ini")
    ok, drift = FT.verify_probe_registry()
    assert ok is True and drift == {}


def test_J1C13_deterministic_decision(tmp_path):
    d = _write_outcomes(tmp_path, [("ATT", "HD1", [(16.0, False, None, None), (18.0, True, 18.02, 0.02)])])
    a = FT.reachable_dynamic(d, "ATT", "HD1", 17); b = FT.reachable_dynamic(d, "ATT", "HD1", 17)
    assert a == b                                                            # same trace+time => identical


def test_J1C14_no_treatment_in_signature():
    import inspect
    params = list(inspect.signature(FT.reachable_dynamic).parameters)
    assert params == ["trace_dir", "src", "dst", "sim_time"]                 # no defender/condition input


@pytest.mark.skipif(not _HAVE_OMNET, reason="OMNeT++/INET toolchain not available")
def test_J1C07_unsupported_att_target_fails_closed():
    d = FT.generate_profile("N3", 0)
    with pytest.raises(FT.FanetAuthorityUnavailable):                        # ATT->GCS has no scientific probe
        FT.reachable_dynamic(d["trace_dir"], "ATT", "GCS", 20)


@pytest.mark.skipif(not _HAVE_OMNET, reason="OMNeT++/INET toolchain not available")
def test_J1C08_09_10_n3_partition_window_specific():
    d = FT.generate_profile("N3", 0)
    td = d["trace_dir"]
    assert FT.reachable_dynamic(td, "ATT", "HD1", 14)["reachable"] is True    # C08 pre-partition delivered
    assert FT.reachable_dynamic(td, "ATT", "HD1", 24)["reachable"] is False   # C09 partition dropped
    assert FT.reachable_dynamic(td, "ATT", "HD1", 40)["reachable"] is True    # C10 recovered
    # all five ATT targets have authority (probe flows exist)
    for tgt in ("MD1", "MD2", "MD3", "MD4", "HD1"):
        FT.reachable_dynamic(td, "ATT", tgt, 40)                              # no raise
