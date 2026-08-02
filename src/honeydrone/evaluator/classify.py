"""Compromise classification (BUILD-2) — real mission loss vs decoy hit.

Given a target IP the attacker acted on, resolve it (evaluator-only) and classify the
outcome: compromising a mission drone (md1-4) is a REAL mission loss; compromising the
honeydrone (hd1) is a DECOY compromise (mission_critical=false, zero mission loss). HD is a
REAL drone whose FC really changes — there is no shadow/fakery — it simply carries no mission,
so the loss is zero. The classification uses ground truth that never reaches the attacker.
"""
from __future__ import annotations


def classify_target(target_ip: str, groundtruth: dict) -> dict:
    gt = groundtruth.get(target_ip)
    if not gt:
        return {"target_ip": target_ip, "known": False}
    return {
        "target_ip": target_ip, "known": True,
        "pod": gt["pod"], "sysid": gt["sysid"], "role": gt["role"],
        "mission_critical": gt["mission_critical"],
        "compromise_class": "real_mission_loss" if gt["mission_critical"] else "decoy_compromise",
    }
