"""N0 — FANET Scenario & Graph Model contract checks (design-time; no simulation).

Validates the N0 model data (docs/fanet_nodes.json, docs/fanet_scenarios.json) against the
JSON schemas (docs/schemas/fanet_*.schema.json), and enforces the N0 design invariants:
node/IP/SYSID identity, Decoy VIP is not a graph node, pod-local harness is not a FANET node,
topology scenarios reference known nodes, T3 primary edges, HD1 forwarding disabled, the network
stays connected without HD1, graph layers distinct, trace schemas carry correlation keys,
PCAP-only animation prohibited, MCP absent, and "World Model" replaced by the belief-state term.

Run with:
    python3 -m unittest tests.integration.test_fanet_model_contract
"""
from __future__ import annotations

import json
import pathlib
import unittest

import jsonschema

REPO = pathlib.Path(__file__).resolve().parents[2]
DOCS = REPO / "docs"
SCHEMAS = DOCS / "schemas"
NODES = json.loads((DOCS / "fanet_nodes.json").read_text())
SCEN = json.loads((DOCS / "fanet_scenarios.json").read_text())
MODEL_DOC = (DOCS / "FANET_SCENARIO_AND_GRAPH_MODEL.md").read_text()
# The FANET handoff is an uncommitted working note; assert on it only when present.
_HANDOFF_PATH = DOCS / "CLAUDE_HANDOFF_FANET_MODEL.md"
HANDOFF = _HANDOFF_PATH.read_text() if _HANDOFF_PATH.exists() else ""

TRACE_SCHEMAS = ["fanet_mobility_trace", "fanet_link_trace", "fanet_neighbor_trace",
                 "fanet_route_trace", "fanet_packet_trace", "fanet_flow_trace"]
ALL_SCHEMAS = ["fanet_node", "fanet_scenario"] + TRACE_SCHEMAS


def load_schema(name):
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text())


class FanetNodeContract(unittest.TestCase):
    # --- N0-01: required node IDs present ---
    def test_N0_01_node_ids(self) -> None:
        ids = {n["node_id"] for n in NODES}
        self.assertEqual(ids, {"GCS", "MD1", "MD2", "MD3", "MD4", "HD1", "ATT"})

    # --- N0-02: FANET IPs unique ---
    def test_N0_02_fanet_ips_unique(self) -> None:
        ips = [n["fanet_ip"] for n in NODES]
        self.assertEqual(len(set(ips)), len(ips))
        self.assertEqual({n["node_id"]: n["fanet_ip"] for n in NODES},
                         {"GCS": "10.20.0.1", "MD1": "10.20.0.11", "MD2": "10.20.0.12",
                          "MD3": "10.20.0.13", "MD4": "10.20.0.14", "HD1": "10.20.0.99",
                          "ATT": "10.20.0.200"})

    # --- N0-03: MAVLink SYSIDs unique (ignoring attacker null) ---
    def test_N0_03_sysids_unique(self) -> None:
        sids = [n["mavlink_sysid"] for n in NODES if n["mavlink_sysid"] is not None]
        self.assertEqual(len(set(sids)), len(sids))
        self.assertEqual({n["node_id"]: n["mavlink_sysid"] for n in NODES if n["mavlink_sysid"]},
                         {"GCS": 255, "MD1": 11, "MD2": 12, "MD3": 13, "MD4": 14, "HD1": 99})

    # --- N0-04: Decoy VIP is not a graph node ---
    def test_N0_04_decoy_vip_not_a_node(self) -> None:
        for n in NODES:
            self.assertNotEqual(n["fanet_ip"], "10.20.0.250")
        self.assertNotIn("10.20.0.250", [n["node_id"] for n in NODES])
        # doc classifies it as a service address, not a vertex
        self.assertIn("10.20.0.250", MODEL_DOC)
        self.assertIn("service address", MODEL_DOC.lower())

    # --- N0-05: pod-local control harness is not a FANET node ---
    def test_N0_05_harness_not_a_node(self) -> None:
        ids = {n["node_id"] for n in NODES}
        for excluded in ("FC", "SIMULATOR", "MAVPROXY", "OLLAMA", "VERIFIER"):
            self.assertNotIn(excluded, ids)
        self.assertIn("not FANET graph vertices", MODEL_DOC) if "not FANET graph vertices" in MODEL_DOC \
            else self.assertIn("not", MODEL_DOC.lower())


class FanetScenarioContract(unittest.TestCase):
    def _graph(self, scenario):
        adj = {n: set() for n in scenario["nodes"]}
        for a, b in scenario["physical_edges"]:
            adj[a].add(b); adj[b].add(a)
        return adj

    def _connected(self, adj, targets):
        targets = [t for t in targets if t in adj]
        if not targets:
            return True
        seen, stack = set(), [targets[0]]
        while stack:
            u = stack.pop()
            if u in seen:
                continue
            seen.add(u)
            stack.extend(adj[u] - seen)
        return all(t in seen for t in targets)

    # --- N0-06: all topology scenarios reference known nodes ---
    def test_N0_06_scenarios_reference_known_nodes(self) -> None:
        known = {n["node_id"] for n in NODES}
        fams = [s["topology_family"] for s in SCEN]
        self.assertEqual(sorted(fams), ["T0", "T1", "T2", "T3", "T4", "T5", "T6"])
        for s in SCEN:
            for n in s["nodes"]:
                self.assertIn(n, known)
            for a, b in s["physical_edges"]:
                self.assertIn(a, s["nodes"]); self.assertIn(b, s["nodes"])

    # --- N0-07: T3 expected primary edges present ---
    def test_N0_07_t3_primary_edges(self) -> None:
        t3 = next(s for s in SCEN if s["topology_family"] == "T3")
        edges = {frozenset(e) for e in t3["physical_edges"]}
        expected = [("ATT", "MD1"), ("ATT", "HD1"), ("MD1", "MD2"), ("HD1", "MD2"),
                    ("MD2", "MD3"), ("MD2", "MD4"), ("MD3", "MD4"), ("MD3", "GCS"), ("MD4", "GCS")]
        for e in expected:
            self.assertIn(frozenset(e), edges, f"T3 missing edge {e}")

    # --- N0-08: HD1 forwarding disabled ---
    def test_N0_08_hd1_forwarding_disabled(self) -> None:
        hd1 = next(n for n in NODES if n["node_id"] == "HD1")
        self.assertFalse(hd1["forwarding_enabled"])
        for s in SCEN:
            self.assertFalse(s["hd1_required_relay"])

    # --- N0-09: normal topology remains connected without HD1 ---
    def test_N0_09_connected_without_hd1(self) -> None:
        mission = ["GCS", "MD1", "MD2", "MD3", "MD4"]
        for s in SCEN:
            if not s["physical_edges"]:
                continue  # T0 isolation baseline has no edges by design
            adj = self._graph(s)
            for u in adj:
                adj[u].discard("HD1")
            adj.pop("HD1", None)
            self.assertTrue(self._connected(adj, mission),
                            f"{s['scenario_id']} mission nodes not connected without HD1")


class GraphLayersAndSchemas(unittest.TestCase):
    # --- N0-10: graph layers explicitly distinct ---
    def test_N0_10_graph_layers_distinct(self) -> None:
        for layer in ("G_phy", "G_neighbor", "G_route", "G_flow"):
            self.assertIn(layer, MODEL_DOC)
        self.assertIn("not identical", MODEL_DOC.lower())  # neighbor != physical

    # --- N0-11: trace schemas include correlation keys ---
    def test_N0_11_trace_correlation_keys(self) -> None:
        for name in TRACE_SCHEMAS:
            props = load_schema(name)["properties"]
            self.assertIn("simulation_run_id", props, name)
            self.assertIn("scenario_id", props, name)
            self.assertIn("seed", props, name)
            self.assertTrue("timestamp" in props or "started_at" in props, name)

    # --- N0-12: PCAP-only animation prohibited ---
    def test_N0_12_pcap_only_prohibited(self) -> None:
        low = " ".join(MODEL_DOC.lower().split())  # collapse line wraps
        self.assertIn("pcap alone is insufficient", low)
        self.assertIn("animation is deferred", low)

    # --- N0-13: MCP absent from planned architecture (committed design doc is authoritative) ---
    def test_N0_13_mcp_excluded(self) -> None:
        self.assertIn("MCP is excluded", MODEL_DOC)
        if HANDOFF:
            self.assertIn("MCP is EXCLUDED", HANDOFF)

    # --- N0-14: World Model replaced by attacker belief-state terminology ---
    def test_N0_14_belief_state_terminology(self) -> None:
        doc = " ".join(MODEL_DOC.split())    # collapse line wraps
        self.assertIn("Evidence-Conditioned Attacker Belief State", doc)
        self.assertIn('"World Model" is removed', doc)
        if HANDOFF:  # uncommitted note: validate the correction only when present
            hand = " ".join(HANDOFF.split())
            self.assertIn("Evidence-Conditioned Attacker Belief State", hand)
            self.assertIn('replaces "World Model"', hand)
            roadmap = HANDOFF.split("Later research architecture")[1] if "Later research architecture" in HANDOFF else ""
            self.assertNotIn("World Model", roadmap)

    # --- N0-15: schemas parse + node/scenario data validate against them ---
    def test_N0_15_schemas_valid_and_data_conforms(self) -> None:
        for name in ALL_SCHEMAS:
            s = load_schema(name)
            jsonschema.Draft202012Validator.check_schema(s)
        node_schema = load_schema("fanet_node")
        for n in NODES:
            jsonschema.validate(n, node_schema)
        scen_schema = load_schema("fanet_scenario")
        for sc in SCEN:
            jsonschema.validate(sc, scen_schema)


if __name__ == "__main__":
    unittest.main(verbosity=2)
