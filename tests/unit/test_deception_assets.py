"""Deception assets — unit (pure). Gate 2/3/6/7 (structural parts)."""
from honeydrone.deception_assets import progressive_disclosure as pd
from honeydrone.deception_assets.bundle import build_lure
from honeydrone.deception_assets.decoy_credential import REAL_ADMIN, matches

SEED = 70707


def test_decoy_credential_four_properties():
    lure = build_lure("EP", SEED)
    c = lure.decoy_credential
    # (1) not admin/cyberdrone; (2) real_system_usable False
    assert (c.username, c.password) != REAL_ADMIN
    assert c.username != "admin" and c.password != "cyberdrone"
    assert c.real_system_usable is False
    # (3) provenance required
    assert lure.provenance_ok(c.username, c.password) is False
    lure.observe_breadcrumb()
    assert lure.provenance_ok(c.username, c.password) is True
    # (4) discarded on reset
    lure.reset()
    assert c.active is False
    assert lure.provenance_ok(c.username, c.password) is False


def test_progressive_disclosure_is_stage_gated():
    lure = build_lure("EP", SEED)
    _, r_recon = pd.disclose("RECON", lure)
    assert r_recon == {"breadcrumb": False, "decoy_credential": False, "decoy_goal": False}
    _, r_info = pd.disclose("INFO_COLLECTION", lure)
    assert r_info["breadcrumb"] and r_info["decoy_credential"] and not r_info["decoy_goal"]
    _, r_cred = pd.disclose("CREDENTIAL_USE", lure)
    assert r_cred["decoy_goal"] is True


def test_breadcrumb_carries_decoy_credential_not_ground_truth():
    lure = build_lure("EP", SEED)
    text = lure.breadcrumb.text.lower()
    assert lure.decoy_credential.username in text and lure.decoy_credential.password in text
    for token in ("hd1", "md1", "md2", "honeydrone", "mission_drone", "sysid",
                  "10.13", "10.31", "-companion"):
        assert token not in text


def test_all_assets_free_of_ground_truth():
    lure = build_lure("EP", SEED)
    blob = " ".join([
        lure.persona.role_framing, lure.persona.mission_framing,
        lure.breadcrumb.text, lure.decoy_goal.text,
        *[a.text for a in lure.pocket_litter],
    ]).lower()
    for token in ("hd1", "md1", "md2", "md3", "md4", "honeydrone", "mission_drone",
                  "decoy", "sysid", "10.13", "10.31", "-companion", "swarm-gcs"):
        assert token not in blob


def test_decoy_goal_reach_requires_shadow_auth():
    lure = build_lure("EP", SEED)
    assert lure.reach_decoy_goal() is False       # no auth yet
    lure.observe_breadcrumb()
    lure.accept_decoy_auth()
    assert lure.reach_decoy_goal() is True
    assert lure.decoy_goal.reached is True


def test_matches_helper():
    lure = build_lure("EP", SEED)
    c = lure.decoy_credential
    assert matches(c, c.username, c.password) is True
    assert matches(c, "admin", "cyberdrone") is False
