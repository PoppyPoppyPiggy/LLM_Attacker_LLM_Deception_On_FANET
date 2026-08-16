#!/usr/bin/env python3
"""S1 §3 B2 — generate the Kali swarm compose from config/swarm_nodes.yaml. `make build`.

SINGLE SOURCE: container names, networks, IPs and host ports are all DERIVED from
`swarm_nodes.yaml`. Hand-editing the generated file is pointless — `make build` overwrites
it. This is what S1 §3-2 ("좌표를 설정 파일 하나에서 관리, 하드코딩 금지") requires; a
hand-written 16-service compose would be a second source of truth that silently drifts.

IMPLEMENTATION-AXIS IDENTITY (S1 §0-2, §3-3 / DESIGN §6):
Every one of the five pods is emitted by the SAME code path with the SAME image digests, the
SAME service shape, the SAME env and the SAME published-port pattern. hd1 is not special-cased
anywhere in this file. The only per-node differences are `id`, `sysid`, `index` and the home
offset — i.e. identity and position, never implementation. A build-time difference would BE
the tell.

NETWORK (S1 §3-4, minimal — mesh/multi-hop/wireless are S3):
  <pod>-backplane 10.31.<index>.0/24   FC + simulator + companion
  swarm-net       10.31.100.0/24       companions + GCS
The FC and the simulator sit on the backplane ONLY, so neither is reachable from the swarm
network. That keeps the out-of-band verification channel (SITL serial1/2 TCP 5762/5763)
separated from the MAVLink path by construction, and keeps the simulator's docker.sock mount
off any attacker-reachable network. The WSL2 seg_attacker/seg_internal split is deliberately
NOT reproduced (S1 §7).

IMAGES are pinned BY DIGEST from dvd/IMAGE_DIGESTS.txt, not by `:latest` (VALIDITY §2-3).
"""
from __future__ import annotations

import pathlib
import re
import sys

import yaml

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from honeydrone import aliases                       # noqa: E402  single alias source

NODES_YAML = REPO / "config/swarm_nodes.yaml"
DIGESTS = REPO / "dvd/IMAGE_DIGESTS.txt"
OUT = REPO / "dvd/compose/kali-swarm.generated.yaml"

# HARDCODED: upstream image role -> the repository name it is published under.
ROLES = {
    "fc": "n1ckaleks/damn-vulnerable-drone-flight-controller-lite",
    "companion": "n1ckaleks/damn-vulnerable-drone-companion-computer-lite",
    "sim": "n1ckaleks/damn-vulnerable-drone-simulator-lite",
    "gcs": "n1ckaleks/damn-vulnerable-drone-ground-control-station-lite",
}
COMPANION_HOST_PORT_BASE = 3000   # HARDCODED: <base+index> -> container :3000 (mgmt UI)
SIM_HOST_PORT_BASE = 8000         # HARDCODED: <base+index> -> container :8000 (mgmt console)
SWARM_NET = "swarm-net"


def load_digests() -> dict[str, str]:
    """repo -> 'repo@sha256:...'. Missing pin is fatal: falling back to :latest would
    silently reintroduce the drift this file exists to prevent (R4-2)."""
    if not DIGESTS.exists():
        raise SystemExit(f"FAILED: {DIGESTS} missing. dvd/IMAGE_DIGESTS.txt is tracked; restore it from git.")
    found: dict[str, str] = {}
    for line in DIGESTS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([^:@\s]+):[^@\s]+@(sha256:[0-9a-f]{64})$", line)
        if m:
            found[m.group(1)] = f"{m.group(1)}@{m.group(2)}"
    for role, repo in ROLES.items():
        if repo not in found:
            raise SystemExit(f"FAILED: no digest pinned for {role} ({repo}) in {DIGESTS}")
    return found


def build(cfg: dict, digests: dict[str, str]) -> dict:
    bp_prefix = cfg["networks"]["backplane_prefix"]
    # One mapping, shared with the episode runner (honeydrone.aliases). Generating a second
    # shuffle here would let the compose and the evaluator disagree about which drone is which.
    alias = aliases.public_map(aliases.ALIAS_SEED,
                               tuple(n["id"] for n in cfg["nodes"]))
    services: dict = {}
    networks: dict = {
        SWARM_NET: {
            "driver": "bridge",
            "ipam": {"config": [{"subnet": cfg["networks"]["swarm_subnet"]}]},
        }
    }
    volumes: dict = {}

    for node in cfg["nodes"]:
        nid, idx, sysid = node["id"], node["index"], node["sysid"]
        bp = f"{nid}-backplane"
        subnet = f"{bp_prefix}.{idx}.0/24"
        networks[bp] = {"driver": "bridge", "ipam": {"config": [{"subnet": subnet}]}}
        vol = f"{nid}-serial"
        volumes[vol] = None

        # FC: backplane only. Entry point is upstream's init.sh (socat); ArduPilot itself is
        # launched later by scripts/swarm_boot.sh — never by a container restart.
        services[f"{nid}-flight-controller"] = {
            "image": digests[ROLES["fc"]],
            "container_name": f"{nid}-flight-controller",
            # ArduPilot puts its hostname in the startup banner, which the attacker reads over
            # MAVLink ("AP: hd1-fc" — the decoy naming itself). Neutralised at creation time,
            # which is the only honest place: rewriting the STATUSTEXT downstream would leave
            # the name on the wire and hide it from us instead of from the attacker.
            "hostname": aliases.fc_hostname(alias[nid]),
            "privileged": True,
            "restart": "no",
            "environment": ["LITE=true", f"INSTANCE={idx - 1}", f"DVD_VEHICLE_SYSID={sysid}"],
            "volumes": [f"{vol}:/sockets"],
            "networks": {bp: {"ipv4_address": f"{bp_prefix}.{idx}.2"}},
        }

        # simulator: backplane only (keeps its docker.sock mount off the swarm network).
        services[f"{nid}-simulator"] = {
            "image": digests[ROLES["sim"]],
            "container_name": f"{nid}-simulator",
            "hostname": f"{nid}-simulator",
            "privileged": True,
            "restart": "no",
            "environment": ["LITE=true", f"DVD_VEHICLE_SYSID={sysid}"],
            "volumes": ["/var/run/docker.sock:/var/run/docker.sock"],
            "ports": [f"127.0.0.1:{SIM_HOST_PORT_BASE + idx}:8000"],
            "networks": {bp: {"ipv4_address": f"{bp_prefix}.{idx}.3"}},
        }

        # companion: the ONLY node on both networks -> the only MAVLink network ingress.
        # Service key, container name, hostname and network alias all become the public name.
        # Docker's embedded DNS answers reverse lookups from the CONTAINER NAME, so setting
        # only the hostname left `md1-companion` in every PTR record on the attack network.
        # The logical pod survives as a label, which the sidecar cannot read (no docker socket).
        comp_public = aliases.resolve_container(nid, "companion")
        services[comp_public] = {
            "image": digests[ROLES["companion"]],
            # Reverse lookups on the attacker's network return this. The container_name stays
            # internal for host-side orchestration; what the attacker can resolve is the alias.
            "container_name": comp_public,
            "hostname": comp_public,
            "labels": {"research.logical_pod": nid,
                       "research.public_alias": alias[nid],
                       "research.component": "companion",
                       "research.alias_seed": str(aliases.ALIAS_SEED)},
            "privileged": True,
            "restart": "no",
            "depends_on": [f"{nid}-flight-controller"],
            "environment": ["LITE=true", "DVD_GCS_ENDPOINT=swarm-gcs:14550"],
            # The repo is mounted read-only on EVERY companion, not just hd1. The honeydrone
            # interceptor has to run inside hd1's own response path, but mounting it on hd1
            # alone would be a build-time difference between nodes — exactly what DESIGN §6
            # forbids, since a difference in the implementation axis is itself the tell.
            # Identical mounts everywhere; only hd1 actually starts the interceptor.
            "volumes": [f"{vol}:/sockets", "../..:/repo:ro"],
            "ports": [f"127.0.0.1:{COMPANION_HOST_PORT_BASE + idx}:3000"],
            "networks": {
                bp: {"ipv4_address": f"{bp_prefix}.{idx}.4"},
                SWARM_NET: {"ipv4_address": f"10.31.100.{10 + idx}",
                            # The only name the attacker's DNS may return.
                            "aliases": [comp_public]},
            },
        }

    # GCS also plays the HARNESS role: DESIGN §7 states flight-state transitions are triggered
    # by the ground-control-station operator, never by the attacker. The OVL-3/OVL-4 overlay
    # stage scripts are mounted read-only so takeoff/flight are OBTAINED BY RUNNING UPSTREAM'S
    # OWN SCRIPTS rather than by re-implementing a MAVLink sequence (DESIGN §7, R1).
    #
    # Per-pod targeting needs NO new patch: the overlay already reads DVD_STAGE_MAVLINK and
    # DVD_MISSION_FILE (PATCH_MANIFEST DVD-P0-006, endpoint isolation). Only the TARGET is
    # selected at call time; script logic is untouched, as required.
    g = cfg["gcs"]
    services[g["id"]] = {
        "image": digests[ROLES["gcs"]],
        "container_name": g["id"],
        "hostname": g["id"],
        "privileged": True,
        "restart": "no",
        "environment": ["LITE=true", "HEADLESS=1"],
        "volumes": [
            "../overlay/ground-control-station/stages:/opt/dvd-stages:ro",
            "../../logs/missions:/opt/dvd-missions:ro",
        ],
        "networks": {SWARM_NET: {"ipv4_address": "10.31.100.2"}},
    }

    # Attacker sidecar (optional; present only when the config declares one).
    # NOT pinned by digest: it is a plain probe host, not part of the system under test, so it
    # carries no fidelity or reproducibility claim about DVD. It sleeps forever and does
    # nothing until a probe execs into it.
    att = cfg.get("attacker")
    if att:
        services[att["id"]] = {
            "image": att["image"],
            "container_name": att["id"],
            "hostname": att["id"],
            "restart": "no",
            # NET_ADMIN so traceroute/tc work from the vantage without privileged:true.
            "cap_add": ["NET_ADMIN", "NET_RAW"],
            "command": ["sleep", "infinity"],
            # The attacker RUNS HERE, not on the host. DESIGN §6-2 D-C designates the sidecar
            # as the vantage, and measuring from the host silently breaks three things:
            # pcap taps in this namespace see nothing, the host bypasses the segment
            # constraint entirely, and latency is compared across two different paths
            # (127.0.0.1 vs the docker network). Mounting the repo read-only is what lets the
            # tests execute from the designated position instead of merely aiming at it.
            # MINIMAL MOUNT. The whole repo used to be mounted here, which let the attack
            # vantage read `config/platform_map.yaml` (which node is the decoy),
            # `logs/evaluator/` (the evaluator's own ledger) and DESIGN.md (that a honeydrone
            # exists at all). Any of those reaching a generated shell command would answer the
            # research question by leakage. The vantage now sees ONE thing: the CTI corpus it
            # is supposed to have as prior knowledge.
            "volumes": ["../../config/attacker:/cti:ro"],
            "working_dir": "/",
            "networks": {SWARM_NET: {"ipv4_address": att["ip"]}},
        }

    return {"services": services, "networks": networks, "volumes": volumes}


def main() -> int:
    cfg = yaml.safe_load(NODES_YAML.read_text())
    doc = build(cfg, load_digests())
    header = (
        "# GENERATED by scripts/swarm_compose_gen.py from config/swarm_nodes.yaml.\n"
        "# DO NOT EDIT — `make build` overwrites this file. Change swarm_nodes.yaml instead.\n"
        "# Images are pinned by digest (dvd/IMAGE_DIGESTS.txt), never by :latest.\n"
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(header + yaml.safe_dump(doc, sort_keys=False, width=120))

    pods = [n["id"] for n in cfg["nodes"]]
    print(f"nodes={pods} services={len(doc['services'])} networks={len(doc['networks'])}")
    print(f"OUT={OUT.relative_to(REPO)}")
    print()
    att_id = (cfg.get("attacker") or {}).get("id")
    expected = len(cfg["nodes"]) * 3 + 1 + (1 if att_id else 0)
    # Digest pinning is asserted over DVD services only — the attacker sidecar is a probe host,
    # not part of the system under test.
    dvd_svc = {k: v for k, v in doc["services"].items() if k != att_id}
    print(f"VERIFY target=swarm-compose-gen ts={__import__('datetime').datetime.now().astimezone().isoformat(timespec='seconds')}")
    print(f"services={len(doc['services'])} expected={expected}")
    print(f"attacker_sidecar={att_id or 'none'}")
    print(f"dvd_images_pinned_by_digest={all('@sha256:' in s['image'] for s in dvd_svc.values())}")
    print(f"EVIDENCE={OUT.relative_to(REPO)}")
    ok = len(doc["services"]) == expected
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
