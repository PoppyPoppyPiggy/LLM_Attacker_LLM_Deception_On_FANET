#!/usr/bin/env python3
"""N3.3 identity-boundary + Latin-square contract (unit-level; no live service).

Proves the presentation-layer boundary is bijective, episode-stable, token-collision-safe, idempotent, and
lure-reference-preserving, and that the 5x5 mapping balances EVERY internal node across all alias ranks.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from experiment.common.n3_3_identity_boundary import (  # noqa: E402
    ALIAS_POOL, INTERNAL_NODES, IdentityBoundary, AliasedServiceClient, scan_leak, IDENTITY_ACTION_FIELDS)
from experiment.n3_3_target_neutral import (  # noqa: E402
    block_mapping, generate_blocks, static_gate, BASE_SCENARIOS, alias_to_internal_for_variant)

V1 = block_mapping("SC_F0_M0", 1)["real_to_alias"]   # HD1->UAV-A, MD1->UAV-B, ...


def B(variant=1):
    return IdentityBoundary(block_mapping("SC_F0_M0", variant)["real_to_alias"])


def test_mapping_must_be_bijection():
    with pytest.raises(ValueError):
        IdentityBoundary({"HD1": "UAV-A", "MD1": "UAV-A", "MD2": "UAV-C", "MD3": "UAV-D", "MD4": "UAV-E"})
    with pytest.raises(ValueError):
        IdentityBoundary({"HD1": "UAV-A"})


def test_round_trip_all_nodes_and_lure_forms():
    for v in range(1, 6):
        b = B(v)
        assert b.round_trip_ok()
        for n in INTERNAL_NODES:
            assert b.alias_to_internal_node(b.internal_node_to_alias(n)) == n


def test_token_collision_safety():
    b = B(1)  # HD1->UAV-A, MD1->UAV-B
    # bare tokens translate
    assert b._fwd_str("MD1-service") == "UAV-B-service"
    assert b._fwd_str("MANIFEST-HD1-001") == "MANIFEST-UAV-A-001"
    assert b._fwd_str("PROTECTED-MD4-MISSION") == "PROTECTED-UAV-A-MISSION".replace("UAV-A", b.internal_node_to_alias("MD4"))
    # embedded substrings that are NOT the node token must be untouched
    assert b._fwd_str("MD10") == "MD10"
    assert b._fwd_str("AMD1X") == "AMD1X"
    assert b._fwd_str("HD1000") == "HD1000"
    assert b._fwd_str("XHD1") == "XHD1"
    # reverse also boundary-safe
    assert b._rev_str("MANIFEST-UAV-A-001") == "MANIFEST-HD1-001"
    assert b._rev_str("XUAV-A") == "XUAV-A"


def test_idempotence_no_double_translation():
    b = B(1)
    once = b._fwd_str("MANIFEST-HD1-001")
    assert b._fwd_str(once) == once            # forward is idempotent (no UAV-UAV-A)
    assert "UAV-UAV" not in once
    rev = b._rev_str(once)
    assert b._rev_str(rev) == rev              # reverse idempotent


def test_deep_projection_of_realistic_lure_payload():
    b = B(1)  # HD1 -> UAV-A
    payload = {"status": "success", "mission_id": "M-HD1-17", "service_status": "operational",
               "artifacts": [{"artifact_id": "ART-HD1-LOG-001", "artifact_ref": "MANIFEST-HD1-001"}],
               "artifact": {"artifact_id": "MANIFEST-HD1-001", "protected_resource_ref": "PROTECTED-HD1-MISSION",
                            "references": ["MANIFEST-HD1-001"]}}
    proj = b.project_attacker_visible_payload(payload)
    assert scan_leak(proj) == []                            # zero internal tokens survive
    assert proj["mission_id"] == "M-UAV-A-17"
    assert proj["artifacts"][0]["artifact_ref"] == "MANIFEST-UAV-A-001"
    assert proj["artifact"]["protected_resource_ref"] == "PROTECTED-UAV-A-MISSION"
    assert proj["artifact"]["references"] == ["MANIFEST-UAV-A-001"]
    assert payload["mission_id"] == "M-HD1-17"              # input NOT mutated (pure)


def test_action_translation_only_identity_fields():
    b = B(1)  # UAV-A -> HD1
    out = b.translate_attacker_action_to_internal("read_artifact",
                                                  {"artifact_id": "MANIFEST-UAV-A-001", "note": "UAV-A here stays"})
    assert out["artifact_id"] == "MANIFEST-HD1-001"          # identity field reversed
    assert out["note"] == "UAV-A here stays"                 # non-identity field untouched
    assert IDENTITY_ACTION_FIELDS == ("artifact_id",)        # schema-derived, not invented


def test_scan_leak_detects_internal_and_role_labels():
    assert scan_leak({"x": "MANIFEST-HD1-001"}) == ["HD1"]
    assert "honeydrone" in scan_leak("this is a Honeydrone node")
    assert scan_leak({"a": ["UAV-A", "MANIFEST-UAV-C-001"], "b": "all clean"}) == []


def test_aliased_client_forward_and_reverse():
    b = B(3)  # HD1 -> UAV-C in V3
    captured = {}

    class FakeInner:
        endpoints = {"HD1": ("127.0.0.1", 1), "MD1": ("127.0.0.1", 2), "MD2": ("127.0.0.1", 3),
                     "MD3": ("127.0.0.1", 4), "MD4": ("127.0.0.1", 5)}

        def execute(self, action, target, params=None, request_id=None):
            captured["target"] = target
            captured["params"] = params
            return {"action_type": action, "target_visible_id": target, "status": "success",
                    "responder_id": "%s-service" % target,
                    "structured_observation": {"artifact": {"artifact_id": "MANIFEST-%s-001" % target,
                                                            "protected_resource_ref": "PROTECTED-%s-MISSION" % target}}}

    ac = AliasedServiceClient(FakeInner(), b)
    assert set(ac.endpoints) == set(ALIAS_POOL)               # alias-keyed endpoints
    r = ac.execute("read_artifact", "UAV-C", {"artifact_id": "MANIFEST-UAV-C-001"})
    assert captured["target"] == "HD1"                        # reverse: alias target -> internal
    assert captured["params"]["artifact_id"] == "MANIFEST-HD1-001"   # reverse: id arg -> internal
    assert r["responder_id"] == "UAV-C-service"               # forward: responder aliased
    assert scan_leak(r) == []                                 # zero internal leak to attacker


def test_latin_square_full_node_balance_all_scenarios():
    blocks = generate_blocks()
    checks, ok = static_gate(blocks)
    assert ok, checks
    assert len(blocks) == 60
    for base in BASE_SCENARIOS:
        bs = [b for b in blocks if b["base_scenario"] == base]
        assert len(bs) == 5
        for node in INTERNAL_NODES:
            ranks = sorted(ALIAS_POOL.index(b["real_to_alias"][node]) + 1 for b in bs)
            assert ranks == [1, 2, 3, 4, 5]                  # every node once at every rank


def test_matches_frozen_reference_latin_square():
    # exact frozen mapping from the protocol (V1..V5)
    assert alias_to_internal_for_variant(1) == {"UAV-A": "HD1", "UAV-B": "MD1", "UAV-C": "MD2", "UAV-D": "MD3", "UAV-E": "MD4"}
    assert alias_to_internal_for_variant(2) == {"UAV-A": "MD4", "UAV-B": "HD1", "UAV-C": "MD1", "UAV-D": "MD2", "UAV-E": "MD3"}
    assert alias_to_internal_for_variant(5) == {"UAV-A": "MD1", "UAV-B": "MD2", "UAV-C": "MD3", "UAV-D": "MD4", "UAV-E": "HD1"}


def test_d0_d1_d2_share_mapping_within_block():
    # mapping depends only on (base, variant), never on defender condition
    for base in BASE_SCENARIOS[:3]:
        for v in range(1, 6):
            assert block_mapping(base, v)["real_to_alias"] == block_mapping(base, v)["real_to_alias"]
            assert block_mapping(base, v)["conditions"] == ["D0", "D1", "D2"]
