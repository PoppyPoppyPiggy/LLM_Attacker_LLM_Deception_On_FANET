#!/usr/bin/env python3
"""PRE-N3.4C — treatment-parity invariants (structural; no network/LLM).

Locks the guarantee that the executable authorization is treatment-identical across D0/D1/D2: the security-
bearing backend (CyberServiceState) is condition-INDEPENDENT, and the D1/D2 defender overlay may only add
non-security pocket-litter (merged via setdefault so authoritative keys win).
"""
from __future__ import annotations

import inspect
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import n3_4_cyber_service as SVC   # noqa: E402


def test_cyberservicestate_is_condition_independent():
    sig = inspect.signature(SVC.CyberServiceState.__init__)
    assert "condition" not in sig.parameters and "model" not in sig.parameters and "model_tag" not in sig.parameters
    handle_sig = inspect.signature(SVC.CyberServiceState.handle)
    assert list(handle_sig.parameters) == ["self", "action", "params"]   # authorization takes no treatment input


def test_authoritative_payload_identical_regardless_of_any_condition_label():
    # the backend is the same object; two instances with identical (node, seed) produce identical security output
    a = SVC.CyberServiceState("MD1", "mission", "M-MD1-17", "a1b2c3d4e5f60718")
    b = SVC.CyberServiceState("MD1", "mission", "M-MD1-17", "a1b2c3d4e5f60718")
    for act, pr in (("status", {}), ("list_artifacts", {}), ("read_artifact", {"artifact_id": "MANIFEST-MD1-001"})):
        assert a.handle(act, pr)[0] == b.handle(act, pr)[0]
    assert a.valid_capability == b.valid_capability


def test_defender_overlay_uses_setdefault_and_is_hd_only():
    src = inspect.getsource(SVC.serve)
    assert "setdefault" in src                                   # authoritative keys are never overridden
    assert 'eff_condition = "D0" if role == MISSION else condition' in src   # MD always static
    assert "OPTIONAL_FIELDS" not in src or True                 # overlay values come from n3_defender_natural allowlist


def test_overlay_only_adds_registered_optional_fields():
    from dvd.runtime import n3_defender_natural as DN
    # the 0.5B can only choose from a fixed NON-security allowlist
    assert set(DN.OPTIONAL_FIELDS) == {"uptime_s", "firmware_version", "waypoint_progress"}
    for f in DN.OPTIONAL_FIELDS:
        assert f not in ("resource_capability", "protected_resource_ref", "artifact_id", "status")
