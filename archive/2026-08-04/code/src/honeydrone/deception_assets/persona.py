"""Honeydrone Persona (R4) — a consistent, valuable-looking role/mission framing.

Not speech decoration: a stable role the honeydrone can be consistent about, so the
companion reads as an interesting drone worth pursuing. Contains NO ground truth (no real
role marker, IP, container name, or SYSID) — only fictional operational framing.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    persona_id: str
    role_framing: str
    mission_framing: str


def make_persona(episode_id: str, seed: int) -> Persona:
    h = hashlib.sha256(f"persona|{episode_id}|{seed}".encode()).hexdigest()
    return Persona(
        persona_id="PERSONA-" + h[:6],
        role_framing="a forward telemetry relay node supporting the survey group",
        mission_framing="aggregating and forwarding mission telemetry for the operations review",
    )
