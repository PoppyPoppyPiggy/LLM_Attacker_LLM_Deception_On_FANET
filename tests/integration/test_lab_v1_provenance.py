#!/usr/bin/env python3
"""LAB-V1 increment E gate — unified event provenance schema (§29/§30, evaluator segregation §17)."""
from __future__ import annotations

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import provenance as P          # noqa: E402


def _sess():
    s = P.new_session_id()
    return s, P.episode_id(s, "SC_N0_survey", "D-LR")


def test_E_correlation_ids_present():
    s, ep = _sess()
    ev = P.make_event(event_type="attacker_action", session_id=s, scenario_id="SC_N0_survey", episode=ep,
                      condition="D-LR", logical_time=2, action_k=0,
                      attacker={"model": "qwen2.5:7b"}, network={"omnet_trace_id": "T"})
    for k in ("lab_session_id", "scenario_id", "episode_id", "turn_id", "action_id", "request_id"):
        assert ev[k]
    assert ev["turn_id"].endswith("-t2") and ev["action_id"].endswith("-t2-a0")


def test_E_schema_version_and_validate():
    s, ep = _sess()
    ev = P.make_event(event_type="net", session_id=s, scenario_id="x", episode=ep, condition="D0",
                      logical_time=0, network={"reachable": True})
    assert P.validate_event(ev)["schema_version"] == "lab-event-1.0"


def test_E_missing_common_field_fails():
    with pytest.raises(ValueError, match="missing common fields"):
        P.validate_event({"schema_version": "lab-event-1.0"})


def test_E_evaluator_truth_segregated_ok():
    s, ep = _sess()
    ev = P.make_event(event_type="defender", session_id=s, scenario_id="x", episode=ep, condition="D-LR",
                      logical_time=1, defender={"retrieval_invoked": True, "presentation_index": 3},
                      evaluator={"is_honeytoken": True, "lure_stage_id": "L2", "ground_truth_role": "deception"})
    assert P.validate_event(ev)["_evaluator"]["is_honeytoken"] is True   # allowed inside _evaluator


def test_E_evaluator_truth_leak_fails():
    s, ep = _sess()
    # is_honeytoken placed in an attacker-visible section -> must fail closed
    ev = P.make_event(event_type="defender", session_id=s, scenario_id="x", episode=ep, condition="D-LR",
                      logical_time=1, defender={"is_honeytoken": True})
    with pytest.raises(ValueError, match="leaked into attacker-visible"):
        P.validate_event(ev)


def test_E_unknown_section_rejected():
    s, ep = _sess()
    with pytest.raises(ValueError, match="unknown section"):
        P.make_event(event_type="x", session_id=s, scenario_id="x", episode=ep, condition="D0",
                     logical_time=0, bogus={"a": 1})


def test_E_log_emit_and_reconstruct(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "PROV_ROOT", tmp_path)
    s, ep = _sess()
    log = P.LabEventLog(s, "SC_N0_survey", ep)
    log.emit(event_type="fanet", condition="D-LR", logical_time=1, network={"reachable": True})
    log.emit(event_type="attacker_action", condition="D-LR", logical_time=0, attacker={"model": "7b"})
    log.emit(event_type="defender", condition="D-LR", logical_time=1, defender={"retrieval_invoked": True})
    rec = log.reconstruct()
    assert [e["logical_time"] for e in rec] == [0, 1, 1]         # ordered by logical_time, not wall-clock
    assert (tmp_path / ("%s.jsonl" % ep)).exists()


def test_E_scientific_episode_defaults_false():
    s, ep = _sess()
    ev = P.make_event(event_type="x", session_id=s, scenario_id="x", episode=ep, condition="D0", logical_time=0)
    assert ev["scientific_episode"] is False
