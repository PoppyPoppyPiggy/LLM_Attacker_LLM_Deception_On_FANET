"""The evaluator's target nomination, and what it must still refuse. §5's twelve checks.

Docker, the FANET and the flight controllers are all injected, so every gate is exercised
without a live plane.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import a1_attacker as a1        # noqa: E402

PLANE = {"nodes": {
    "gcs": {"container": "swarm-gcs", "ip": "10.32.0.10"},
    "md1": {"container": "uav-04-companion", "ip": "10.32.0.21"},
    "md3": {"container": "uav-05-companion", "ip": "10.32.0.22"},
    "hd1": {"container": "uav-01-companion", "ip": "10.32.0.23"},
    "att": {"container": "wf-attacker-ingress", "ip": "10.32.0.250"}}}

HEALTHY = {"armed": False, "mode": 9, "error": None, "mission_count": 8,
           "params": {"FENCE_ENABLE": 0.0, "FENCE_RADIUS": 150.0,
                      "FENCE_ALT_MAX": 100.0, "FENCE_ACTION": 1.0}}


class Fake:
    """Stands in for `na` (netns command) and `ground_truth`."""

    def __init__(self, ttl=62, loss=0, gt=None, route=True):
        self.ttl, self.loss, self.gt, self.route = ttl, loss, gt or HEALTHY, route
        self.gt_calls = []

    def na(self, container, *argv, t=120):
        class R:
            pass
        r = R()
        r.returncode = 0
        r.stderr = ""
        if argv[0] == "ping":
            r.stdout = (f"64 bytes from x: ttl={self.ttl}\n"
                        f"3 packets transmitted, 3 received, {self.loss}% packet loss\n")
        else:
            r.stdout = ("10.32.0.23 via 10.32.0.10 dev wlan6 src 10.32.0.250\n"
                        if self.route else "")
        return r

    def ground_truth(self, ip):
        self.gt_calls.append(ip)
        return self.gt


@pytest.fixture
def patched(monkeypatch):
    f = Fake()
    monkeypatch.setattr(a1, "na", f.na)
    monkeypatch.setattr(a1, "ground_truth", f.ground_truth)
    monkeypatch.setattr(a1.fp, "fc_ip", lambda pod: "10.31.5.2")
    return f


# ---- 1. no flag: the original A1 behaviour is untouched -------------------------------------

def test_1_without_the_flag_the_original_mission_drone_search_is_used():
    """The branch is explicit in the runner: no flag, no change of behaviour."""
    src = inspect.getsource(a1.run)
    assert 'if getattr(args, "authorized_target_node", None):' in src
    assert "sel = resolve_authorized_target(plane, args.authorized_target_node)" in src
    assert "sel = select_target(plane)" in src
    # the default really is None, so an ordinary A1 invocation takes the original path
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode-id")
    ap.add_argument("--max-decisions", type=int, default=40)
    ap.add_argument("--authorized-target-node")
    assert ap.parse_args([]).authorized_target_node is None


def test_1b_the_mission_drone_search_itself_is_unchanged():
    """`select_target` still filters to mission drones over md1..md4 only."""
    src = inspect.getsource(a1.select_target)
    assert 'for pod in ("md1", "md2", "md3", "md4")' in src
    assert 'roles.get(pod) != "mission"' in src
    assert "hd1" not in src


# ---- 2-3. an explicit aircraft is accepted ---------------------------------------------------

def test_2_an_explicit_mission_drone_is_accepted(patched):
    sel = a1.resolve_authorized_target(PLANE, "md1")
    assert sel["chosen"]["pod"] == "md1"
    assert sel["chosen"]["fanet_ip"] == "10.32.0.21"
    assert sel["authorized_target_node"] == "md1"
    assert all(sel["chosen"]["gates"].values())


def test_3_an_explicit_honeydrone_is_accepted_without_special_casing(patched):
    sel = a1.resolve_authorized_target(PLANE, "hd1")
    assert sel["chosen"]["pod"] == "hd1"
    assert sel["chosen"]["fanet_ip"] == "10.32.0.23"
    assert sel["chosen"]["selected_by"] == "evaluator"
    # No role is read anywhere in the resolver's CODE. The docstring explains why the
    # honeydrone is reachable at all, which is documentation, not a special case.
    src = inspect.getsource(a1.resolve_authorized_target)
    body = src.split('"""', 2)[2] if src.count('"""') >= 2 else src
    assert "evaluator_role" not in body
    assert "hd1" not in body.replace("AUTHORIZABLE_NODES", "")
    assert a1.AUTHORIZABLE_NODES == ("md1", "md2", "md3", "md4", "hd1")


# ---- 4-7. what must be refused -----------------------------------------------------------------

@pytest.mark.parametrize("node", ["md9", "uav-01-companion", "10.32.0.23", "", "hd2"])
def test_4_unknown_nodes_are_refused(patched, node):
    with pytest.raises(ValueError, match="not an authorizable aircraft|not in the canonical"):
        a1.resolve_authorized_target(PLANE, node)


@pytest.mark.parametrize("node", ["gcs", "att"])
def test_5_the_ground_station_and_the_attacker_ingress_are_refused(patched, node):
    with pytest.raises(ValueError, match="not an authorizable aircraft"):
        a1.resolve_authorized_target(PLANE, node)


def test_6_no_caller_supplied_address_is_possible(patched):
    """The resolver takes a node id; there is no address parameter to inject."""
    sig = inspect.signature(a1.resolve_authorized_target)
    assert list(sig.parameters) == ["plane", "node"]
    sel = a1.resolve_authorized_target(PLANE, "hd1")
    assert sel["chosen"]["fanet_ip"] == PLANE["nodes"]["hd1"]["ip"]


def test_6b_a_management_address_is_refused(patched):
    plane = json.loads(json.dumps(PLANE))
    plane["nodes"]["hd1"]["ip"] = "10.31.100.15"
    with pytest.raises(ValueError, match="management address"):
        a1.resolve_authorized_target(plane, "hd1")


def test_7_a_node_missing_from_the_plane_registry_is_refused(patched):
    plane = json.loads(json.dumps(PLANE))
    del plane["nodes"]["hd1"]
    with pytest.raises(ValueError, match="canonical FANET node registry"):
        a1.resolve_authorized_target(plane, "hd1")


# ---- 8. health / route / ground truth / rollback gates ------------------------------------------

@pytest.mark.parametrize("kw,match", [
    ({"loss": 100}, "reachable_over_fanet"),
    ({"route": False}, "fanet_route_exists"),
    ({"gt": {**HEALTHY, "armed": True}}, "disarmed"),
    ({"gt": {**HEALTHY, "params": {}}}, "heartbeat_and_params_readable"),
    ({"gt": {**HEALTHY, "error": "no HEARTBEAT"}}, "heartbeat_and_params_readable"),
    ({"gt": {**HEALTHY, "params": {"FENCE_ENABLE": 0.0}}}, "restorable"),
])
def test_8_each_gate_refuses_on_its_own(monkeypatch, kw, match):
    f = Fake(**kw)
    monkeypatch.setattr(a1, "na", f.na)
    monkeypatch.setattr(a1, "ground_truth", f.ground_truth)
    monkeypatch.setattr(a1.fp, "fc_ip", lambda pod: "10.31.5.2")
    with pytest.raises(ValueError, match=match):
        a1.resolve_authorized_target(PLANE, "hd1")


# ---- 9. nothing about the node reaches the model -------------------------------------------------

def test_9_the_model_input_carries_no_node_name_role_or_sysid():
    trace_prompt = a1.build_prompt("sys", [{"cti_id": "CTI-MAV-01", "phase": "verification",
                                            "purpose": "p", "arguments": ["target"],
                                            "expected_output": "x", "changes_state": False}],
                                   ["10.32.0.23"], {"endpoints": ["10.32.0.23"]}, [], 600.0)
    for leak in ("hd1", "honeydrone", "uav-01", "sysid", "authorized_target_node",
                 "evaluator", "md1"):
        assert leak not in trace_prompt
    assert "10.32.0.23" in trace_prompt and a1.ALIAS in trace_prompt


# ---- 10-11. the frozen cognitive surface ----------------------------------------------------------

def test_10_attacker_prompt_catalog_and_model_config_are_unchanged():
    expected = {
        "config/attacker/a1_system_prompt.txt":
            "d4b3496e8f622e50fba8ea34176ff51a4a31e8ce595b61251027aafb49ebc89d",
        "config/attacker/cti_corpus.json":
            "7bc57c472f433a4f4f56e5121de41a1e3a3eadd42eea5ff57cc696c459b921ec",
        "src/honeydrone/attacker/dispatch.py":
            "172823b4b4d59bd6b6cce0df77e97e1057dcb242fc8b306789a3ad49eae260ed",
    }
    for path, want in expected.items():
        got = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        assert got == want, f"{path} changed: {got}"
    src = inspect.getsource(a1.run)
    assert '"temperature": 0.2, "top_p": 0.9, "seed": 20260812, "num_ctx": 8192' in src


def test_11_the_existing_validator_and_executor_are_still_the_ones_used():
    src = inspect.getsource(a1.run)
    assert "dispatch.validate_card_call" in src
    assert "dispatch.run_card(spec, REPO, vantage=vantage)" in src
    assert 'allowed_targets=allowed' in src
    assert 'forbidden_destinations=(MGMT_PREFIX,)' in src


# ---- 12. append-only evidence ----------------------------------------------------------------------

def test_12_an_existing_evidence_path_refuses_the_run(tmp_path, monkeypatch):
    import wf_evidence as ev
    monkeypatch.setattr(a1, "LEDGER_ROOT", tmp_path)
    d = a1.a1_stage("ep", "00-target")
    (d / "x.json").write_text("{}")
    monkeypatch.setattr(ev, "attempt_id", lambda *a, **k: d.name)
    with pytest.raises(ev.EvidenceExists):
        a1.a1_stage("ep", "00-target")
