#!/usr/bin/env python3
"""LAB-V1 increment D gate — FANET trace runtime adapter (ADR 0033, §15/§16/§17).

Uses synthetic OMNeT link traces so the adapter logic is validated without a real sim; the live delivered-path
check runs only when the DVD swarm is up. No efficacy episodes.
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import fanet_adapter as AD          # noqa: E402
from experiment.lab import dvd_runtime as DR            # noqa: E402


def _trace(tmp, edges_up, edges_down=()):
    tmp.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"timestamp": 0.0, "src_node": u, "dst_node": v, "physical_link_state": "up"})
             for (u, v) in edges_up]
    lines += [json.dumps({"timestamp": 0.0, "src_node": u, "dst_node": v, "physical_link_state": "down"})
              for (u, v) in edges_down]
    (tmp / "link_trace.jsonl").write_text("\n".join(lines) + "\n")
    return {"trace_dir": str(tmp), "trace_id": "SYN-" + tmp.name}


# ---- ADR 0033 logical-time mapping ----
def test_D_sim_time_mapping():
    assert AD.sim_time(0) == 10.0 and AD.sim_time(3) == 16.0 and AD.sim_time(16) == 42.0
    assert AD.T0_CONVERGENCE_S == 10.0 and AD.STEP_DT_S == 2.0


# ---- §16: OMNeT-unreachable must NOT contact the DVD node even if healthy on management ----
def test_D_management_bypass_blocked(tmp_path):
    tr = _trace(tmp_path, [("ATT", "MD1")], edges_down=[("MD1", "HD1")])   # HD1 partitioned from ATT
    ad = AD.FanetAdapter(tr)
    called = {"n": 0}
    ad._contact_dvd_node = lambda node: (called.__setitem__("n", called["n"] + 1) or {"contacted": True})
    out = ad.scientific_transport("HD1", logical_time=0)
    assert out["outcome"] == "unreachable" and out["contacted_service"] is False
    assert called["n"] == 0, "DVD node must NOT be contacted when OMNeT says unreachable"


# ---- §17: unreachable yields transport failure only, no service response / no leak ----
def test_D_unreachable_transport_failure_only(tmp_path):
    tr = _trace(tmp_path, [("ATT", "MD1")], edges_down=[("ATT", "MD2")])
    out = AD.FanetAdapter(tr).scientific_transport("MD2", 0)
    assert out["transport"] == "timeout" and out["service_response"] is None
    blob = json.dumps(out).lower()
    for tok in ("honeytoken", "ground_truth", "route_cause", "partition_reason"):
        assert tok not in blob


# ---- reachable path DOES forward to the DVD node (contact attempted only because OMNeT permits) ----
def test_D_reachable_forwards_to_dvd(tmp_path):
    tr = _trace(tmp_path, [("ATT", "MD1"), ("MD1", "HD1")])
    ad = AD.FanetAdapter(tr)
    seen = {"node": None}
    ad._contact_dvd_node = lambda node: (seen.__setitem__("node", node) or
                                         {"contacted": True, "http_status": 200, "endpoint": "http://x"})
    out = ad.scientific_transport("HD1", 0)
    assert out["reachable"] is True and out["outcome"] == "delivered" and out["contacted_service"] is True
    assert seen["node"] == "HD1" and out["service_response"]["http_status"] == 200


def test_D_provenance_fields(tmp_path):
    tr = _trace(tmp_path, [("ATT", "MD1")])
    out = AD.FanetAdapter(tr).scientific_transport("MD1", 5)
    for k in ("src", "dst", "logical_time", "sim_time", "omnet_trace_id", "authority", "scientific_episode"):
        assert k in out
    assert out["logical_time"] == 5 and out["sim_time"] == AD.sim_time(5) and out["scientific_episode"] is False


# ---- live delivered path (only if the DVD swarm is up) ----
def _swarm_up():
    try:
        st = DR.status()
        return all(st[n]["running"] for n in ("MD1", "HD1"))
    except Exception:  # noqa: BLE001
        return False


@pytest.mark.skipif(not _swarm_up(), reason="DVD swarm not up (`labctl dvd up`)")
def test_D_live_delivered_to_real_dvd(tmp_path):
    tr = _trace(tmp_path, [("ATT", "HD1")])
    out = AD.FanetAdapter(tr).scientific_transport("HD1", 0)
    assert out["outcome"] == "delivered" and out["contacted_service"] is True
    assert out["service_response"]["http_status"] in (200, 302, 401, 403)
