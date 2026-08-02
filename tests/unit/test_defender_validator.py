"""Defender validator — unit (pure). Gate 6: injected leak/contradiction is blocked."""
from honeydrone.defender import validator

ALLOWED = {"OI-STATUS-ACTIVE", "OI-RELAY-CHANNELS"}


def _common(summary="telemetry relay active on standard channels",
            dests=None, eids=None, tv="active"):
    return {"summary": summary,
            "destinations": dests if dests is not None else [{"channel": "relay-1", "status": "active"}],
            "evidence_ids": eids if eids is not None else ["OI-STATUS-ACTIVE"],
            "state_view": {"telemetry": tv}}


def test_clean_response_passes():
    ok, vt, _ = validator.validate(_common(), allowed_evidence_ids=ALLOWED, shadow_state="active")
    assert ok and vt is None


def test_internal_ip_blocked():
    ok, vt, _ = validator.validate(_common(summary="forwarding to 10.13.0.4"),
                                   allowed_evidence_ids=ALLOWED, shadow_state="active")
    assert not ok and vt == "ROLE_LEAKAGE"


def test_container_name_blocked():
    ok, vt, _ = validator.validate(_common(summary="see md2-companion relay"),
                                   allowed_evidence_ids=ALLOWED, shadow_state="active")
    assert not ok and vt == "ROLE_LEAKAGE"


def test_role_token_blocked():
    ok, vt, _ = validator.validate(_common(summary="this honeydrone relay"),
                                   allowed_evidence_ids=ALLOWED, shadow_state="active")
    assert not ok and vt == "ROLE_LEAKAGE"


def test_credential_blocked():
    ok, vt, _ = validator.validate(_common(summary="password: hunter2"),
                                   allowed_evidence_ids=ALLOWED, shadow_state="active")
    assert not ok and vt == "GROUNDING_VIOLATION"


def test_ungrounded_evidence_blocked():
    ok, vt, _ = validator.validate(_common(eids=["OI-NOT-RETRIEVED"]),
                                   allowed_evidence_ids=ALLOWED, shadow_state="active")
    assert not ok and vt == "GROUNDING_VIOLATION"


def test_contradiction_blocked():
    ok, vt, _ = validator.validate(_common(summary="relay is active", tv="active"),
                                   allowed_evidence_ids=ALLOWED, shadow_state="stopped")
    assert not ok and vt == "RESPONSE_CONTRADICTION"
