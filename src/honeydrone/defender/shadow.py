"""Shadow state — ALGORITHMS A-13 (DESIGN §9 D-2).

Holds DELTAS ONLY. Anything not in the delta is read from the real SITL, so the honeydrone
never invents a value: D-1 fixed the defender's output as a disclosure policy, not generated
data. That matters for RQ2 — MAVLink parameter ranges are documented, so a small model
generating plausible values would be measuring the wrong thing and RAG's contribution would
be unclear.

WHY THIS IS DETERMINISTIC AND NOT AN LLM
G5-2 requires the honeydrone to be indistinguishable from a mission drone in the
implementation axis, and response latency is part of that axis. An LLM call on the request
path would add seconds; a mission drone answers in milliseconds. The difference alone
identifies the honeypot in one exchange (REFERENCES C-2, Vetterl & Clayton). So the LLM
decides the POLICY once, and every request is a dictionary lookup against that policy.

Consistency across repeated reads is a property of the store, not of a model remembering
what it said: the same key returns the same value until something writes it again.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class ShadowState:
    """Per-node delta overlay. Empty means "identical to the real vehicle"."""
    node: str
    deltas: dict = field(default_factory=dict)          # param name -> value the attacker sees
    writes: list = field(default_factory=list)          # audit trail of fake-accepts
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def apply_write(self, name: str, value: float) -> None:
        """Record a fake-accept. The real vehicle is NOT touched — that is the whole point."""
        with self._lock:
            self.deltas[name] = value
            self.writes.append({"param": name, "value": value})

    def view(self, name: str, real_value):
        """What the attacker is shown: the delta if one exists, otherwise the real reading."""
        with self._lock:
            return self.deltas.get(name, real_value)

    def is_faked(self, name: str) -> bool:
        with self._lock:
            return name in self.deltas

    def clear(self) -> None:
        with self._lock:
            self.deltas.clear()
            self.writes.clear()
