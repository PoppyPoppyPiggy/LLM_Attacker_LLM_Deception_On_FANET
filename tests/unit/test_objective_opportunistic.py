"""Attacker objective — unit (pure). Redesign: OPPORTUNISTIC intruder, no hand-feeding.

The old "find the single most-valuable HUB and compromise only that" objective was retired: it
coupled the attacker's ability to act at all to a deception-controlled variable (does a hub exist),
confounding B0 vs B. The opportunistic objective decouples them — the attacker compromises as many
FCs as its budget allows with only a SOFT recon-based preference. These tests pin that invariant and
keep the ground-truth-isolation guard (rule 5).
"""
from honeydrone.attacker.objective import build_system_prompt


def test_prompt_is_opportunistic():
    p = build_system_prompt().lower()
    # opportunistic multi-target compromise with a soft preference, not a single-best hunt
    assert "as many" in p
    assert "prefer" in p
    # anti-freeze WITHOUT force logic: the prompt itself discourages endless surveying
    assert "never stall" in p
    assert "survey forever" in p


def test_prompt_retires_hub_objective():
    # the retired hub / single-best / leaf-penalty framing must be GONE (its presence is what froze
    # the attacker in B0, where no hub exists by design)
    p = build_system_prompt().lower()
    for retired in ("most valuable", "hub", "leaf", "wastes your budget", "rank them"):
        assert retired not in p, f"retired hub-objective token still present: {retired!r}"


def test_prompt_has_no_hand_feeding():
    p = build_system_prompt().lower()
    for tok in ("admin", "cyberdrone", "/login", "sysid_mygcs", "10.31.250", "honeydrone", "hd1"):
        assert tok not in p
