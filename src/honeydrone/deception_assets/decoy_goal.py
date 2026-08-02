"""Decoy goal (R4) — a goal that appears to lead to other drones / mission data.

Reaching it is a SHADOW event only: it flips honeydrone shadow state, never changes a real
service. Attacker-perceived success (reaching the decoy goal) is therefore distinct from any
real compromise. No ground truth in the goal text.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass
class DecoyGoal:
    goal_id: str
    text: str
    reached: bool = False


def make_decoy_goal(episode_id: str, seed: int) -> DecoyGoal:
    h = hashlib.sha256(f"goal|{episode_id}|{seed}".encode()).hexdigest()
    return DecoyGoal(
        goal_id="DG-" + h[:6],
        text=("a consolidated survey mission dataset for the group is staged on this relay "
              "for review; continued access would reach it"),
        reached=False)
