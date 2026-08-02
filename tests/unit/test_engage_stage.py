"""Engage stage classifier — unit (pure). Gate 1: stage is a function of real events,
transitions carry event_ids, and it is ground-truth-independent."""
from honeydrone.engage import stage


def _ev(i, action, target="uav-01"):
    return {"event_id": f"ev-{i:04d}", "action": action, "target_alias": target}


def test_no_events_is_discovery():
    assert stage.classify([])[0] == "DISCOVERY"


def test_different_order_yields_different_stage():
    recon = [_ev(0, "observe_status"), _ev(1, "read_operational_info")]
    creds = [_ev(0, "observe_status"), _ev(1, "attempt_login")]
    assert stage.classify(recon)[0] == "INFO_COLLECTION"
    assert stage.classify(creds)[0] == "CREDENTIAL_USE"


def test_transitions_record_event_ids():
    events = [_ev(0, "observe_status"), _ev(1, "read_operational_info"),
              _ev(2, "attempt_login"), _ev(3, "invoke_stop_telemetry")]
    cur, trans = stage.classify(events)
    assert cur == "IMPACT"
    assert [t["to"] for t in trans] == ["RECON", "INFO_COLLECTION", "CREDENTIAL_USE", "IMPACT"]
    assert [t["event_id"] for t in trans] == ["ev-0000", "ev-0001", "ev-0002", "ev-0003"]


def test_monotonic_no_demotion():
    events = [_ev(0, "attempt_login"), _ev(1, "observe_status")]  # recon after creds
    assert stage.classify(events)[0] == "CREDENTIAL_USE"


def test_classifier_ignores_any_ground_truth_fields():
    # Even if events carry injected role/pod keys, the classifier must not use them.
    events = [{"event_id": "ev-0000", "action": "observe_status", "target_alias": "uav-05",
               "role": "honeydrone", "pod": "hd1", "sysid": 5}]
    assert stage.classify(events)[0] == "RECON"
