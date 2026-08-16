"""`make verify-build` must name the containers Docker is actually running (S-03 A, V-11).

THE DEFECT THIS IS WRITTEN FOR
`swarm_verify.py` assembled `f"{pod}-companion"` in five places. Companions carry the public
alias since V-11 (`uav-01-companion`), so every lookup addressed a container that does not
exist. The verifier did not report "I cannot find the companion" — it reported five missing
containers and five dead routers, i.e. a broken swarm, for a swarm that was healthy. A verifier
whose failure mode is a plausible wrong answer is worse than one that refuses to run.

The counterexample below is the important half: resolving the pre-V-11 way must FAIL. A test
that only checks the fixed path passes just as happily against the bug.
"""
from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from honeydrone import aliases                                  # noqa: E402

VERIFY = ROOT / "scripts/swarm_verify.py"
BOOT = ROOT / "scripts/swarm_boot.sh"


def _module():
    """Imported late and by path: swarm_verify probes for docker access at import time."""
    import importlib
    return importlib.import_module("swarm_verify")


# ------------------------------------------------------------------ 정례

def test_the_verifier_resolves_the_deployed_container_name():
    m = _module()
    for pod in aliases.INTERNAL_NODES:
        assert m.companion_of(pod) == aliases.resolve_container(pod, "companion")
        assert m.companion_of(pod).startswith("uav-")
        assert m.companion_of(pod).endswith("-companion")


def test_every_expected_container_comes_from_the_resolver():
    """The census, the router count and the reachability probe must all agree on the name."""
    m = _module()
    names = {m.companion_of(p) for p in aliases.INTERNAL_NODES}
    assert names == aliases.expected_public_containers()


def test_the_resolver_is_the_alias_module_and_not_a_local_copy():
    """V-11: two shuffles keyed by the same seed agree until they do not."""
    src = VERIFY.read_text(encoding="utf-8")
    assert "from honeydrone import aliases" in src
    assert "aliases.resolve_container" in src


# ------------------------------------------------------------------ 반례

def test_the_old_name_is_not_a_container_the_swarm_runs():
    """반례 ①: the pre-V-11 form must not resolve to anything live."""
    live = aliases.expected_public_containers()
    for pod in aliases.INTERNAL_NODES:
        assert f"{pod}-companion" not in live


def test_no_hand_assembled_companion_name_survives_in_the_verifier():
    """A single missed call site puts the bug back for that one probe only — the hardest kind
    to notice, because four of five checks still pass.

    Read from the parse tree, not from the text: the module docstring names the old form in
    order to explain it, and a grep over lines cannot tell that apart from a live call site.
    """
    tree = ast.parse(VERIFY.read_text(encoding="utf-8"))
    built = [ast.unparse(n) for n in ast.walk(tree)
             if isinstance(n, ast.JoinedStr) and "-companion" in ast.unparse(n)]
    assert built == [], f"companion names assembled by hand: {built}"


# ------------------------------------------------------------------ data-plane invariants

def test_the_invariants_are_counted_exactly_not_at_least():
    """S-03 A: exactly one router and exactly one public listener per companion.

    `>= 1` was the old rule and it accepts two routers racing for one serial link, which is a
    state this testbed has actually been in.
    """
    src = VERIFY.read_text(encoding="utf-8")
    assert '["routerd"] != 1' in src
    assert "expected exactly 1" in src
    assert "real_listener_count" in src
    assert '["routerd"] < 1' not in src, "at-least-one accepts two routers on one serial link"


def test_the_listener_probe_ignores_loopback():
    """The router's private rendezvous binds 127.0.0.1 and is not a public listener; counting it
    would make every node fail the invariant it is supposed to satisfy."""
    m = _module()
    import inspect
    src = inspect.getsource(m.real_listener_count)
    assert "127" in src and "ss -lnt" in src


def test_the_counterexample_restores_the_same_router_the_boot_script_starts():
    """A counterexample that puts back a DIFFERENT router leaves the swarm in a shape no other
    target produces — and the next run measures that shape instead of the designed one."""
    m = _module()
    boot = BOOT.read_text(encoding="utf-8")
    # The boot script parameterises the port through a shell variable; the value is asserted
    # separately so a change on either side shows up here rather than at the next live run.
    for flag in ("-t 0", "/dev/ttyUSB0:57600", "-l /var/log/mavlink-router"):
        assert flag in m.ROUTER_LAUNCH, f"{flag} missing from the verifier's restore"
        assert flag in boot, f"{flag} missing from the boot script"
    assert f"-p 127.0.0.1:{m.PRIVATE_PORT}" in m.ROUTER_LAUNCH
    assert "-e 10.31.100.2:14550" in m.ROUTER_LAUNCH
    assert "-p 127.0.0.1:$PRIVATE_TCP" in boot
    assert "-e $GCS_IP:$GCS_PORT" in boot
    assert f"PRIVATE_TCP={m.PRIVATE_PORT}" in boot
    assert 'GCS_IP="10.31.100.2"' in boot and "GCS_PORT=14550" in boot
    assert "--tcp-port" not in m.ROUTER_LAUNCH, "the router must serve no TCP port at all"
    assert "--tcp-port" not in boot


def test_the_condition_switch_kills_only_the_data_plane():
    """S-03 재검수 §7: after a condition switch there must be exactly one interceptor — and the
    two services the port contract requires must still be running.

    `pkill -x python3` matched the companion's management UI (:3000) and RTSP (:554) as well,
    which would have turned the honeydrone into the node MISSING two contract ports.
    """
    # Retargeted from the retired `hd-stack` Makefile target to `d1_live.defender_up`, which
    # is where the condition switch happens now (docs/RESEARCH_CONTRACT.md §4).
    import inspect, sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import d1_live
    block = inspect.getsource(d1_live.defender_up)
    assert "ITC_SCRIPT" in block and '"pkill", "-f"' in block
    assert "pkill -x python3" not in block, "this also kills the :3000 and :554 services"
    assert "mavlink-routerd" not in block, "the router is not restarted per condition"
    # Readiness must be counted, not merely observed to be non-zero.
    assert 'grep -c ":5760 "' in block and 'listeners != "1"' in block


def test_the_condition_switch_preserves_the_previous_conditions_evidence():
    """P-12: deleting the interceptor log per condition destroyed the C1/C2 segment timings the
    S-03 review needed, leaving only C3. Archive it instead; the snapshot still goes."""
    import inspect, sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import d1_live
    block = inspect.getsource(d1_live.defender_up)
    assert "mv " in block and "ITC_EVENTS" in block
    assert '"rm", "-f", ITC_EVENTS' not in block
    assert '"rm", "-f", ITC_SNAPSHOT' in block


def test_the_boot_script_starts_the_same_data_plane_on_every_node():
    """S-03 B: five nodes, one launcher, one argv shape. A node started differently is a node
    that can be told apart by how it behaves, whatever the condition says."""
    boot = BOOT.read_text(encoding="utf-8")
    assert "run_interceptor.py" in boot
    assert "--role" in boot and "roles[n[\"id\"]]" in boot
    # No pod is special-cased in the launch path.
    for pod in aliases.INTERNAL_NODES:
        assert f'"{pod}"' not in boot.split("# 4.")[1], f"{pod} named in the data-plane launch"
