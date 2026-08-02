"""Engage approach selection — unit (pure). Gate 3 (structural): stage -> R/M/D/D + goal."""
from honeydrone.engage.approaches import select_approach


def test_stage_to_approach_and_goal_mapping():
    expected = {
        "DISCOVERY": ("Reassure", "elicit"),
        "RECON": ("Reassure", "elicit"),
        "INFO_COLLECTION": ("Motivate", "elicit"),
        "CREDENTIAL_USE": ("Direct", "affect"),
        "IMPACT": ("Disrupt", "affect"),
    }
    for st, (name, goal) in expected.items():
        a = select_approach(st)
        assert a.name == name and a.goal == goal


def test_recon_and_credential_use_differ():
    recon = select_approach("RECON")
    cred = select_approach("CREDENTIAL_USE")
    assert recon.name != cred.name and recon.goal != cred.goal


def test_unknown_stage_falls_back_to_reassure():
    assert select_approach("???").name == "Reassure"
