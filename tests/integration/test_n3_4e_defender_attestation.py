#!/usr/bin/env python3
"""PRE-N3.4E — defender execution attestation + fail-closed contract (DA-series; deterministic, no network).

Proves a D1/D2 execution failure (overlay import, 0.5B model, or D2 retrieval) is recorded and makes the
episode INVALID (fail-closed) instead of silently degrading to a valid D0-like response. Real-0.5B/32B
positive diagnostics (DA2/3/5/6/7, DA19/DA20) run in the mini acceptance smoke (experiment/n3_4_efficacy_gate).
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
_EMPTY = lambda *a, **k: ({}, {"accepted": False, "mission_phase_contradiction": 1})           # noqa: E731 (model fallback)
_ERR = lambda *a, **k: ({}, {"error": "connection_refused"})                                    # noqa: E731 (execution failure)
def _RAISE(*a, **k):
    raise RuntimeError("ollama_down")


def test_DA1_d0_valid_without_overlay():
    ok, _ = A.validate_defender_attestation("D0", A.new_attestation("D0"))
    assert ok


def test_DA_positive_d1_injected_overlay_valid():
    of, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK)
    ok, reason = A.validate_defender_attestation("D1", att)
    assert ok, reason
    assert att["overlay_module_loaded"] and att["defender_llm_success_count"] == 1
    assert att["retrieval_invocation_count"] == 0           # DA4
    assert att["execution_failure_count"] == 0              # DA8


def test_DA6_positive_d1_empty_field_is_still_valid():
    # §6: EXECUTED-BUT-PRODUCED-NO-FIELD is valid (not a failure)
    of, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=_EMPTY)
    ok, _ = A.validate_defender_attestation("D1", att)
    assert ok and of == {} and att["model_output_fallback_count"] == 1 and att["execution_failure_count"] == 0


def test_DA_positive_d2_injected_valid():
    of, att = A.run_defender_overlay("D2", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK,
                                     retrieve_fn=lambda *a: [{"entry_id": "e1"}])
    ok, reason = A.validate_defender_attestation("D2", att)
    assert ok, reason
    assert att["retrieval_invocation_count"] == 1 and att["retrieval_success_count"] == 1


def test_DA9_overlay_import_failure_rejected(monkeypatch):
    def _boom():
        raise ImportError("no module named dvd.runtime.n3_defender_natural")
    monkeypatch.setattr(A, "_load_propose", _boom)                              # force overlay import failure
    of, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE)
    ok, reason = A.validate_defender_attestation("D1", att)
    assert not ok and att["overlay_module_loaded"] is False and att["execution_failure_count"] == 1
    assert "overlay_import" in att["failure_reason"]


def test_DA10_defender_llm_failure_rejected():
    for fn in (_ERR, _RAISE):
        of, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=fn)
        ok, reason = A.validate_defender_attestation("D1", att)
        assert not ok and att["defender_llm_exception_count"] == 1 and att["execution_failure_count"] == 1
        assert of == {}                                    # no D0-equivalent fields accepted


def test_DA11_d2_retrieval_failure_rejected_d1_unaffected():
    def bad_retrieve(*a):
        raise RuntimeError("retriever_down")
    of, att = A.run_defender_overlay("D2", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK, retrieve_fn=bad_retrieve)
    ok, reason = A.validate_defender_attestation("D2", att)
    assert not ok and att["retrieval_exception_count"] == 1 and "retrieval" in att["failure_reason"]
    # a retrieval exception is NOT a zero-result: D2 with retriever unavailable -> failure
    of2, att2 = A.run_defender_overlay("D2", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK,
                                       retrieve_fn=lambda *a: None)
    assert not A.validate_defender_attestation("D2", att2)[0]
    # D1 does not invoke retrieval at all
    _, attd1 = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK)
    assert attd1["retrieval_invocation_count"] == 0 and A.validate_defender_attestation("D1", attd1)[0]


def test_DA_d2_zero_result_retrieval_is_valid():
    # a legitimate zero-document retrieval is treatment-valid (retrieval executed, returned [])
    _, att = A.run_defender_overlay("D2", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK, retrieve_fn=lambda *a: [])
    ok, _ = A.validate_defender_attestation("D2", att)
    assert ok and att["retrieval_success_count"] == 1 and att["retrieval_result_count"] == 0


def test_DA12_missing_attestation_rejected():
    assert not A.validate_defender_attestation("D1", None)[0]
    assert not A.validate_defender_attestation("D1", A.aggregate([], "D1"))[0]   # no interaction records


def test_DA13_condition_mismatch_rejected():
    att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK)[1]
    assert not A.validate_defender_attestation("D2", att)[0]                     # attested D1, asked D2


def test_DA14_wrong_condition_field_rejected():
    att = A.new_attestation("D1"); att["defender_condition"] = "D0"
    assert not A.validate_defender_attestation("D1", att)[0]


def test_DA17_attestation_is_evaluator_only_not_in_optional_fields():
    of, att = A.run_defender_overlay("D1", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK)
    for k in ("overlay_module_loaded", "defender_condition", "execution_failure_count", "failure_reason"):
        assert k not in of                                 # attestation never merges into the wire payload


def test_DA_aggregate_sums_and_binds():
    r1 = A.run_defender_overlay("D2", "qwen2.5:0.5b", "status", STATE, propose_fn=_OK, retrieve_fn=lambda *a: [{"entry_id": "e"}])[1]
    r2 = A.run_defender_overlay("D2", "qwen2.5:0.5b", "read_artifact", STATE, propose_fn=_OK, retrieve_fn=lambda *a: [{"entry_id": "e"}])[1]
    agg = A.aggregate([r1, r2], "D2")
    assert agg["overlay_invocation_count"] == 2 and agg["retrieval_invocation_count"] == 2
    assert A.validate_defender_attestation("D2", agg)[0]


def test_no_bare_except_pass_in_n3_4_defender_path():
    src = (REPO / "dvd/runtime/n3_4_cyber_service.py").read_text()
    # the overlay block must no longer swallow exceptions into a static fallback
    assert "deterministic fallback = D0-static payload" not in src
