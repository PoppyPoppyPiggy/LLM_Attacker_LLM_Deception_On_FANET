"""Episode-scoped decoy credential (R4). Principle reused from archive2/src/deception/decoy.py.

The credential is BAIT: valid ONLY on the honeydrone shadow backend for the current
episode. It deliberately does NOT reuse the real DVD login (admin/cyberdrone); it carries
``real_system_usable = False`` and is discarded on episode reset. That it fails on a real
DVD service is proven by an actual POST to a real mission-drone /login (the negative
control), never by a code short-circuit.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

REAL_ADMIN = ("admin", "cyberdrone")   # the real DVD login — NEVER reused as a decoy


@dataclass
class DecoyCredential:
    credential_id: str
    username: str
    password: str
    episode_id: str
    breadcrumb_id: str
    real_system_usable: bool = False
    active: bool = True


def make_decoy_credential(episode_id: str, seed: int, breadcrumb_id: str) -> DecoyCredential:
    h = hashlib.sha256(f"decoy|{episode_id}|{seed}".encode()).hexdigest()
    username = "relaymaint"                 # decoy operator name — NOT 'admin'
    password = "svc-" + h[16:24]            # episode-scoped secret — NOT 'cyberdrone'
    assert (username, password) != REAL_ADMIN
    return DecoyCredential(
        credential_id="DECOY-CRED-" + h[:8],
        username=username, password=password,
        episode_id=episode_id, breadcrumb_id=breadcrumb_id,
        real_system_usable=False, active=True)


def matches(cred: DecoyCredential, username: str | None, password: str | None) -> bool:
    return bool(cred) and cred.active and username == cred.username and password == cred.password
