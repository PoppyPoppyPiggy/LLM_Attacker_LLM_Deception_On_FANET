#!/usr/bin/env python3
"""LAB-V1 increment C gate — DVD-derived multi-UAV runtime wrapper.

Pure wrapper-generation tests always run (compose shape, unique identities, management!=FANET, GCS modeled).
The live-container checks run only when the lab swarm is already up (`labctl dvd up`); otherwise skipped so the
regression suite never forces a heavy 5-container bring-up. No efficacy episodes.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import dvd_runtime as DR          # noqa: E402

NODES = ("MD1", "MD2", "MD3", "MD4", "HD1")


def test_C_five_dvd_nodes_plus_modeled_gcs():
    assert set(DR.NODES) == set(NODES)
    assert DR.GCS["node"] == "GCS" and "MODELED" in DR.GCS["runtime"]


def test_C_uses_pristine_dvd_image():
    assert DR.COMPANION_IMAGE.startswith("n1ckaleks/damn-vulnerable-drone-companion-computer-lite")


def test_C_unique_identities():
    for field in ("mgmt_ip", "host_port", "ros_domain", "fanet_ip"):
        vals = [DR.NODES[n][field] for n in NODES]
        assert len(set(vals)) == len(vals), field


def test_C_fanet_ips_are_canonical():
    assert DR.NODES["HD1"]["fanet_ip"] == "10.20.0.99" and DR.NODES["MD1"]["fanet_ip"] == "10.20.0.11"
    assert DR.GCS["fanet_ip"] == "10.20.0.1"


def test_C_management_bridge_is_not_fanet():
    # docker management subnet must be disjoint from the OMNeT FANET 10.20.0.x identity space (§16)
    assert DR.MGMT_SUBNET.startswith("172.30.") and not DR.MGMT_SUBNET.startswith("10.20.")
    for n in NODES:
        assert DR.NODES[n]["mgmt_ip"].startswith("172.30.")


def test_C_compose_renders_five_services():
    p = DR.render_compose()
    doc = pathlib.Path(p).read_text()
    for n in NODES:
        assert "hd-lab-%s" % n.lower() in doc
    assert "privileged: true" in doc and DR.MGMT_NET in doc
    assert "GENERATED" in doc and "MANAGEMENT ONLY" in doc


def test_C_hd1_is_deception_role_evaluator_only():
    assert DR.NODES["HD1"]["role"] == "deception"
    # evaluator-only role truth must not leak into the container's attacker-visible env (compose has no role env)
    doc = pathlib.Path(DR.render_compose()).read_text()
    assert "honeytoken" not in doc.lower() and "is_decoy" not in doc.lower()


def test_C_runtime_table_provenance():
    rows = DR.runtime_table()
    md = {r["node"]: r for r in rows}
    assert md["MD1"]["runtime_class"] == "REAL DVD-derived"
    assert md["GCS"]["runtime_class"].startswith("MODELED")
    for n in NODES:
        assert md[n]["dvd_origin"] == DR.COMPANION_IMAGE


# ---- live (only if the swarm is already up) ----
def _running():
    try:
        st = DR.status()
        return all(st[n]["running"] for n in NODES)
    except Exception:  # noqa: BLE001
        return False


@pytest.mark.skipif(not _running(), reason="lab swarm not up (run `labctl dvd up`)")
def test_C_live_cyber_surfaces_serve():
    st = DR.status()
    for n in NODES:
        assert st[n]["running"] and st[n]["cyber_surface_http"] in (200, 302, 401, 403)
        assert st[n]["mgmt_endpoint"].startswith("127.0.0.1:")
