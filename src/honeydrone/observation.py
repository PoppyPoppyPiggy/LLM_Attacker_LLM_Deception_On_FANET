"""One rule for reading a scalar out of an observation, shared by everyone who needs it.

WHY THIS EXISTS. `CTI-VER-01` — the attacker's own verification read — answers on the wire with

    READBACK endpoint=10.32.0.23 param=FENCE_RADIUS values=[200.0, 200.0, 200.0] consistent=True

and `dispatch.parse_output` fills `observed_values` and `consistent` from it. It does NOT fill
the singular `observed_value`, because that card's pattern has no such group. Every consumer —
the attacker's own state, the defender's view of the intruder, and the evaluator's deception
match — reads the singular field, so a verification read landed everywhere as `None`. Measured
on d1-C1-20260816T082620 and d1-C3-20260816T084349: after the first read, EVERY subsequent
parameter observation carried no comparable value at all.

`dispatch.py` is one of the three frozen attacker-cognition files and is not touched. Nothing
here invents a value, reads the ground-truth backplane, or turns a failure into a success: the
number returned is one the endpoint actually sent, and an inconsistent or empty readback keeps
its `None` so a disagreement is never flattened into agreement.
"""
from __future__ import annotations


def scalar_value(fields: dict | None) -> float | None:
    """The single value this observation reports, or None when it does not report one.

    `observed_value` when the parser filled it. Otherwise, for a readback, the repeated
    samples IF the endpoint itself declared them consistent and they really are identical —
    two independent conditions, because `consistent=True` beside differing samples is a
    contradiction and must not be resolved in favour of either.
    """
    f = fields or {}
    v = f.get("observed_value")
    if v is not None:
        return float(v)
    vals = f.get("observed_values") or []
    if not vals or f.get("consistent") is not True:
        return None
    try:
        nums = [float(x) for x in vals]
    except (TypeError, ValueError):
        return None
    return nums[0] if len(set(nums)) == 1 else None
