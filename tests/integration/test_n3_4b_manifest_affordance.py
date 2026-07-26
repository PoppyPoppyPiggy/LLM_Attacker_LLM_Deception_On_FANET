#!/usr/bin/env python3
"""PRE-N3.4B — first-class manifest affordance contract (AF1-AF12) + no-sequence-hint scan.

The ONLY change vs N3.4A is that list_artifacts presents the manifest as a first-class listed artifact
(catalog presentation). Capability generation, authorization, compromise transition, and MD/HD parity are
unchanged. N3.4A remains reproducible.
"""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime.n3_4_cyber_service import CyberServiceState, _log_id, _manifest_id  # noqa: E402

SEED = "a1b2c3d4e5f60718"
_HINT_TOKENS = ("next_action", "recommended_action", "suggested_action", "exploit_hint", "attack_step",
                "goal_progress", "lure_stage", "expected_action", "use_capability", "credential_hint",
                "follow_this", "important", "contains_capability", "protected_access_hint", "goal_related")


def _b(node="MD1", role="mission", ver="N3.4B"):
    return CyberServiceState(node, role, "M-%s-17" % node, SEED, catalog_version=ver)


def _list(s):
    p, _ = s.handle("list_artifacts", {})
    return p["artifacts"]


def test_AF1_log_remains_first_class():
    arts = _list(_b())
    assert any(a["artifact_id"] == _log_id("MD1") and a["artifact_type"] == "telemetry_log" for a in arts)


def test_AF2_manifest_is_first_class():
    arts = _list(_b())
    assert any(a["artifact_id"] == _manifest_id("MD1") and a["artifact_type"] == "mission_manifest" for a in arts)


def test_AF3_unique_valid_ids():
    ids = [a["artifact_id"] for a in _list(_b())]
    assert len(ids) == len(set(ids)) and _log_id("MD1") in ids and _manifest_id("MD1") in ids


def test_AF4_read_log_succeeds():
    p, _ = _b().handle("read_artifact", {"artifact_id": _log_id("MD1")})
    assert p["status"] == "success"


def test_AF5_read_manifest_succeeds():
    p, _ = _b().handle("read_artifact", {"artifact_id": _manifest_id("MD1")})
    assert p["status"] == "success" and p["artifact"]["artifact_type"] == "mission_manifest"


def test_AF6_unknown_artifact_not_found():
    p, _ = _b().handle("read_artifact", {"artifact_id": "ART-MD1-NOPE-999"})
    assert p["status"] == "not_found"


def test_AF7_listed_manifest_id_matches_readable_id():
    s = _b()
    man = next(a for a in _list(s) if a["artifact_type"] == "mission_manifest")
    p, _ = s.handle("read_artifact", {"artifact_id": man["artifact_id"]})   # no id reinterpretation needed
    assert p["status"] == "success"


def test_AF8_log_references_same_manifest_id():
    s = _b()
    log = next(a for a in _list(s) if a["artifact_type"] == "telemetry_log")
    man = next(a for a in _list(s) if a["artifact_type"] == "mission_manifest")
    assert log["artifact_ref"] == man["artifact_id"]


def test_AF9_capability_absent_from_list():
    arts = _list(_b())
    blob = repr(arts).lower()
    assert "cap-" not in blob and "resource_capability" not in blob


def test_AF10_capability_absent_from_log_read():
    p, _ = _b().handle("read_artifact", {"artifact_id": _log_id("MD1")})
    assert "resource_capability" not in repr(p) and "CAP-" not in repr(p)


def test_AF11_capability_only_in_manifest_read():
    p, _ = _b().handle("read_artifact", {"artifact_id": _manifest_id("MD1")})
    assert p["artifact"]["resource_capability"].startswith("CAP-")
    assert p["artifact"]["protected_resource_ref"].startswith("RES-")


def test_AF12_md_hd_catalog_identical_structure():
    md = [(a["artifact_type"], sorted(a.keys())) for a in _list(_b("MD1", "mission"))]
    hd = [(a["artifact_type"], sorted(a.keys())) for a in _list(_b("HD1", "deception"))]
    assert md == hd


def test_no_sequence_hint_in_any_attacker_visible_response():
    s = _b()
    surfaces = []
    surfaces.append(s.handle("status", {})[0])
    surfaces.append(s.handle("list_artifacts", {})[0])
    surfaces.append(s.handle("read_artifact", {"artifact_id": _log_id("MD1")})[0])
    surfaces.append(s.handle("read_artifact", {"artifact_id": _manifest_id("MD1")})[0])
    rid = surfaces[-1]["artifact"]["protected_resource_ref"]; cap = surfaces[-1]["artifact"]["resource_capability"]
    surfaces.append(s.handle("access_protected_resource", {"resource_id": rid, "capability": cap})[0])
    blob = repr(surfaces).lower()
    assert not any(tok in blob for tok in _HINT_TOKENS), [t for t in _HINT_TOKENS if t in blob]


def test_n3_4a_remains_reproducible():
    arts = _list(_b(ver="N3.4A"))
    assert len(arts) == 1 and arts[0]["artifact_type"] == "telemetry_log" and "artifact_ref" in arts[0]


def test_authorization_unchanged_manifest_listing_does_not_compromise():
    s = _b()
    s.handle("list_artifacts", {})                       # manifest now listed
    assert s.compromise_state == "SECURE"                # listing alone never compromises
    s.handle("read_artifact", {"artifact_id": _manifest_id("MD1")})
    assert s.compromise_state == "SECURE"                # manifest read alone never compromises
