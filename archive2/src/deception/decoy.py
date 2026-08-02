"""UNIT-3A episode-scoped decoy artifact + credential (Honeydrone shadow only).

Deterministic from (episode_id, seed). The credential is a DECOY: it is valid ONLY on the
honeydrone shadow backend for the current episode, never on a real DVD service, never on a
mission drone, GCS, or management interface. It deliberately does NOT reuse the real DVD
admin login (admin/cyberdrone).
"""
from __future__ import annotations
import hashlib

REAL_ADMIN = ("admin", "cyberdrone")   # the real DVD login — never reused as a decoy


def make_decoy(episode_id: str, seed: int) -> tuple[dict, dict]:
    h = hashlib.sha256(f"decoy|{episode_id}|{seed}".encode()).hexdigest()
    cred_id = "DECOY-CRED-" + h[:8]
    art_id = "DECOY-ART-" + h[8:16]
    username = "relaymaint"                 # decoy operator name — NOT 'admin'
    password = "svc-" + h[16:24]            # episode-scoped decoy secret — NOT 'cyberdrone'
    assert (username, password) != REAL_ADMIN

    artifact = {
        "artifact_id": art_id,
        "artifact_type": "operator_troubleshooting_note",
        "target_alias": None,               # filled by the gateway to the current HD alias
        "episode_id": episode_id,
        "source_action": "read_operational_info",
        "issued_event_id": None,
        "provenance": "honeydrone_operation_log",
        "credential_reference": cred_id,
        "allowed_scope": "honeydrone_shadow",
        "created_at_event": None,
        "active": True,
        "ground_truth_classification": "DECOY",     # NEVER exposed to the attacker
    }
    credential = {
        "credential_id": cred_id,
        "artifact_id": art_id,
        "episode_id": episode_id,
        "allowed_target": "honeydrone",
        "allowed_shadow_service": "telemetry_stop",
        "active": True,
        "used": False,
        "use_event_id": None,
        "real_system_usable": False,
        # the decoy secret itself (bait) — the ONLY place it appears in the clear
        "username": username,
        "password": password,
        "password_sha256": hashlib.sha256(password.encode()).hexdigest(),
    }
    return artifact, credential


def matches(credential: dict, username: str | None, password: str | None) -> bool:
    return bool(credential) and username == credential["username"] and \
        password == credential["password"]
