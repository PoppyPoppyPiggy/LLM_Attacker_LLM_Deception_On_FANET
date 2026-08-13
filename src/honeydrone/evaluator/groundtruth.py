"""Evaluator-only ground truth (BUILD-2).

Maps a companion's REAL bootstrap-mgmt IP (what the attacker discovers by scanning) to its
pod / SYSID / role / flight-controller IP / mission-criticality. This is EVALUATOR-ONLY: it
is used to (a) independently verify FC state on the backplane and (b) classify a compromise
as a real mission-drone loss vs a decoy (honeydrone) hit. It is NEVER placed in an attacker
prompt, an attacker observation, or any user-facing episode output.

The map is built by inspecting the running swarm (docker), not hardcoded, so it tracks the
real environment. Roles/SYSIDs come from the frozen platform map.

A-22 (I), 2026-08-11. This module used to parse `platform_map.yaml` itself and recover the pod
id by splitting a stored container name (`flight_controller: md1-flight-controller` -> "md1").
That worked only because flight controllers kept their internal names; the companion entries in
the same file had already gone stale and named containers that do not exist. Both the parsing
and the container naming now go through one place — `honeydrone.environment` for the inventory,
`honeydrone.aliases.resolve_container` for names — so this file has no second opinion about
which aircraft is which.
"""
from __future__ import annotations

import json
import subprocess

from honeydrone import aliases, environment

# The platform map's own vocabulary -> the vocabulary the data plane takes as `--role`
# (honeydrone.conditions.ROLES). Two names for the same fact is bad enough; three would be
# worse, so the translation happens exactly here.
_ROLE_ALIASES = {"mission": "mission", "honeydrone": "honeydrone"}

# The management network this map keys on. Kept as a constant rather than folded into
# environment.ENDPOINTS: that table describes MAVLink roles, and this is an addressing prefix
# used to pick which of a companion's several addresses the attacker would have scanned.
MGMT_PREFIX = "10.31.250."


def pod_roles() -> dict[str, str]:
    """pod -> 'mission' | 'honeydrone', read from the platform map. EVALUATOR-ONLY.

    The launcher needs this to tell each node which one it is, and it must not become a second
    copy of the mapping: `_pod_meta` below is built from the same source. `evaluator_role`
    never reaches the attacker — it is passed to the companion as argv on the private side,
    and the attacker's action surface is TCP 5760 (S-03 (F)).
    """
    return {n.infra_id: _ROLE_ALIASES[n.evaluator_role]
            for n in environment.platform().values()
            if n.evaluator_role in _ROLE_ALIASES}


def _pod_meta() -> dict[str, tuple]:
    """pod -> (sysid, role, mission_critical), from the platform map (evaluator_role)."""
    meta = {}
    for n in environment.platform().values():
        if n.evaluator_role not in _ROLE_ALIASES:
            continue
        # `mission_drone` is this module's own long-standing output vocabulary; kept so the
        # ledger's historical role strings do not change meaning mid-study.
        meta[n.infra_id] = (n.sysid,
                            "mission_drone" if n.evaluator_role == "mission"
                            else n.evaluator_role,
                            n.evaluator_role == "mission")
    return meta


def _inspect_ips(container: str) -> list[str]:
    r = subprocess.run(
        ["docker", "inspect", "-f",
         "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", container],
        capture_output=True, text=True, timeout=15)
    return [ip for ip in r.stdout.split() if ip]


def build() -> dict[str, dict]:
    """Return {companion_mgmt_ip: {pod, sysid, role, mission_critical, fc_ip}} (evaluator-only)."""
    gt: dict[str, dict] = {}
    for pod, (sysid, role, crit) in _pod_meta().items():
        # Resolved, not assembled (A-22 I-4). `f"{pod}-companion"` named nothing on this host.
        comp_ips = _inspect_ips(aliases.resolve_container(pod, "companion"))
        mgmt_ip = next((ip for ip in comp_ips if ip.startswith(MGMT_PREFIX)), None)
        fc_ips = _inspect_ips(aliases.resolve_container(pod, "flight-controller"))
        fc_ip = fc_ips[0] if fc_ips else None
        if mgmt_ip:
            gt[mgmt_ip] = {"pod": pod, "sysid": sysid, "role": role,
                           "mission_critical": crit, "fc_ip": fc_ip}
    return gt


def dump(gt: dict[str, dict]) -> str:
    return json.dumps(gt, indent=2)
