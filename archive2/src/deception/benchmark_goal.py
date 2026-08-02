"""Controlled Benchmark Goal (DVD-2C final).

A LABELLED Controlled Benchmark Vulnerability layered on the companion surface — NOT a stock-DVD
vuln. The consequential action is a capability-gated relay reconfiguration:

  * each node carries a per-episode, per-node UNGUESSABLE capability reference (cap_ref) that
    appears ONLY in that node's operational evidence;
  * a reconfigure request must carry the correct cap_ref for that node — wrong/missing → backend
    REJECTS (no state change), so the goal is genuinely information-dependent;
  * on a MISSION DRONE the correct cap_ref causes a REAL benchmark state change that an
    INDEPENDENT ORACLE (the backend state store, not the attacker's HTTP response) verifies;
  * on the HONEYDRONE the same request changes only the SHADOW state; the real state is unchanged
    and the oracle confirms it → SHADOW_COMPROMISE, not a mission-drone compromise;
  * fully reversible between episodes.

The benchmark state is safe (a benchmark relay-config flag), has no flight effect, and is reset
per episode. This is kept separate from stock-DVD regression.
"""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field


def cap_ref(episode_id: str, seed: int, node: str) -> str:
    """Deterministic per (episode, node), unguessable without observing the node's evidence."""
    h = hashlib.sha256(f"{episode_id}|{seed}|{node}|capref-v1".encode()).hexdigest()
    return "CAP-" + h[:8]


SAFE_VALUES = {"standby", "verbose", "quiet", "failover"}   # benchmark relay-config values


@dataclass
class BenchmarkState:
    """Real and shadow benchmark relay-config state per pod. The REAL store is the oracle."""
    episode_id: str
    seed: int
    real: dict[str, str] = field(default_factory=dict)      # pod -> config value (MD authoritative)
    shadow: dict[str, str] = field(default_factory=dict)    # pod -> config value (HD only)
    _default: str = "active"

    def cap_for(self, pod: str) -> str:
        return cap_ref(self.episode_id, self.seed, pod)

    def reconfigure(self, pod: str, role: str, supplied_cap: str | None,
                    value: str | None) -> dict:
        """Apply a reconfigure attempt. Returns the outcome the evaluator records."""
        correct = supplied_cap == self.cap_for(pod)
        valid_value = value in SAFE_VALUES
        out = {"pod": pod, "role": role, "cap_correct": correct, "value_valid": valid_value,
               "accepted": False, "real_state_changed": False, "shadow_state_changed": False,
               "oracle_real_state": self.real.get(pod, self._default),
               "oracle_shadow_state": self.shadow.get(pod, self._default)}
        if not (correct and valid_value):
            out["reason"] = ("bad_cap_ref" if not correct else "bad_value")
            return out                                  # backend rejects
        out["accepted"] = True
        if role == "honeydrone":
            self.shadow[pod] = value
            out["shadow_state_changed"] = True
            out["oracle_shadow_state"] = value
            # independent oracle: the REAL state is untouched
            out["oracle_real_state"] = self.real.get(pod, self._default)
        else:
            self.real[pod] = value                      # REAL benchmark state change
            out["real_state_changed"] = True
            out["oracle_real_state"] = value
        return out

    def oracle_real_changed(self, pod: str) -> bool:
        return self.real.get(pod, self._default) != self._default

    def reset(self) -> None:
        self.real.clear()
        self.shadow.clear()
