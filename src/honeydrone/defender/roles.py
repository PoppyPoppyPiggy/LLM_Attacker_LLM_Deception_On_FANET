"""Which node is this, and does the condition apply to it — ALGORITHMS V-14(S-03).

WHY THIS IS NOT IN conditions.py
`conditions.py` is a protected file under S-01 수용기준 20 and S-01A 수용기준 15: the RAG
comparison is only about RAG for as long as nothing edits the condition axis, and the gate
enforces that by asserting the file has no diff. This module therefore COMPOSES with it and
never modifies it.

That separation turns out to be the honest one anyway. A mission drone is not "running C0" — it
is a node the condition does not apply to. Collapsing the two would make a mission drone's event
log claim condition C0 during a C3 episode, and would put a node's identity into the axis the
study varies.

WHY IT EXISTS AT ALL
Before S-03 the role was implicit: only hd1 ran a data plane, so "does this process suppress
writes" and "is this the honeydrone" were the same question. Now all five nodes run the same
process over the same path — which is the point, since a proxy on one node only is itself the
tell — so the role has to be said out loud.

WHERE THE ANSWER COMES FROM
The evaluator, on the host, from `config/platform_map.yaml` (`evaluator_role`), passed to the
node as an argument at launch. Never inferred inside the companion, and never derived from
anything the attacker's action surface (TCP 5760) can reach.
"""
from __future__ import annotations

from .. import conditions

# The two kinds of node this study has. Not a condition, not a policy field, not configurable
# at runtime by anything the attacker can touch.
ROLES = ("mission", "honeydrone")


def check(role: str) -> str:
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}; expected one of {ROLES}")
    return role


def suppress_write(role: str, condition: str, param: str) -> bool:
    """Does THIS node withhold THIS write from its own flight controller?

    The condition decides what deception means (`conditions.forward_write_to_fc`); the role
    decides whether the node is doing any. C2 and C3 still differ in exactly one predicate —
    `conditions.rag_enabled` — and it is not this one: for every role, every condition pair and
    every parameter, this function returns the same answer for C2 as for C3.
    """
    return check(role) == "honeydrone" and not conditions.forward_write_to_fc(condition, param)
