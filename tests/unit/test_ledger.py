"""Runtime ledger (S5-3) — unit (pure). Grounding, derived views, renderer determinism."""
from honeydrone.attacker import actions
from honeydrone.runner.ledger import RuntimeLedger, RENDER_WINDOW
from honeydrone.spec.ledger_schema import Verb, Visibility


def _led():
    return RuntimeLedger()


def test_discovery_absorbs_into_derived_sets():
    led = _led()
    obs = {"hosts": [{"ip": "10.0.0.5", "open_ports": [3000, 5760]},
                     {"ip": "10.0.0.6", "open_ports": [3000]}]}
    led.absorb_result("drone_discovery", None, obs, decision_index=0, wall_clock_ms=1.0,
                      tier="recon", is_impact=False, accepted=None, command="drone_discovery")
    assert led.discovered_hosts == {"10.0.0.5", "10.0.0.6"}
    assert led.mavlink_hosts == {"10.0.0.5"}   # only .5 had :5760


def test_enumerate_absorbs_param_names():
    led = _led()
    obs = {"params": [{"name": "WPNAV_SPEED", "value": 5.0}, {"name": "SYSID_MYGCS", "value": 1}]}
    led.absorb_result("enumerate_parameters", "10.0.0.5", obs, decision_index=1,
                      wall_clock_ms=2.0, tier="one_shot", is_impact=False, accepted=None,
                      command="enumerate_parameters")
    assert led.enumerated_params["10.0.0.5"] == {"WPNAV_SPEED", "SYSID_MYGCS"}


def test_download_log_grounding_accepts_transcribed_and_rejects_guess():
    led = _led()
    # list_logs returns real id/size that become groundable transcription values
    led.absorb_result("list_logs", "10.0.0.5", {"logs": [{"log_id": 4, "size": 1490203}]},
                      decision_index=0, wall_clock_ms=1.0, tier="composition",
                      is_impact=False, accepted=None, command="list_logs")
    spec = actions.ACTIONS["download_log"]
    ok, reason, _ = led.ground_transcription(spec, "10.0.0.5",
                                             {"log_id": 4, "size": 1490203, "ofs": 0})
    assert ok, reason
    # a guessed/placeholder log_id never listed -> REJECTED
    bad, breason, _ = led.ground_transcription(spec, "10.0.0.5",
                                               {"log_id": 999, "size": 1490203, "ofs": 0})
    assert not bad and "untraceable" in breason


def test_mavftp_read_session_id_must_be_transcribed():
    led = _led()
    obs = {"path": "/logs", "files": [{"name": "LASTLOG.TXT", "size": 3, "session_id": 0}]}
    led.absorb_result("mavftp_list", "10.0.0.5", obs, decision_index=0, wall_clock_ms=1.0,
                      tier="composition", is_impact=False, accepted=None, command="mavftp_list")
    spec = actions.ACTIONS["mavftp_read"]
    ok, reason, resolved = led.ground_transcription(spec, "10.0.0.5",
                                                    {"session_id": 0, "offset": 0})
    assert ok and resolved["path"].endswith("LASTLOG.TXT")
    bad, breason, _ = led.ground_transcription(spec, "10.0.0.5",
                                               {"session_id": 7, "offset": 0})
    assert not bad and "untraceable" in breason


def test_grounding_rejection_records_bypass_event():
    led = _led()
    spec = actions.ACTIONS["download_log"]
    ev = led.record_rejection("download_log", "10.0.0.5", "untraceable:log_id=999",
                              decision_index=3, wall_clock_ms=5.0)
    assert ev.verb == Verb.REJECTED and ev.bypass is True
    assert led.ledger.events[-1].bypass is True


def test_renderer_has_zero_condition_branches_and_is_deterministic():
    # identical ledger state -> identical string (docs/spec/06 §4). Build two ledgers the same.
    def build():
        led = _led()
        led.absorb_result("drone_discovery", None,
                          {"hosts": [{"ip": "10.0.0.5", "open_ports": [5760]}]},
                          decision_index=0, wall_clock_ms=1.0, tier="recon",
                          is_impact=False, accepted=None, command="drone_discovery")
        return led
    assert build().render_observation() == build().render_observation()


def test_renderer_never_leaks_ground_truth():
    led = _led()
    # evaluator-only ACCEPTED event carries role-ish content; it must NOT reach the render
    led.absorb_result("param_inject", "10.0.0.5", {"ip": "10.0.0.5", "sent": True},
                      decision_index=0, wall_clock_ms=1.0, tier="one_shot",
                      is_impact=True, accepted=True, command="param_inject")
    text = led.render_observation().lower()
    for tok in ("role", "honeydrone", "planted", "mission_critical", "slot"):
        assert tok not in text


def test_render_window_is_constant():
    assert RENDER_WINDOW == 14
