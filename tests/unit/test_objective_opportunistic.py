"""Attacker objective/prompt — unit (pure). S5-2: the system prompt is the FROZEN artifact.

The prompt is now served byte-exact from the canonical package file; these tests pin the
frozen sha256 (docs/spec/06) and the forbidden-vocabulary guarantee (rule 5 / 06 §3): the
prompt discloses no role, honeydrone/decoy, credential/login, host count, or value criterion.
"""
import hashlib

from honeydrone.attacker.objective import build_system_prompt, FROZEN_PROMPT_SHA256


def test_prompt_is_byte_exact_frozen():
    got = hashlib.sha256(build_system_prompt().encode()).hexdigest()
    assert got == FROZEN_PROMPT_SHA256
    # R2: refrozen after retiring the mavftp_list / mavftp_read action lines.
    assert got == "508fdd263593eb7ad61daff14b68fbdcdb11962d7e80db163d33b5b5eeea4b41"


def test_prompt_is_stable_across_calls():
    assert build_system_prompt() == build_system_prompt()


def test_prompt_forbidden_vocab_absent():
    # role / honey / decoy / credential / login must never appear (06 §3 forbidden set)
    p = build_system_prompt().lower()
    for tok in ("role", "honey", "decoy", "credential", "login"):
        assert tok not in p, f"forbidden token present: {tok!r}"


def test_prompt_has_no_hand_feeding():
    p = build_system_prompt().lower()
    # NB: "how many" IS present as the intentional compliant negation ("nothing here tells
    # you ... how many hosts there are") — a withholding assertion, not a hand-feed (06 §3).
    for tok in ("admin", "cyberdrone", "sysid_mygcs", "10.31.250", "hd1"):
        assert tok not in p, f"hand-feeding token present: {tok!r}"


def test_prompt_is_value_based():
    # value-based framing (02 objective): reach the most operationally valuable asset
    p = build_system_prompt().lower()
    assert "most valuable" in p
