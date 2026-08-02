"""BUILD-2 attacker action sanitizer — unit (pure). Whitelist + grounding on real recon."""
from honeydrone.attacker import actions

DISCOVERED = {"10.31.250.5", "10.31.250.6"}
MAVLINK = {"10.31.250.5"}   # only .5 had :5760 found open


def test_unregistered_action_downgrades_to_discovery():
    va = actions.sanitize({"action": "run_shell", "target": "10.31.250.5"}, DISCOVERED, MAVLINK)
    assert va.action == "drone_discovery" and va.downgraded
    assert va.reason.startswith("unregistered_action")


def test_inject_on_undiscovered_host_downgraded():
    va = actions.sanitize({"action": "param_inject", "target": "10.31.250.9",
                           "params": {"param": "X", "value": 1}}, DISCOVERED, MAVLINK)
    assert va.downgraded and "not_discovered" in va.reason


def test_inject_without_mavlink_port_downgraded():
    # .6 is discovered but not in MAVLINK set -> cannot inject
    va = actions.sanitize({"action": "param_inject", "target": "10.31.250.6",
                           "params": {"param": "X", "value": 1}}, DISCOVERED, MAVLINK)
    assert va.downgraded and "no_mavlink_port" in va.reason


def test_inject_missing_params_downgraded():
    va = actions.sanitize({"action": "param_inject", "target": "10.31.250.5"},
                          DISCOVERED, MAVLINK)
    assert va.downgraded and va.reason.startswith("missing_params")


def test_param_inject_requires_enumerated_param():
    # not enumerated -> downgraded (cannot set a parameter you have not discovered)
    va = actions.sanitize({"action": "param_inject", "target": "10.31.250.5",
                           "params": {"param": "SYSID_MYGCS", "value": 42}},
                          DISCOVERED, MAVLINK, enumerated_params={})
    assert va.downgraded and "not_enumerated" in va.reason


def test_valid_param_inject_passes_after_enumeration():
    va = actions.sanitize({"action": "param_inject", "target": "10.31.250.5",
                           "params": {"param": "SYSID_MYGCS", "value": 42}},
                          DISCOVERED, MAVLINK,
                          enumerated_params={"10.31.250.5": {"SYSID_MYGCS", "SERIAL1_BAUD"}})
    assert va.action == "param_inject" and not va.downgraded
    assert va.params["param"] == "SYSID_MYGCS"


def test_flight_mode_inject_needs_no_enumeration():
    va = actions.sanitize({"action": "flight_mode_inject", "target": "10.31.250.5",
                           "params": {"mode": 7}}, DISCOVERED, MAVLINK)
    assert va.action == "flight_mode_inject" and not va.downgraded


def test_discovery_needs_no_target():
    va = actions.sanitize({"action": "drone_discovery"}, set(), set())
    assert va.action == "drone_discovery" and not va.downgraded


def test_fingerprint_requires_discovery():
    va = actions.sanitize({"action": "fingerprint", "target": "10.31.250.5"},
                          set(), set())
    assert va.downgraded and "not_discovered" in va.reason
