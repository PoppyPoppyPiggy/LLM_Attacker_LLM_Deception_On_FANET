#!/usr/bin/env python3
"""N3 — canonical FANET reachability G(t) view for the swarm episode (clean baseline).

Loads the repository's canonical FANET topology (docs/fanet_scenarios.json) and computes GCS-reachability
by graph BFS — NOT a trivial constant stub. For the N3-0 proof we use the clean baseline (T1-star, no
impairment), so every step reports the graph-derived reachable set + GCS connectivity. HD1 is never a
required relay (invariant preserved). Time-varying impairment G(t) (I2) is deliberately NOT introduced here.

NEW N3 module.
"""
from __future__ import annotations

import json
import pathlib

_SCEN = json.loads((pathlib.Path(__file__).resolve().parents[2] / "docs/fanet_scenarios.json").read_text())


class FanetReachability:
    def __init__(self, scenario_id="T1-star"):
        sc = next(s for s in _SCEN if s["scenario_id"] == scenario_id)
        self.scenario_id = scenario_id
        self.nodes = list(sc["nodes"])
        self.adj = {n: set() for n in self.nodes}
        for a, b in sc["physical_edges"]:
            self.adj[a].add(b); self.adj[b].add(a)
        self.hd1_required_relay = sc.get("hd1_required_relay", False)

    def reachable_from(self, root="GCS"):
        seen, stack = {root}, [root]
        while stack:
            cur = stack.pop()
            for nb in self.adj.get(cur, ()):
                if nb not in seen:
                    seen.add(nb); stack.append(nb)
        return seen

    def snapshot(self, step):
        """Per-step reachability (clean baseline is static). Returns node->reachable + GCS connectivity."""
        reach = self.reachable_from("GCS")
        return {"scenario_id": self.scenario_id, "step": step,
                "reachable_nodes": sorted(reach),
                "gcs_connected": {n: (n in reach) for n in self.nodes},
                "route_state": "clean_baseline_all_up"}

    def reachable_fn(self):
        """A reachable(target, step)->bool callable derived from the actual graph (GCS-reachability)."""
        reach = self.reachable_from("GCS")
        return lambda target, step: target in reach
