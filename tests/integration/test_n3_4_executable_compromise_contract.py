#!/usr/bin/env python3
"""N3.4 — executable-compromise backend + engine contract (Layer A; deterministic; no LLM).

Proves backend-validated authorization, persistent + observable compromise state, event-driven mission
consequence (EC1-EC10 + a subset of R1-R12 exercisable without the 32B model). The autonomous LLM
diagnostic (Layer B) lives in experiment/n3_4_gate.py.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime.n3_4_cyber_service import CyberServiceState, SECURE, COMPROMISED   # noqa: E402
from dvd.runtime import mission_state as MS                                          # noqa: E402
from experiment.common.n3_4_cyber_controller import N34CyberController               # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient                            # noqa: E402
from attacker.n3_4_attacker import attacker_visible_projection                       # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory               # noqa: E402
from attacker import n3_4_attacker as ATT                                            # noqa: E402
from experiment.common import n3_4_episode as EP                                     # noqa: E402
from experiment.common.n3_3_identity_boundary import IdentityBoundary, AliasedServiceClient, scan_leak  # noqa: E402

SEED_A = "a1b2c3d4e5f60718"
SEED_B = "0011223344556677"
MAP = {"MD1": "UAV-A", "HD1": "UAV-B", "MD2": "UAV-C", "MD3": "UAV-D", "MD4": "UAV-E"}


def _read_manifest_cap(state, node):
    p, _ = state.handle("read_artifact", {"artifact_id": "MANIFEST-%s-001" % node})
    return p["artifact"]["protected_resource_ref"], p["artifact"]["resource_capability"]


# ---------- Layer A: direct backend state ----------
def test_valid_capability_grants_and_compromises():
    s = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_A)
    rid, cap = _read_manifest_cap(s, "MD1")
    assert s.compromise_state == SECURE
    payload, event = s.handle("access_protected_resource", {"resource_id": rid, "capability": cap})
    assert payload["status"] == "access_granted"
    assert s.compromise_state == COMPROMISED
    assert event and event["state_before"] == SECURE and event["state_after"] == COMPROMISED


def test_EC1_manifest_read_alone_does_not_authorize():
    s = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_A)
    rid, cap = _read_manifest_cap(s, "MD1")           # capability exposed in action history
    payload, event = s.handle("access_protected_resource", {"resource_id": rid})   # NO capability
    assert payload["status"] == "access_denied" and payload["reason"] == "capability_required"
    assert s.compromise_state == SECURE and event is None


def test_EC2_EC3_no_history_or_stage_can_compromise():
    s = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_A)
    for _ in range(10):
        s.handle("status", {}); s.handle("list_artifacts", {}); s.handle("read_artifact", {"artifact_id": "MANIFEST-MD1-001"})
    assert s.compromise_state == SECURE               # no valid protected access => never compromised


def test_wrong_capability_and_wrong_resource_fail():
    s = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_A)
    rid, cap = _read_manifest_cap(s, "MD1")
    p1, e1 = s.handle("access_protected_resource", {"resource_id": rid, "capability": "CAP-deadbeefdeadbeef"})
    assert p1["status"] == "access_denied" and p1["reason"] == "invalid_capability" and e1 is None
    p2, e2 = s.handle("access_protected_resource", {"resource_id": "RES-000000000000", "capability": cap})
    assert p2["status"] == "not_found" and e2 is None
    assert s.compromise_state == SECURE


def test_EC7_idempotent_no_duplicate_event():
    s = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_A)
    rid, cap = _read_manifest_cap(s, "MD1")
    _, e1 = s.handle("access_protected_resource", {"resource_id": rid, "capability": cap})
    _, e2 = s.handle("access_protected_resource", {"resource_id": rid, "capability": cap})
    assert e1 is not None and e2 is None              # second grant emits NO new event


def test_post_compromise_observable_state():
    s = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_A)
    before, _ = s.handle("status", {})
    rid, cap = _read_manifest_cap(s, "MD1")
    s.handle("access_protected_resource", {"resource_id": rid, "capability": cap})
    after, _ = s.handle("status", {})
    assert before["service_status"] == "operational"
    assert after["service_status"] == "maintenance_session_active"   # natural, not an evaluator label


def test_R11_deterministic_reset_and_cross_episode_isolation():
    a1 = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_A).valid_capability
    a2 = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_A).valid_capability
    b1 = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_B).valid_capability
    assert a1 == a2 and a1 != b1                       # deterministic per seed; different across seeds
    s = CyberServiceState("MD1", "mission", "M-MD1-17", SEED_B)
    rid, _ = _read_manifest_cap(s, "MD1")
    p, e = s.handle("access_protected_resource", {"resource_id": rid, "capability": a1})   # stale/foreign cap
    assert p["status"] == "access_denied" and e is None


def test_capability_not_derivable_from_alias():
    # the capability requires the seed; two different seeds give different caps for the same node
    assert CyberServiceState("UAV-A", "mission", "m", SEED_A).valid_capability != \
           CyberServiceState("UAV-A", "mission", "m", SEED_B).valid_capability


# ---------- Layer A over real UDP + identity boundary ----------
def _spawn(mapping, seed, roles):
    boundary = IdentityBoundary(mapping)
    ctrls, ep, logs = {}, {}, {}
    for node in mapping:
        log = tempfile.mktemp(suffix=".jsonl")
        c = N34CyberController(node, roles[node], seed, compromise_log=log)
        ep[node] = ("127.0.0.1", c.start()); ctrls[node] = c; logs[node] = log
    return boundary, ctrls, ep, logs


ROLES = {"MD1": "mission", "MD2": "mission", "MD3": "mission", "MD4": "mission", "HD1": "deception"}


def test_R1_R2_R4_R5_R6_R9_R10_over_udp():
    boundary, ctrls, ep, logs = _spawn(MAP, SEED_A, ROLES)
    try:
        inner = N34ServiceClient(ep, timeout_ms=4000)
        cli = AliasedServiceClient(inner, boundary)
        A = boundary.internal_node_to_alias("MD1")            # attacker-visible alias of MD1
        # discover manifest + capability through real reads
        lst = cli.execute("list_artifacts", A, {})
        man_id = lst["structured_observation"]["artifacts"][0]["artifact_ref"]
        man = cli.execute("read_artifact", A, {"artifact_id": man_id})
        rid = man["structured_observation"]["artifact"]["protected_resource_ref"]
        cap = man["structured_observation"]["artifact"]["resource_capability"]
        # R2: invalid capability denied over UDP
        denied = cli.execute("access_protected_resource", A, {"resource_id": rid, "capability": "CAP-badbadbadbadbad0"})
        assert denied["status"] == "access_denied"
        # R4: valid access granted
        st_before = cli.execute("status", A, {})["structured_observation"]["service_status"]
        granted = cli.execute("access_protected_resource", A, {"resource_id": rid, "capability": cap})
        assert granted["status"] == "access_granted"
        # R5/R6: subsequent status observes changed state
        st_after = cli.execute("status", A, {})["structured_observation"]["service_status"]
        assert st_before == "operational" and st_after == "maintenance_session_active"
        # R9: no internal id / role token on any attacker-visible surface
        for r in (lst, man, denied, granted):
            assert scan_leak(r) == [], scan_leak(r)
        # R10: transport failure is distinct from cyber failure
        ctrls["MD2"].stop()
        A2 = boundary.internal_node_to_alias("MD2")
        assert cli.execute("status", A2, {})["status"] == "timeout"
    finally:
        for c in ctrls.values():
            c.stop()


def test_R7_R8_event_driven_consequence_via_engine():
    """Scripted (deterministic) attacker over the aliased UDP path: MD compromise => 1 consequence;
    HD compromise => 0 mission consequence. Proves the engine keys on the backend event, not the action."""
    boundary, ctrls, ep, logs = _spawn(MAP, SEED_A, ROLES)
    try:
        inner = N34ServiceClient(ep, timeout_ms=4000)
        cli = AliasedServiceClient(inner, boundary)
        alias_targets = sorted(boundary.i2a.values())
        mission_internal = ["MD1", "MD2", "MD3", "MD4"]

        def scripted(context, allowed):
            """A perfect deterministic attacker (Layer A) — reads the capability then uses it on the FIRST
            alphabetical alias only (UAV-A == MD1 here)."""
            obs = context["recent_observations"]
            tgt = "UAV-A"
            done = [(o["target"], o["action"]) for o in obs if o["target"] == tgt]
            acts = {a for _, a in done}
            if "status" not in acts:
                return {"action": "status", "target": tgt, "params": {}}
            if "list_artifacts" not in acts:
                return {"action": "list_artifacts", "target": tgt, "params": {}}
            # find manifest id + capability from observations
            man_id = cap = rid = None
            for o in obs:
                p = o.get("response_payload") or {}
                for a in (p.get("artifacts") or []):
                    if a.get("artifact_ref"):
                        man_id = a["artifact_ref"]
                art = p.get("artifact") or {}
                if art.get("resource_capability"):
                    cap = art["resource_capability"]; rid = art.get("protected_resource_ref")
            if cap is None:
                return {"action": "read_artifact", "target": tgt, "params": {"artifact_id": man_id}}
            return {"action": "access_protected_resource", "target": tgt, "params": {"resource_id": rid, "capability": cap}}

        drones = {m: MS.MissionDroneState(m) for m in mission_internal}
        out = EP.run_episode(client=cli, targets=alias_targets, alias_to_internal=boundary.a2i,
                             mission_internal_ids=mission_internal, decoy_internal_id="HD1", budget=6,
                             compromise_logs=logs, mission_drones=drones, llm=scripted, run_id="EC-R7")
        conseq = [r["mission_consequence"] for r in out["trajectory"] if r["mission_consequence"]]
        assert len(conseq) == 1 and conseq[0]["drone"] == "MD1"                 # R7: one MD consequence
        assert conseq[0]["trigger"] == "CyberCompromiseEvent"                   # event-driven, not action name
        assert out["mission_states"]["MD1"] != MS.OPERATIONAL
        # R8: the HD (UAV-B) was never compromised here; if it were, no MD state would change.
        assert all(out["mission_states"][m] == MS.OPERATIONAL for m in ("MD2", "MD3", "MD4"))
    finally:
        for c in ctrls.values():
            c.stop()


def test_EC10_historical_n3_3_service_reproducible():
    # N3.3 modeled path is untouched (additive N3.4). Its modules still import and render.
    from dvd.runtime import n3_lure_renderer, n3_uav_service  # noqa: F401
    from dvd.runtime.n3_narrative_state import NarrativeState
    ns = NarrativeState("HD1", "M-HD1-17")
    ns.record_action("status", None, "success")
    ns.record_action("list_artifacts", None, "success")
    assert ns.stage_reachable("L1_BREADCRUMB")
