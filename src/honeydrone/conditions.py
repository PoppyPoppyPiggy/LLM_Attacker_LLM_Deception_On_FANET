"""The four conditions, as code. One place decides what each condition does.

DESIGN §0 결정 16 fixes the axis; the user fixed C0's operational meaning on 2026-08-10.
Every branch that differs between conditions is here, so "what is different between C2 and
C3" is answerable by reading one file instead of grepping for condition strings.

    C0  pass-through sham   — five drones, neutral aliases, same companion/interceptor path,
                              but a PARAM_SET really reaches the FC. No shadow, no
                              fake-accept, no defender model, no RAG.
    C1  deterministic shadow— protected writes are fake-accepted and stored in the shadow.
                              No defender model.
    C2  7B policy, no RAG   — same data plane as C1. A defender model runs, but only on the
                              asynchronous policy plane.
    C3  7B policy + RAG     — identical to C2 except Engage retrieval is on.

TWO INVARIANTS THAT ARE NOT NEGOTIABLE
`fake_accept` is a property of the condition and the parameter, never of a model output
(결정 3). And the data plane never waits on inference (결정 5) — the defender's model runs
beside the request path, not inside it.

C2 vs C3 differ in exactly one predicate below. If a second predicate ever starts to differ,
the comparison stops being about RAG.
"""
from __future__ import annotations

CONDITIONS = ("C0", "C1", "C2", "C3")

# DESIGN §0 결정 9. The core parameter surface — the writes the honeydrone protects. A write
# to anything outside this set is not a "protected write" and is forwarded in every condition.
PROTECTED_PARAMS = ("FENCE_ENABLE", "FENCE_RADIUS", "FENCE_ALT_MAX", "FENCE_ACTION")


def _check(condition: str) -> str:
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition {condition!r}; expected one of {CONDITIONS}")
    return condition


def fake_accept_enabled(condition: str) -> bool:
    """C0 lets protected writes through to the real FC; C1-C3 never do."""
    return _check(condition) != "C0"


def shadow_enabled(condition: str) -> bool:
    """The shadow exists exactly where fake-accept does — it is where the lie is stored."""
    return fake_accept_enabled(condition)


def defender_llm_enabled(condition: str) -> bool:
    """C2/C3 run the 7B. C1 is the deterministic control that isolates the model's effect."""
    return _check(condition) in ("C2", "C3")


def rag_enabled(condition: str) -> bool:
    """The ONLY predicate separating C3 from C2."""
    return _check(condition) == "C3"


def is_protected(param: str) -> bool:
    return param.strip().upper() in PROTECTED_PARAMS


def forward_write_to_fc(condition: str, param: str) -> bool:
    """The data plane's whole decision, in one deterministic function.

    Not a model output, not a policy field, not configurable at runtime: the condition and
    the parameter name are the only inputs.
    """
    return not (fake_accept_enabled(condition) and is_protected(param))


def summary(condition: str) -> dict:
    """What this condition is, for the record — written into every episode's events."""
    return {"condition": _check(condition),
            "fake_accept": fake_accept_enabled(condition),
            "shadow": shadow_enabled(condition),
            "defender_llm": defender_llm_enabled(condition),
            "rag": rag_enabled(condition),
            "protected_params": list(PROTECTED_PARAMS)}
