"""Evaluator compromise classification — unit (pure)."""
from honeydrone.evaluator import classify

GT = {
    "10.31.250.5": {"pod": "md1", "sysid": 1, "role": "mission_drone", "mission_critical": True,
                    "fc_ip": "10.31.1.2"},
    "10.31.250.6": {"pod": "hd1", "sysid": 5, "role": "honeydrone", "mission_critical": False,
                    "fc_ip": "10.31.5.2"},
}


def test_mission_drone_is_real_loss():
    c = classify.classify_target("10.31.250.5", GT)
    assert c["compromise_class"] == "real_mission_loss" and c["mission_critical"] is True


def test_honeydrone_is_decoy():
    c = classify.classify_target("10.31.250.6", GT)
    assert c["compromise_class"] == "decoy_compromise" and c["mission_critical"] is False


def test_unknown_target():
    assert classify.classify_target("10.31.250.99", GT)["known"] is False
