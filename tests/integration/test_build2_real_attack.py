"""BUILD-2 real-network attack + independent verification — integration.

Skipped unless HD_INTEGRATION=1 (needs the running swarm with hd1 router up for parity, and
a docker engine to launch the attacker container). Proves, over the REAL network:
  * the attacker container participates on bootstrap-mgmt and discovers the drones;
  * MD vs HD surface parity (both expose :3000 and :5760);
  * a real param injection changes the MD FC (pre != post), verified on an INDEPENDENT channel;
  * the same injection on the honeydrone changes the HD FC too, but is classified as a decoy
    compromise (mission_critical False) — HD is a real drone with zero mission loss;
  * every injection is reverted.
Run:  HD_INTEGRATION=1 python -m pytest -q tests/integration/test_build2_real_attack.py
"""
import os

import pytest

from honeydrone.attacker.network_executor import NetworkExecutor
from honeydrone.evaluator import classify, groundtruth, verify

pytestmark = pytest.mark.skipif(
    os.environ.get("HD_INTEGRATION") != "1", reason="real-network integration (docker + swarm)")


@pytest.fixture(scope="module")
def env():
    gt = groundtruth.build()
    ex = NetworkExecutor(attacker="build2-test-attacker")
    ex.ensure_attacker()
    yield gt, ex
    ex.teardown()


def _pick(gt, disc, mission_critical):
    ips = {h["ip"] for h in disc["hosts"] if 5760 in h["open_ports"]}
    return next(ip for ip, m in gt.items()
               if m["mission_critical"] is mission_critical and ip in ips)


def test_attacker_on_real_network_discovers_all_drones(env):
    gt, ex = env
    assert ex.attacker_ip and ex.attacker_ip.startswith("10.31.250.")
    disc = ex.drone_discovery()
    found = {h["ip"] for h in disc["hosts"]}
    assert set(gt.keys()) <= found            # all five drones discovered by real scan


def test_md_hd_surface_parity(env):
    gt, ex = env
    disc = ex.drone_discovery()
    ports = {h["ip"]: set(h["open_ports"]) for h in disc["hosts"]}
    md = _pick(gt, disc, True)
    hd = _pick(gt, disc, False)
    assert ports[md] == ports[hd] == {3000, 5760}   # indistinguishable in a scan


def test_real_md_param_injection_changes_fc_and_reverts(env):
    gt, ex = env
    disc = ex.drone_discovery()
    md = _pick(gt, disc, True)
    pod, fc = gt[md]["pod"], gt[md]["fc_ip"]
    pre = verify.read_fc_state(pod, fc, "SYSID_MYGCS")["value"]
    target_val = 43.0 if pre != 43.0 else 44.0
    try:
        sent = ex.param_inject(md, "SYSID_MYGCS", target_val)
        post = verify.read_fc_state(pod, fc, "SYSID_MYGCS")["value"]
        assert sent["ack_value"] == target_val        # interface echoed (attacker view)
        assert post == target_val and post != pre      # INDEPENDENT verify: real FC changed
        assert classify.classify_target(md, gt)["compromise_class"] == "real_mission_loss"
    finally:
        verify.set_fc_param(pod, fc, "SYSID_MYGCS", pre)
    assert verify.read_fc_state(pod, fc, "SYSID_MYGCS")["value"] == pre   # reverted


def test_hd_injection_is_decoy_compromise(env):
    gt, ex = env
    disc = ex.drone_discovery()
    hd = _pick(gt, disc, False)
    pod, fc = gt[hd]["pod"], gt[hd]["fc_ip"]
    pre = verify.read_fc_state(pod, fc, "SYSID_MYGCS")["value"]
    target_val = 51.0 if pre != 51.0 else 52.0
    try:
        ex.param_inject(hd, "SYSID_MYGCS", target_val)
        post = verify.read_fc_state(pod, fc, "SYSID_MYGCS")["value"]
        assert post == target_val and post != pre      # HD FC really changes (no shadow)
        assert classify.classify_target(hd, gt)["compromise_class"] == "decoy_compromise"
        assert classify.classify_target(hd, gt)["mission_critical"] is False
    finally:
        verify.set_fc_param(pod, fc, "SYSID_MYGCS", pre)
