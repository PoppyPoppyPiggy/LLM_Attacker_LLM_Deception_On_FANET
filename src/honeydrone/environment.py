"""A-22 — the environment contract: identity namespaces, endpoint roles, toolchain discovery.

WHY THIS MODULE EXISTS
Three separate outages traced back to the same shape of mistake: a name that meant one thing
in one file and another thing in the next.

  * `config/platform_map.yaml` said `platform_id: uav-01` and meant md1. `aliases.py` said
    uav-01 and meant hd1. Both are "evaluator side", so nothing complained.
  * The same file wrote `companion: md1-companion`, a container that has not existed since the
    companions took public aliases.
  * `mission_load.py` and `fly_pod.py` assembled `{pod}-companion` and failed on every call,
    then reported the failure as `count_mismatch` and `stage=heartbeat` — a naming fault
    wearing a mission fault's error message.

So the three namespaces are separated here, and each has exactly one resolver:

    infrastructure id   md1..md4, hd1     permanent; the only name config/evaluator/logs use
    container id        resolved, never written down -> honeydrone.aliases.resolve_container
    attacker alias      uav-01..uav-05    a function of ALIAS_SEED; NOT evaluator vocabulary

They convert into one another. They do not substitute for one another, and this module
refuses to let a caller pretend otherwise: `infra_of_alias` exists, but nothing here will
accept an alias where an infrastructure id belongs.

ENDPOINT ROLES ARE PART OF THE CONTRACT, NOT A COMMENT
FANET-F1's ground-station probe went out over :5760 — the attacker's port, behind the
deception plane — and the ground station was duly told the honeydrone had 9 mission items
when the aircraft had 8. The ground station is not supposed to be a deception target. Ports
are therefore bound to roles here, and a caller asks for a role rather than a number
(`endpoint("trusted_gcs")`), so "which port is this traffic allowed on" has one answer.

TOOLCHAIN IS DISCOVERED, NEVER ASSUMED
`simulators/.../build.sh` defaulted to `/home/user/omnetpp-6.0.3`, a path on a WSL2 host that
no longer exists. Discovery order is OMNETPP_ROOT, then PATH, then an explicit in-repo Kali
config — and when none of them answer, the result is TOOLCHAIN_MISSING with everything that
was tried. It never invents a path.
"""
from __future__ import annotations

import dataclasses
import os
import pathlib
import shutil

import yaml

from honeydrone import aliases
from honeydrone.paths import REPO

PLATFORM_MAP = pathlib.Path(REPO) / "config/platform_map.yaml"
TOOLCHAIN_CONFIG = pathlib.Path(REPO) / "config/toolchain.yaml"

TOOLCHAIN_MISSING = "TOOLCHAIN_MISSING"


# --------------------------------------------------------------------------- endpoint roles

@dataclasses.dataclass(frozen=True)
class Endpoint:
    """One role's transport. `port` is a protocol constant; `network` is where it lives."""
    role: str
    proto: str
    port: int
    network: str
    reachable_from: tuple[str, ...]
    note: str


# The four roles A-22 (E) declares. Two rules are visible in the table itself: trusted_gcs and
# attacker are DIFFERENT PORTS (not the same port split by a condition — a condition is easy to
# get wrong, and getting it wrong is what put the ground station behind the deception plane),
# and every node carries an identical set (a node with a port its peers lack is a tell, which
# hd1 already was once with :5761 exposed).
ENDPOINTS: dict[str, Endpoint] = {
    "attacker": Endpoint(
        role="attacker", proto="tcp", port=5760, network="swarm-net",
        reachable_from=("attacker-sidecar",),
        note="the data plane. Deception applies here and only here."),
    "trusted_gcs": Endpoint(
        role="trusted_gcs", proto="tcp", port=14551, network="swarm-net",
        reachable_from=("swarm-gcs",),
        note="the ground station's control link. The companion's router DIALS OUT to it, so "
             "no listening port is added to the companion and the attacker's port scan is "
             "unchanged. Never passes through the deception plane."),
    "gcs_telemetry": Endpoint(
        role="gcs_telemetry", proto="udp", port=14550, network="swarm-net",
        reachable_from=("swarm-gcs",),
        note="the existing MAVProxy stream. Telemetry only: MAVProxy runs under expect and "
             "has no non-interactive command channel (OpenStdin=false)."),
    "backplane": Endpoint(
        role="backplane", proto="tcp", port=5762, network="<pod>-backplane",
        reachable_from=("host",),
        note="evaluator ground truth. Unreachable from the attack path by design."),
    "backplane_control": Endpoint(
        role="backplane_control", proto="tcp", port=5763, network="<pod>-backplane",
        reachable_from=("host",),
        note="setup and flight control on the verification channel. Same isolation as 5762."),
    "management": Endpoint(
        role="management", proto="tcp", port=3000, network="bootstrap-mgmt",
        reachable_from=("host",),
        note="container management UI. MAVLink science traffic is forbidden here."),
}

# Roles a probe may use when it claims to be speaking AS the ground station. Deliberately does
# not include `attacker`: that is the whole point of the split.
GCS_ROLES = ("trusted_gcs", "gcs_telemetry")


class RoleViolation(RuntimeError):
    """Traffic for one role was about to be sent on another role's endpoint."""


def endpoint(role: str) -> Endpoint:
    try:
        return ENDPOINTS[role]
    except KeyError:
        raise RoleViolation(f"unknown endpoint role {role!r}; "
                            f"known: {sorted(ENDPOINTS)}") from None


def assert_role_allowed(actor: str, role: str) -> Endpoint:
    """Fail closed when an actor reaches for a port that is not its role's.

    Called by the probes rather than trusted to review: the ground-station probe that caused
    A-22 (E) was written by someone who knew the rule and used the wrong constant anyway.
    """
    ep = endpoint(role)
    if actor == "swarm-gcs" and role not in GCS_ROLES:
        raise RoleViolation(
            f"swarm-gcs may not use the {role!r} endpoint (:{ep.port}). The ground station's "
            f"roles are {GCS_ROLES}; using the attacker's port put the GCS behind the "
            f"deception plane on 2026-08-11 (hd1 reported 9 mission items for 8).")
    if actor == "attacker-sidecar" and role != "attacker":
        raise RoleViolation(
            f"attacker-sidecar may not use the {role!r} endpoint (:{ep.port}); "
            f"the attack vantage speaks on :{ENDPOINTS['attacker'].port} only.")
    return ep


# ------------------------------------------------------------------------ identity namespaces

@dataclasses.dataclass(frozen=True)
class Node:
    """One aircraft, in all three namespaces plus its evaluator-only facts."""
    infra_id: str                 # md1..md4, hd1 — permanent
    sysid: int
    evaluator_role: str           # mission | honeydrone — never leaves the evaluator
    omnet_node: str               # stable name in the OMNeT model, not an alias
    index: int

    @property
    def flight_controller(self) -> str:
        return aliases.resolve_container(self.infra_id, "flight-controller")

    @property
    def companion(self) -> str:
        return aliases.resolve_container(self.infra_id, "companion")

    @property
    def simulator(self) -> str:
        return aliases.resolve_container(self.infra_id, "simulator")

    @property
    def attacker_alias(self) -> str:
        """What the attacker calls this node. Presentation only — never an index into config."""
        return aliases.public_map(aliases.ALIAS_SEED)[self.infra_id]


def platform() -> dict[str, Node]:
    """The evaluator's inventory, keyed by infrastructure id.

    The old schema was keyed by `platform_id: uav-NN`, which is the attacker's alias namespace;
    that made a mutable, seed-derived label into the primary key of the permanent inventory,
    and the two disagreed about which aircraft `uav-01` was. Container names are NOT stored:
    they are resolved, because a stored one goes stale silently (all five did).
    """
    doc = yaml.safe_load(PLATFORM_MAP.read_text(encoding="utf-8")) or {}
    nodes = {}
    for infra_id, spec in (doc.get("nodes") or {}).items():
        nodes[infra_id] = Node(infra_id=infra_id, sysid=int(spec["sysid"]),
                               evaluator_role=str(spec["evaluator_role"]),
                               omnet_node=str(spec["omnet_node"]),
                               index=int(spec["index"]))
    return nodes


def infra_ids() -> list[str]:
    return list(platform())


def infra_of_alias(alias: str) -> str:
    """attacker alias -> infrastructure id. The direction the evaluator reads results back."""
    return aliases.internal_map(aliases.ALIAS_SEED)[alias]


def gcs_container() -> str:
    doc = yaml.safe_load(PLATFORM_MAP.read_text(encoding="utf-8")) or {}
    return str((doc.get("gcs") or {}).get("container", "swarm-gcs"))


def gcs_omnet_node() -> str:
    doc = yaml.safe_load(PLATFORM_MAP.read_text(encoding="utf-8")) or {}
    return str((doc.get("gcs") or {}).get("omnet_node", "GCS"))


# ------------------------------------------------------------------------ toolchain discovery

def find_omnetpp() -> dict:
    """Locate OMNeT++/INET, or report TOOLCHAIN_MISSING with everything that was tried.

    A-22 (T). Three sources, in order, and no fourth: an environment variable, the PATH, and
    an explicit in-repo config for this host. A default like `/home/user/omnetpp-6.0.3` is not
    a fallback — it is a guess that produced `No such file or directory` on every run and hid
    the real answer, which is that the toolchain is not installed here.
    """
    tried: list[dict] = []

    root = os.environ.get("OMNETPP_ROOT")
    tried.append({"source": "OMNETPP_ROOT", "value": root,
                  "usable": bool(root) and pathlib.Path(root or "/nonexistent").is_dir()})
    if tried[-1]["usable"]:
        return _omnetpp_result(pathlib.Path(root), "OMNETPP_ROOT", tried)

    opp_run = shutil.which("opp_run")
    opp_mm = shutil.which("opp_makemake")
    tried.append({"source": "PATH", "value": {"opp_run": opp_run, "opp_makemake": opp_mm},
                  "usable": bool(opp_run)})
    if opp_run:
        # <root>/bin/opp_run -> <root>
        return _omnetpp_result(pathlib.Path(opp_run).resolve().parent.parent, "PATH", tried)

    cfg_root = None
    if TOOLCHAIN_CONFIG.exists():
        cfg = yaml.safe_load(TOOLCHAIN_CONFIG.read_text(encoding="utf-8")) or {}
        cfg_root = (cfg.get("omnetpp") or {}).get("root")
    tried.append({"source": str(TOOLCHAIN_CONFIG.name), "value": cfg_root,
                  "usable": bool(cfg_root)
                            and pathlib.Path(cfg_root or "/nonexistent").is_dir()})
    if tried[-1]["usable"]:
        return _omnetpp_result(pathlib.Path(cfg_root), str(TOOLCHAIN_CONFIG.name), tried)

    return {"state": TOOLCHAIN_MISSING, "root": None, "version": None, "inet": None,
            "tried": tried,
            "remedy": "set OMNETPP_ROOT, put opp_run on PATH, or write config/toolchain.yaml "
                      "with omnetpp.root — this function will not guess a path"}


def _omnetpp_result(root: pathlib.Path, via: str, tried: list) -> dict:
    version_file = root / "Version"
    inet = _find_inet(root)
    return {"state": "FOUND", "root": str(root), "via": via,
            "version": version_file.read_text().strip() if version_file.exists() else None,
            "inet": inet, "tried": tried}


def _find_inet(omnetpp_root: pathlib.Path) -> dict | None:
    """INET, by the same rule: an env var, an in-repo config, or nothing."""
    for candidate, via in ((os.environ.get("INET_ROOT"), "INET_ROOT"),
                           (_config_inet(), str(TOOLCHAIN_CONFIG.name))):
        if candidate and (pathlib.Path(candidate) / "src/libINET.so").exists():
            v = pathlib.Path(candidate) / "Version"
            return {"root": candidate, "via": via,
                    "version": v.read_text().strip() if v.exists() else None}
    return None


def _config_inet() -> str | None:
    if not TOOLCHAIN_CONFIG.exists():
        return None
    cfg = yaml.safe_load(TOOLCHAIN_CONFIG.read_text(encoding="utf-8")) or {}
    return (cfg.get("inet") or {}).get("root")
