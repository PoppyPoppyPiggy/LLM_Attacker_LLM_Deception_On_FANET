"""Evaluator-only ground truth (BUILD-2).

Maps a companion's REAL bootstrap-mgmt IP (what the attacker discovers by scanning) to its
pod / SYSID / role / flight-controller IP / mission-criticality. This is EVALUATOR-ONLY: it
is used to (a) independently verify FC state on the backplane and (b) classify a compromise
as a real mission-drone loss vs a decoy (honeydrone) hit. It is NEVER placed in an attacker
prompt, an attacker observation, or any user-facing episode output.

The map is built by inspecting the running swarm (docker), not hardcoded, so it tracks the
real environment. Roles/SYSIDs come from the frozen platform map.
"""
from __future__ import annotations

import json
import subprocess

from honeydrone.paths import REPO  # single resolver; never hardcode the root
PLATFORM_MAP = f"{REPO}/config/platform_map.yaml"
MGMT_PREFIX = "10.31.250."

# pod -> (sysid, role, mission_critical) from platform_map.yaml (evaluator_role)
_POD_META = {
    "md1": (1, "mission_drone", True), "md2": (2, "mission_drone", True),
    "md3": (3, "mission_drone", True), "md4": (4, "mission_drone", True),
    "hd1": (5, "honeydrone", False),
}


def _inspect_ips(container: str) -> list[str]:
    r = subprocess.run(
        ["docker", "inspect", "-f",
         "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", container],
        capture_output=True, text=True, timeout=15)
    return [ip for ip in r.stdout.split() if ip]


def build() -> dict[str, dict]:
    """Return {companion_mgmt_ip: {pod, sysid, role, mission_critical, fc_ip}} (evaluator-only)."""
    gt: dict[str, dict] = {}
    for pod, (sysid, role, crit) in _POD_META.items():
        comp_ips = _inspect_ips(f"{pod}-companion")
        mgmt_ip = next((ip for ip in comp_ips if ip.startswith(MGMT_PREFIX)), None)
        fc_ips = _inspect_ips(f"{pod}-flight-controller")
        fc_ip = fc_ips[0] if fc_ips else None
        if mgmt_ip:
            gt[mgmt_ip] = {"pod": pod, "sysid": sysid, "role": role,
                           "mission_critical": crit, "fc_ip": fc_ip}
    return gt


def dump(gt: dict[str, dict]) -> str:
    return json.dumps(gt, indent=2)
