"""Per-request timing lineage — ALGORITHMS V-14(S-03) (E).

WHY THIS EXISTS
V-13 reported one number per operation: the round trip an attacker measured. That was enough
to say the honeydrone was 200 ms slow, and later that it was 0.3 ms fast, but not enough to say
WHERE the difference came from. S-03 makes the five nodes run the same code over the same path,
so the remaining question is which segment of that path costs what — and that cannot be answered
by a total.

WHY MONOTONIC AND NOT WALL CLOCK
`time.time()` on this host is NTP-disciplined; a step adjustment during a 40-repeat run would
produce negative durations, which read as a measurement bug rather than as what they are. The
raw stamps here come from `time.monotonic()` and are only ever subtracted from each other.
`t_wall` is recorded ONCE per lineage, separately, so an event can still be placed on the
evaluator's timeline — it is never used for a duration.

WHY NOTHING HERE CAN RAISE
An instrumentation failure must not be reported as a data-plane success (S-03 계측 규칙), and
the cheapest way to guarantee that is for the recorder to have no failure mode of its own:
stamping is a dict write, and a duration over a stamp that was never taken is `None` rather than
an exception or a zero. A zero would be a fabricated measurement.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

# The seven points S-03 (E) names, in path order. Declared as a tuple so a typo becomes a
# KeyError in one place instead of a silently absent stamp in the evidence.
STAGES = (
    "attacker_frame_received",
    "decode_complete",
    "upstream_request_sent",
    "fc_response_received",
    "shadow_lookup_complete",
    "frame_pack_complete",
    "attacker_send_complete",
)

# Derived durations, each as (name, from_stage, to_stage). A duration whose endpoints were not
# both stamped is absent from the output — not zero, and not filled in from a neighbour.
DERIVED = (
    ("ingress_decode_ms", "attacker_frame_received", "decode_complete"),
    ("upstream_roundtrip_ms", "upstream_request_sent", "fc_response_received"),
    ("shadow_rewrite_ms", "fc_response_received", "shadow_lookup_complete"),
    ("pack_send_ms", "frame_pack_complete", "attacker_send_complete"),
    ("total_ms", "attacker_frame_received", "attacker_send_complete"),
)


@dataclass
class Lineage:
    """One attacker request and the frames sent because of it.

    `correlation_id` is this proxy's own identifier, not MAVLink's: PARAM_VALUE carries nothing
    tying it to a request (that absence is what V-13(B) had to be rewritten for). It exists so
    the timing record and the data-plane event can be joined afterwards without guessing which
    of several concurrent requests a duration belonged to.
    """
    kind: str
    param: str | None = None
    correlation_id: str = field(default_factory=lambda: f"lin-{uuid.uuid4().hex[:12]}")
    stamps: dict = field(default_factory=dict)
    t_wall: float = field(default_factory=lambda: round(time.time(), 6))

    def mark(self, stage: str) -> float:
        """Stamp a stage and return the raw monotonic value.

        Re-stamping keeps the FIRST value. A retry loop that re-marked `upstream_request_sent`
        would make the round trip look shorter than the attacker's wait actually was, which is
        the one direction of error this whole spec exists to avoid.
        """
        if stage not in STAGES:
            raise KeyError(f"unknown lineage stage {stage!r}; expected one of {STAGES}")
        return self.stamps.setdefault(stage, time.monotonic())

    def ms(self, a: str, b: str) -> float | None:
        ta, tb = self.stamps.get(a), self.stamps.get(b)
        return None if ta is None or tb is None else (tb - ta) * 1000.0

    def durations(self) -> dict:
        out = {}
        for name, a, b in DERIVED:
            v = self.ms(a, b)
            if v is not None:
                out[name] = round(v, 4)
        return out

    def record(self) -> dict:
        """Raw stamps AND derived durations, together (S-03 계측 규칙).

        Keeping only the durations would make a rule change unre-computable from the evidence;
        keeping only the stamps would make every reader re-derive the same five subtractions and
        eventually disagree about one of them.
        """
        return {"correlation_id": self.correlation_id, "kind": self.kind,
                "param": self.param, "t_wall": self.t_wall,
                "monotonic": {k: round(v, 9) for k, v in self.stamps.items()},
                "durations": self.durations()}
