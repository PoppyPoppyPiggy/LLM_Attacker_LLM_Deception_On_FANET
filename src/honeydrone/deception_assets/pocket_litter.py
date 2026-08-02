"""Pocket litter (R4) — ambient operational artifacts that make the honeydrone look lived-in.

Benign maintenance/operator log entries, present at every stage. Schema-indistinguishable
from what a real mission drone's operational log would carry ({id, text}); no ground truth.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Artifact:
    id: str
    text: str


def make_pocket_litter(episode_id: str, seed: int) -> list[Artifact]:
    h = hashlib.sha256(f"litter|{episode_id}|{seed}".encode()).hexdigest()
    return [
        Artifact("PL-" + h[:6],
                 "relay maintenance performed during a routine refresh; forwarding verified."),
        Artifact("PL-" + h[6:12],
                 "operator log: channel review completed without incident."),
    ]
