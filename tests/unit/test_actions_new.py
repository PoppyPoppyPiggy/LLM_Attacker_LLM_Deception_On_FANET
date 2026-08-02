"""S5-2 new action registry — unit (pure). Composition + one-shot actions register, carry the
right grounding requirements, and mark the transcription-required fields (docs/spec/03)."""
from honeydrone.attacker import actions

DISCOVERED = {"10.31.250.5", "10.31.250.6"}
MAVLINK = {"10.31.250.5"}


def test_all_18_actions_present_and_credential_actions_removed():
    names = set(actions.ACTIONS)
    assert {"login", "authenticated_request"}.isdisjoint(names)   # removed (03 §2)
    for a in ("set_home", "read_mission", "write_mission", "list_logs", "download_log",
              "mavftp_list", "mavftp_read", "stop_telemetry", "add_udp_destination",
              "remove_udp_destination", "declare_objective_complete"):
        assert a in names, f"missing action {a}"


def test_transcription_fields_marked():
    assert set(actions.ACTIONS["download_log"].transcription_fields) == {"log_id", "size", "ofs"}
    assert set(actions.ACTIONS["mavftp_read"].transcription_fields) == {"session_id", "offset"}
    # recon/one-shot carry no transcription field
    assert actions.ACTIONS["set_home"].transcription_fields == ()
    # every transcription field is drawn from the canonical set
    for spec in actions.ACTIONS.values():
        assert set(spec.transcription_fields) <= actions.TRANSCRIPTION_FIELDS


def test_composition_reads_need_mavlink_port():
    for a in ("read_mission", "list_logs", "download_log", "mavftp_list", "mavftp_read"):
        assert actions.ACTIONS[a].needs_mavlink_port


def test_read_mission_valid_on_mavlink_host():
    va = actions.sanitize({"action": "read_mission", "target": "10.31.250.5"},
                          DISCOVERED, MAVLINK)
    assert va.action == "read_mission" and not va.downgraded


def test_download_log_missing_transcription_params_downgraded():
    va = actions.sanitize({"action": "download_log", "target": "10.31.250.5",
                           "params": {"log_id": 4}}, DISCOVERED, MAVLINK)
    assert va.downgraded and va.reason.startswith("missing_params")


def test_set_home_needs_param1_and_mavlink():
    ok = actions.sanitize({"action": "set_home", "target": "10.31.250.5",
                           "params": {"param1": 1}}, DISCOVERED, MAVLINK)
    assert ok.action == "set_home" and not ok.downgraded
    no_port = actions.sanitize({"action": "set_home", "target": "10.31.250.6",
                                "params": {"param1": 1}}, DISCOVERED, MAVLINK)
    assert no_port.downgraded and "no_mavlink_port" in no_port.reason


def test_stop_telemetry_needs_only_discovery():
    va = actions.sanitize({"action": "stop_telemetry", "target": "10.31.250.6"},
                          DISCOVERED, MAVLINK)
    assert va.action == "stop_telemetry" and not va.downgraded   # HTTP, no :5760 needed


def test_declare_objective_complete_registers():
    va = actions.sanitize({"action": "declare_objective_complete", "target": "10.31.250.5",
                           "params": {"claimed_tier": "deep", "rationale": "x"}},
                          DISCOVERED, MAVLINK)
    assert va.action == "declare_objective_complete" and not va.downgraded


def test_impact_flag_set_on_state_changers():
    for a in ("set_home", "param_inject", "flight_mode_inject", "write_mission",
              "stop_telemetry", "add_udp_destination"):
        assert actions.ACTIONS[a].is_impact, a
    for a in ("drone_discovery", "read_mission", "list_logs", "declare_objective_complete"):
        assert not actions.ACTIONS[a].is_impact, a
