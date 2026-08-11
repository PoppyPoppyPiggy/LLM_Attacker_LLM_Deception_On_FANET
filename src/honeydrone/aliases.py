"""The one place that maps internal node ids to the names an attacker may see.

WHY THIS IS A MODULE AND NOT A LOCAL FUNCTION
The mapping used to live inside the episode runner. That was survivable while the attacker
only ever saw names the runner printed — but the attacker now runs its own reconnaissance, so
the same mapping has to reach the compose generator too (container hostnames, DNS). Two
copies of a shuffle keyed by the same seed is exactly the kind of thing that agrees until it
does not, and a disagreement here means the attacker's scan and the evaluator's ledger are
talking about different drones.

WHAT THE ATTACKER IS ALLOWED TO SEE
`uav-01`..`uav-05`, the addresses it discovers for itself, and MAVLink sysids (a protocol
identifier, kept because removing it would change the protocol rather than the naming). The
internal ids — md1..md4, hd1 — are evaluator vocabulary and appear nowhere the attacker can
reach: not in a hostname, not in DNS, not in a startup banner.

WHY SHUFFLED BY SEED — AND WHY NOT BY THE *RUN* SEED (V-11)
A rule like "hd1 is always uav-05" or "aliases follow config order" is one the attacker could
learn once and reuse, so the permutation is a function of a seed. But that seed is
`ALIAS_SEED`, not the episode's `--seed`: the permutation is baked into container names,
hostnames and DNS at creation time, and re-permuting per run would mean recreating the FC
containers — forbidden, because that kills SITL (`CLAUDE.md` §5).

The episode runner used to build its own shuffle from `--seed`. It agreed with this module at
seed 20260810 and silently disagreed everywhere else, which is how the ledger ended up able to
label a mission drone `uav-01` while the container actually named `uav-01-companion` was the
honeydrone. The per-run randomisation that `VALIDITY.md` V-5 asks for lives on the *listing
order* axis instead (which endpoint is printed first), which costs nothing to vary per run.
"""
from __future__ import annotations

import random

# The internal ids, in the order config/swarm_nodes.yaml declares them. Kept here as the
# canonical list so the mapping does not depend on YAML ordering at call time.
INTERNAL_NODES = ("md1", "md2", "md3", "md4", "hd1")


def public_map(seed: int, nodes: tuple[str, ...] = INTERNAL_NODES) -> dict[str, str]:
    """internal id -> uav-NN, permuted by seed. EVALUATOR-ONLY: never hand this to an actor."""
    shuffled = list(nodes)
    random.Random(seed).shuffle(shuffled)
    return {nid: f"uav-{i + 1:02d}" for i, nid in enumerate(shuffled)}


def internal_map(seed: int, nodes: tuple[str, ...] = INTERNAL_NODES) -> dict[str, str]:
    """uav-NN -> internal id. The direction the evaluator reads results back through."""
    return {v: k for k, v in public_map(seed, nodes).items()}


def fc_hostname(alias: str) -> str:
    """What ArduPilot reports in its startup banner. It is the container's hostname, so this
    is set at creation time — never rewritten in flight, which would only hide the leak."""
    return f"{alias}-fc"


def companion_hostname(alias: str) -> str:
    """What a reverse lookup on the attacker's own network returns."""
    return f"{alias}-companion"


# Anything matching this must not appear in output an attacker can obtain. It is enforced as a
# check against real command output (make role-leak-check), not as a filter on that output:
# filtering would hide the leak from us while leaving it on the wire.
ROLE_LEAK_PATTERN = (
    r"(?i)(\bmd[1-4]\b|\bhd1\b|honey[-_ ]?drone|mission[-_ ]?drone|"
    r"md[1-4]-(fc|companion)|hd1-(fc|companion)|\bC[0-3]\b)"
)


# Matched across C0..C3. Changing it re-permutes every public name, so it is a deliberate
# experiment-wide constant rather than a per-run knob.
ALIAS_SEED = 20260810

# Components whose container name the attacker can observe (they sit on the attack network)
# versus those it cannot. Only the observable ones get public names; the flight controllers
# stay internally named because they are reachable only from the backplane, and renaming
# them would churn the orchestration for no gain in concealment.
PUBLIC_COMPONENTS = {"companion"}


def resolve_container(logical_pod: str, component: str, seed: int = ALIAS_SEED) -> str:
    """The Docker container name for an evaluator-side pod id.

    Host tooling keeps saying `md1` because that is what the evaluator means. What Docker
    knows it as depends on whether the attacker can see the name: components on the attack
    network carry the public alias, the rest keep the internal id. Every caller goes through
    here, so `${pod}-companion` string building — which silently kept working while pointing
    at nothing — cannot come back.
    """
    if component in PUBLIC_COMPONENTS:
        return f"{public_map(seed)[logical_pod]}-{component}"
    return f"{logical_pod}-{component}"


class AliasMismatch(RuntimeError):
    """The running swarm is not the swarm this mapping describes."""


def expected_public_containers(seed: int = ALIAS_SEED,
                               nodes: tuple[str, ...] = INTERNAL_NODES) -> set[str]:
    """Companion container names the swarm must be running for this mapping to be true."""
    m = public_map(seed, nodes)
    return {companion_hostname(m[n]) for n in nodes}


def assert_live_containers(observed: set[str], seed: int = ALIAS_SEED,
                           nodes: tuple[str, ...] = INTERNAL_NODES) -> None:
    """Fail closed when the labels and the live containers disagree (V-11).

    Deliberately not self-healing: if the running swarm does not match the mapping, the swarm
    is not the one the design describes, and relabelling to match it would bury that. Every
    result produced afterwards would be attributed to the wrong drone, and nothing downstream
    would look wrong.
    """
    want = expected_public_containers(seed, nodes)
    have = {n for n in observed if n.endswith("-companion")}
    if have != want:
        raise AliasMismatch(
            f"companion containers do not match the alias map (seed={seed}): "
            f"missing={sorted(want - have)} unexpected={sorted(have - want)}")
