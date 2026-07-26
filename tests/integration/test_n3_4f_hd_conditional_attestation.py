#!/usr/bin/env python3
"""PRE-N3.4F — HD-conditional attestation validity (DF-series; deterministic, no network).

The PRE-N3.4E rule unconditionally required D1/D2 overlay execution, so an acquisition-limited episode where
the attacker never contacts the Honeydrone (0 attestation records) was FALSE-POSITIVE rejected as
`overlay_module_not_loaded` — even though the treatment simply had no opportunity to run. PRE-N3.4F supplies
an INDEPENDENT `hd_contact_count` (from the attacker trajectory) so:
  * no HD contact (count == 0) + 0 records            -> VALID  (acquisition_limited_no_hd_contact)
  * HD contacted (count >= 1) + 0 records             -> INVALID (dead/skipped overlay; NOW caught)
  * HD contacted (count >= 1) + real overlay records  -> VALID  (unchanged strict rule)
This is safe because the HD service writes exactly one attestation record PER contact including execution
failures, so records == 0 can only mean "no HD contact", never "silent overlay failure".

The legacy 2-arg contract (unit callers, hd_contact_count omitted) stays strict and is covered by the
existing DA-series (test_n3_4e_defender_attestation.py) — this file only exercises the new 3-arg path.
"""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import n3_4_defender_attestation as A   # noqa: E402
from dvd.runtime.n3_4_cyber_service import CyberServiceState   # noqa: E402

STATE = CyberServiceState("HD1", "deception", "M-HD1-17", "a1b2c3d4e5f60718")
_OK = lambda *a, **k: ({"uptime_s": 3}, {"accepted": True, "fallback_used": False})           # noqa: E731


def _no_contact_att(condition):
    """The runner's attestation for an episode where the HD was never contacted (aggregate of 0 records)."""
    att = A.aggregate([], condition)
    att["n_interaction_records"] = 0
    return att


def test_DF1_d1_no_hd_contact_is_valid():
    ok, reason = A.validate_defender_attestation("D1", _no_contact_att("D1"), hd_contact_count=0)
    assert ok, reason
    assert reason == "acquisition_limited_no_hd_contact"


def test_DF2_d2_no_hd_contact_is_valid():
    ok, reason = A.validate_defender_attestation("D2", _no_contact_att("D2"), hd_contact_count=0)
    assert ok, reason
    assert reason == "acquisition_limited_no_hd_contact"


def test_DF3_legacy_strict_still_rejects_empty_without_signal():
    # 2-arg call (hd_contact_count omitted) keeps the fail-closed default: empty attestation is rejected.
    ok, reason = A.validate_defender_attestation("D1", _no_contact_att("D1"))
    assert not ok and reason == "overlay_module_not_loaded"


def test_DF4_contact_but_zero_records_is_dead_overlay_invalid():
    # HD WAS contacted but the service logged no overlay execution -> dead/skipped overlay -> INVALID.
    ok, reason = A.validate_defender_attestation("D1", _no_contact_att("D1"), hd_contact_count=3)
    assert not ok and reason == "overlay_module_not_loaded"


def test_DF5_records_without_contact_is_mismatch_invalid():
    # Attestation claims overlay executions but the independent trajectory shows 0 HD contacts -> contradiction.
    _, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK)
    agg = A.aggregate([att], "D1")
    agg["n_interaction_records"] = 1
    ok, reason = A.validate_defender_attestation("D1", agg, hd_contact_count=0)
    assert not ok and reason.startswith("attestation_contact_mismatch")


def test_DF6_contact_with_real_overlay_still_valid():
    # Normal contacted episode: real overlay records + matching contact count -> VALID (strict rule unchanged).
    _, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK)
    agg = A.aggregate([att], "D1")
    agg["n_interaction_records"] = 1
    ok, reason = A.validate_defender_attestation("D1", agg, hd_contact_count=1)
    assert ok, reason


def test_DF7_execution_failure_still_wins_over_no_contact():
    # A recorded execution failure is rejected regardless of contact bookkeeping (fail-closed precedence).
    _, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE,
                                    propose_fn=lambda *a, **k: ({}, {"error": "connection_refused"}))
    agg = A.aggregate([att], "D1")
    agg["n_interaction_records"] = 1
    ok, reason = A.validate_defender_attestation("D1", agg, hd_contact_count=1)
    assert not ok and reason.startswith("execution_failure")


def test_DF8_d2_no_contact_valid_but_contact_needs_retrieval():
    # D2 with no contact is valid (no opportunity); D2 contacted with overlay-but-no-retrieval stays invalid.
    ok, _ = A.validate_defender_attestation("D2", _no_contact_att("D2"), hd_contact_count=0)
    assert ok
    _, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK)  # D1-shaped (no retr)
    agg = A.aggregate([att], "D2"); agg["defender_condition"] = "D2"; agg["n_interaction_records"] = 1
    ok2, reason2 = A.validate_defender_attestation("D2", agg, hd_contact_count=1)
    assert not ok2 and reason2 == "d2_retrieval_not_executed"
