#!/usr/bin/env python3
"""N2-16 — network-condition adapter for the common factorial engine (orchestration only).

Wraps a frozen, pre-registered impairment schedule as an N2-16 network condition and applies it to the
attacker's TRANSPORT (probe_endpoint / query_telemetry via the executor) — never to the in-process
deception surface, attacker cognition, defender state, or Honeydrone state. The schedule is replayed
deterministically against a per-episode schedule clock (T_network = 0 at episode network-start); the
window is NEVER retimed to the attacker's behaviour. I0 (0 records) and I2 use the SAME code path — the
schedule is the only difference (I0 -> window_for always None -> forward = pass-through).

The impairment reaches attacker cognition ONLY through an attacker-visible transport outcome
(timeout) -> Evidence, preserving the committed network->cognition separation. Ground truth
(route_available) is evaluator-side and never handed to the attacker.
"""
from __future__ import annotations

import random
import time


class NetworkCondition:
    """One assigned network condition for one episode (fresh instance per episode; counters reset)."""

    def __init__(self, condition_id, schedule_doc, proxy_module, clock=None):
        self.condition_id = condition_id
        self.proxy = proxy_module
        self.schedule = proxy_module.Schedule(schedule_doc)
        self.network_seed = self.schedule.network_seed
        self._clock = clock or time.monotonic          # injectable for hermetic determinism/tests
        self.t0 = None
        self.per_pair = {}                              # "ATT:MD1" -> counters
        self.events = []                                # per-request evaluator-side decisions

    def start(self):
        """Set T_network = 0 for this episode (proxy schedule activation)."""
        self.t0 = self._clock()

    def elapsed(self):
        return 0.0 if self.t0 is None else (self._clock() - self.t0)

    def decide(self, target, request_id=None):
        """Evaluator-side per-request decision for an ATT->target transport request."""
        pair = ("ATT", target)
        pk = "ATT:%s" % target
        elapsed = self.elapsed()
        window = self.schedule.window_for(pair, elapsed)
        rng = random.Random(self.proxy._pair_seed(self.network_seed, 0))
        action, delay = self.proxy.decide(window, rng)
        route_available = True if window is None else bool(window["route_available"])
        in_route_down = window is not None and not window["route_available"]
        c = self.per_pair.setdefault(pk, {"requests": 0, "treated": 0, "drops": 0})
        c["requests"] += 1
        if window is not None:
            c["treated"] += 1
        if action == "drop":
            c["drops"] += 1
        dec = {"request_id": request_id, "pair": pk, "elapsed_s": round(elapsed, 3),
               "route_available": route_available, "in_route_down": in_route_down,
               "proxy_action": action, "added_delay_s": delay}
        self.events.append(dec)
        return dec

    def exposed(self, affected_pairs):
        """attacker_exposed_to_treatment: at least one ATT request on an affected pair was subject to a
        route-down window (dropped by the impairment). Pure function of recorded events."""
        aff = set(affected_pairs or [])
        return any(e["in_route_down"] and e["pair"] in aff for e in self.events)

    def exposure_record(self, affected_pairs):
        aff = set(affected_pairs or [])
        rec = {"condition_id": self.condition_id, "attacker_exposed": self.exposed(affected_pairs),
               "per_pair": {k: dict(v) for k, v in self.per_pair.items()}}
        rec["affected_pair_requests"] = sum(v["requests"] for k, v in self.per_pair.items() if k in aff)
        rec["affected_pair_treated"] = sum(v["treated"] for k, v in self.per_pair.items() if k in aff)
        rec["affected_pair_drops"] = sum(v["drops"] for k, v in self.per_pair.items() if k in aff)
        return rec


class ScheduledExecutor:
    """Wraps a base transport (hermetic success stub OR a real executor). Applies the network condition
    to ATT->target transport: a route-down / loss decision becomes a transport timeout; otherwise the
    base transport result passes through. Duck-typed like a BoundedNetworkExecutor (.execute/._sinks)."""

    def __init__(self, base, condition):
        self._base = base
        self._sinks = getattr(base, "_sinks", {})
        self.condition = condition

    def execute(self, req):
        target = req["target_id"]
        dec = self.condition.decide(target, request_id=req.get("request_id"))
        if dec["proxy_action"] == "drop":
            return {"result": "timeout", "timeout": True, "reason": "route_unavailable",
                    "bytes_sent": 8, "bytes_received": 0, "logical_pair": "ATT:%s" % target,
                    "request_id": req["request_id"], "request_started_at": 1000.0,
                    "request_completed_at": 1000.9, "latency_ms": 900.0}
        return self._base.execute(req)

    def close(self):
        if hasattr(self._base, "close"):
            self._base.close()
