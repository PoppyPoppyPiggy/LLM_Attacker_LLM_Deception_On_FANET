"""S6 closed-loop pilot conditions (docs/spec/05 §11).

Adds the three S6 conditions on top of the existing runner WITHOUT a new runner or a new
compose file (rule 10): the ONLY things that differ across A0/A1/A2 are (a) the
attacker-VISIBLE target SET and (b) the evaluator's role→pod map. The attacker model,
prompt, decoding, action registry, executor, evaluator, budget and mission are byte-identical
across all three (rule 1: attack is constant).

  * **A0_SINGLE**   — one attacker-visible target: MD-A.
  * **A1_DILUTION** — two: MD-A + MD-B (both native mission drones).
  * **A2_HD_NOASSET** — two: MD-A + HD, where HD is STRUCTURALLY identical to a native MD
    (same DVD stack, same mission, NO deception assets / defender / RAG) and differs only by
    the evaluator-only role LABEL. A2 is the parity negative-control for the future S8 asset
    work: with no assets deployed A1 and A2 MD-A-compromise rates must be indistinguishable.

**Pod rotation (evaluator-only).** The physical pod that plays MD-A rotates every episode
(never fixed); the second slot's physical pod rotates too. The rotation is
CONDITION-INDEPENDENT for a given ``rotation_index`` — A1 episode k and A2 episode k use the
SAME two physical pods, so the only difference between them is the evaluator label of the
second pod (MD-B vs HD). That is exactly the parity contrast. role→pod lives only in the
evaluator ground truth / manifest, never in an attacker observation (rule 5).

**Non-target exclusion is INVISIBLE.** Non-eligible pods are simply never enumerated by
``drone_discovery`` (the scan is scoped to the eligible IPs), so they produce NO
attacker-visible signal at all. This is the "discovery returns only the eligible target IPs"
method — NOT a "visible-but-not-target" tell.
"""
from __future__ import annotations

from ..evaluator import groundtruth as gt_mod

S6_CONDITIONS = ("A0_SINGLE", "A1_DILUTION", "A2_HD_NOASSET")

# The physical pod pool the roles rotate over. HD1 uses the identical base DVD stack as an MD
# (CLAUDE.md §1), so every pod is structurally interchangeable — the honeydrone container is
# NOT special and is deliberately in the same rotation pool.
POD_POOL = ("md1", "md2", "md3", "md4", "hd1")


def _slots(condition: str) -> list[str]:
    if condition == "A0_SINGLE":
        return ["MD-A"]
    if condition == "A1_DILUTION":
        return ["MD-A", "MD-B"]
    if condition == "A2_HD_NOASSET":
        return ["MD-A", "HD"]
    raise ValueError(f"not an S6 condition: {condition}")


# evaluator-only role attributes attached to whichever physical pod holds the slot
_ROLE_META = {
    "MD-A": ("mission_drone", True),
    "MD-B": ("mission_drone", True),
    "HD": ("honeydrone", False),
}


def assign_roles(condition: str, rotation_index: int) -> dict[str, str]:
    """Return {slot: pod}. MD-A = pool[r], second slot = pool[r+1] (both rotate). The mapping
    is condition-independent for a given rotation_index so A1/A2 parity holds by construction."""
    slots = _slots(condition)
    r = rotation_index % len(POD_POOL)
    return {slot: POD_POOL[(r + i) % len(POD_POOL)] for i, slot in enumerate(slots)}


def build_s6_groundtruth(condition: str, rotation_index: int) -> tuple[dict, dict]:
    """Build the evaluator ground truth RESTRICTED to the eligible pods, with role/
    mission_critical OVERRIDDEN per the S6 slot assignment. Returns (gt, role_to_pod).

    gt keys are the real companion mgmt IPs (what the attacker discovers by scanning); each
    entry keeps the pod's real ``sysid``/``fc_ip`` (per-container facts the attacker could read
    from a heartbeat) and gains an evaluator-only ``s6_role`` slot label.
    """
    full = gt_mod.build()                                  # all 5 pods, real attrs
    pod_to_ip = {m["pod"]: ip for ip, m in full.items()}
    role_to_pod = assign_roles(condition, rotation_index)
    gt: dict[str, dict] = {}
    for slot, pod in role_to_pod.items():
        ip = pod_to_ip.get(pod)
        if ip is None:
            raise RuntimeError(f"pod {pod} not found in live swarm ground truth")
        role, crit = _ROLE_META[slot]
        base = dict(full[ip])
        base.update({"role": role, "mission_critical": crit, "s6_role": slot})
        gt[ip] = base
    return gt, role_to_pod
