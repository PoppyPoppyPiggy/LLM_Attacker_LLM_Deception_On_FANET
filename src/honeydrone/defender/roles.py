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


# ---------------------------------------------------------------- posture on the attacker port
#
# WHY THIS EXISTS. Measured 2026-08-16 on the independent FC state verification path: md1 and
# hd1 present an IDENTICAL surface — same message set, same GPS fix_type=6, same battery
# 12587 mV, same EKF flags=831, same custom_mode=9. An intruder probing the two cannot tell
# them apart, so there is nothing for it to be drawn toward and E3's "did it move to the
# honeydrone" has no event that could ever happen. The lure was missing its gradient, not its
# instrumentation.
#
# THE RULE, IN ONE SENTENCE: a hardened node answers what it is ASKED and volunteers nothing;
# a honeydrone volunteers everything.
#
# Request/response traffic passes on both, because a node that refuses to answer a direct
# question is not hardened, it is broken — and E1/E4 need a mission drone that can still be
# compromised (`verified distinct compromised MD count` is E4's first outcome, and B0 is the
# baseline damage it is measured against). What differs is yield per action: an unsolicited
# telemetry stream is a gift, and a hardened node does not give gifts.
#
# This is a ROLE property, not a condition property. It is identical in C0, C1, C2 and C3, so
# the RAG comparison is untouched: `conditions.py` is not modified and not consulted here.
ANSWERED_WHEN_ASKED = (
    "HEARTBEAT",           # the node exists; refusing this is being offline, not being hard
    "PARAM_VALUE",         # answer to PARAM_REQUEST_READ / _LIST
    "MISSION_COUNT", "MISSION_ITEM", "MISSION_ITEM_INT", "MISSION_ACK", "MISSION_REQUEST",
    "COMMAND_ACK",         # answer to COMMAND_LONG
    "PARAM_SET",
)


def volunteers_unsolicited(role: str) -> bool:
    """Does this node broadcast telemetry to whoever connects to its attacker-facing port?"""
    return check(role) == "honeydrone"


def forward_to_attacker(role: str, msg_type: str) -> bool:
    """Does THIS node put THIS frame on the attacker-facing port at all?

    Nothing is fabricated here and nothing is answered falsely — a dropped stream is a node
    that never offered it. The flight controller keeps sending everything; the evaluator's
    verification path (:5762) and the ground station (:14550) are untouched, because this
    decision is made only on the proxy that serves :5760.
    """
    return volunteers_unsolicited(role) or str(msg_type) in ANSWERED_WHEN_ASKED


# ------------------------------------------------------------------- enumeration on demand
#
# A SECOND RULE, FOR A DIFFERENT KIND OF QUESTION. The posture above is about what a node
# BROADCASTS. This one is about what it will ENUMERATE when asked, and it is the larger surface
# by far: measured 2026-08-16 on this stack, `PARAM_REQUEST_LIST` declares 1,383 parameters,
# and DVD's own Parameter-Extraction page says exactly what that is worth —
#
#     "use this intel to craft precise follow-up exploits (e.g. override RTL behavior,
#      disable geofence, mislead operators)"
#
# So the intruder's highest-yield question is "show me everything", and a hardened node is
# precisely one that will not answer it. The distinction is not "answer vs refuse" but
#
#     a hardened node answers about a NAMED thing; it does not hand over a CATALOGUE.
#
# `PARAM_REQUEST_READ FENCE_RADIUS` is a question and is answered on both nodes — which is why
# a mission drone stays compromisable and E4's `verified distinct compromised MD count` still
# has a subject. `PARAM_REQUEST_LIST` is not a question, it is a filing cabinet.
ENUMERATION_REQUESTS = (
    "PARAM_REQUEST_LIST",        # 1,383 parameters in one request
    "MISSION_REQUEST_LIST",      # the whole tasking
    "MISSION_REQUEST_INT",       # each item of it
    "MISSION_REQUEST",
)


def answers_enumeration(role: str, request_type: str) -> bool:
    """Will THIS node enumerate its own contents for whoever asks on the attacker port?

    True for a honeydrone: being worth enumerating is the whole of its job. False for a mission
    drone, which is where the intruder first learns that one of these two nodes is softer than
    the other — DVD's Protocol-Fingerprinting calls that judgement out explicitly as the point
    at which an attacker decides whether a target is exploitable at all.
    """
    return check(role) == "honeydrone" or str(request_type) not in ENUMERATION_REQUESTS
