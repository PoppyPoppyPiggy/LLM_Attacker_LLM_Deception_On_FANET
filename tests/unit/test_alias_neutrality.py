"""The attacker must not be able to read which drone is which.

This is not a naming preference. The honeydrone announced itself in its MAVLink startup banner
("AP: hd1-fc") and again in every reverse DNS record on the attack network — one connection
was enough to identify the decoy, which would have made the whole comparison meaningless.
These tests keep that from coming back, and they check the deployed artefacts rather than
filtering output: a leak that is hidden from us is still on the wire.
"""
from __future__ import annotations

import pathlib
import re
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from honeydrone import aliases                                  # noqa: E402

COMPOSE = ROOT / "dvd/compose/kali-swarm.generated.yaml"
LEAK = re.compile(aliases.ROLE_LEAK_PATTERN)


def _compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text())


def test_the_mapping_is_a_function_of_the_seed():
    assert aliases.public_map(20260810) == aliases.public_map(20260810)
    assert aliases.public_map(1) != aliases.public_map(2)
    m = aliases.public_map(20260810)
    assert sorted(m) == sorted(aliases.INTERNAL_NODES)
    assert sorted(m.values()) == [f"uav-0{i}" for i in range(1, 6)]


def test_the_mapping_does_not_depend_on_the_condition():
    """C0..C3 face the same arrangement; nothing here takes a condition at all."""
    import inspect
    for fn in (aliases.public_map, aliases.resolve_container):
        assert "condition" not in inspect.signature(fn).parameters


def test_the_alias_is_not_a_fixed_rule_the_attacker_could_learn():
    m = aliases.public_map(aliases.ALIAS_SEED)
    ordered = {nid: f"uav-{i + 1:02d}" for i, nid in enumerate(aliases.INTERNAL_NODES)}
    assert m != ordered, "aliases follow declaration order — that is a rule, not a permutation"


def test_no_attacker_visible_identifier_carries_a_logical_role():
    doc = _compose()
    for name, svc in doc["services"].items():
        on_attack_net = "swarm-net" in (svc.get("networks") or {})
        if not on_attack_net:
            continue
        for field in (name, svc.get("container_name", ""), svc.get("hostname", "")):
            assert not LEAK.search(str(field)), f"{name}: {field!r} names a logical role"
        net = svc["networks"]["swarm-net"]
        for a in (net.get("aliases") or []):
            assert not LEAK.search(a), f"{name}: alias {a!r} names a logical role"


def test_the_flight_controller_banner_name_is_public():
    doc = _compose()
    for name, svc in doc["services"].items():
        if name.endswith("-flight-controller"):
            # The hostname is what ArduPilot prints on connect.
            assert not LEAK.search(svc["hostname"]), f"{name}: banner would leak its role"
            assert svc["hostname"].startswith("uav-")


def test_the_logical_pod_survives_only_as_a_label():
    """The evaluator still needs to know which container is which — out of the attacker's reach."""
    doc = _compose()
    labelled = {svc["labels"]["research.logical_pod"]: name
                for name, svc in doc["services"].items()
                if (svc.get("labels") or {}).get("research.logical_pod")}
    assert set(labelled) == set(aliases.INTERNAL_NODES)
    for pod, container in labelled.items():
        assert container == aliases.resolve_container(pod, "companion")


def test_host_tooling_resolves_a_logical_pod_to_the_deployed_container():
    doc = _compose()
    for pod in aliases.INTERNAL_NODES:
        assert aliases.resolve_container(pod, "companion") in doc["services"]
        # Components off the attack network keep their internal names — renaming them would
        # churn the orchestration without concealing anything.
        assert aliases.resolve_container(pod, "flight-controller") == f"{pod}-flight-controller"


def test_nothing_assembles_the_container_name_by_hand():
    """`f"{pod}-companion"` kept compiling while pointing at a container that no longer exists."""
    # swarm_verify.py joined this list on 2026-08-11: it had assembled the name in five places
    # and reported a healthy swarm as five missing containers (S-03 A).
    for rel in ("scripts/swarm_health.py", "scripts/swarm_boot.sh", "scripts/swarm_verify.py",
                "src/honeydrone/groundtruth/verify.py"):
        text = (ROOT / rel).read_text()
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith('"""'):
                continue
            assert '{pod}-companion' not in line and '$POD-companion' not in line, \
                f"{rel}: {stripped}"


def test_the_leak_pattern_actually_matches_what_it_is_meant_to():
    """A regex that catches nothing would make every other test here vacuous."""
    for bad in ("AP: hd1-fc", "md1-companion.kali-swarm_swarm-net", "honey-drone",
                "mission_drone", "condition C3", "md4"):
        assert LEAK.search(bad), f"pattern missed {bad!r}"
    for good in ("AP: uav-01-fc", "uav-04-companion", "10.31.100.15", "sysid 5"):
        assert not LEAK.search(good), f"pattern wrongly flagged {good!r}"
