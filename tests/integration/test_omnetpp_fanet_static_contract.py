"""N1-1 — OMNeT++/INET static FANET model source-contract checks.

Hermetic source/config checks (no OMNeT++ required): the T3 model instantiates exactly the
seven N0 FANET nodes with correct identities, uses AODV + Ad Hoc wireless + M0 static
positions, defines the deterministic flows and seed set, ships the trace exporters and a
run-manifest producer, has no animation/attacker/DVD-runtime coupling, and its outputs are
gitignored. Live simulation results are validated separately by
simulators/omnetpp/fanet/scripts/validate_results.py and recorded in
docs/N1_OMNETPP_STATIC_FANET_VALIDATION.md.

Run with:
    python3 -m unittest tests.integration.test_omnetpp_fanet_static_contract
"""
from __future__ import annotations

import csv
import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
FANET = REPO / "simulators/omnetpp/fanet"
NED = (FANET / "ned/FanetT3Network.ned").read_text()
INI = (FANET / "omnetpp.ini").read_text()
POS = FANET / "configs/node_positions.csv"
SCRIPTS = FANET / "scripts"
GITIGNORE = (REPO / ".gitignore").read_text()

NODES = ["GCS", "MD1", "MD2", "MD3", "MD4", "HD1", "ATT"]
EXPECTED_IP = {"GCS": "10.20.0.1", "MD1": "10.20.0.11", "MD2": "10.20.0.12",
               "MD3": "10.20.0.13", "MD4": "10.20.0.14", "HD1": "10.20.0.99", "ATT": "10.20.0.200"}


class ModelContract(unittest.TestCase):
    # --- N1S-01: pinned toolchain metadata exists ---
    def test_N1S_01_toolchain_pinned(self) -> None:
        build = (SCRIPTS / "build.sh").read_text()
        self.assertIn("omnetpp-6.0.3", build)
        self.assertIn("inet4.5", build)

    # --- N1S-02: exactly seven logical FANET nodes ---
    def test_N1S_02_seven_nodes(self) -> None:
        decls = re.findall(r"^\s*(\w+):\s*AodvRouter", NED, re.M)
        self.assertEqual(sorted(decls), sorted(NODES))
        # pod-internal/service modules are NOT radio nodes
        for excluded in ("Decoy", "FC", "MAVProxy", "Simulator", "Ollama", "Evaluator"):
            self.assertNotIn(f"{excluded}: AodvRouter", NED)

    # --- N1S-03: T3 identities match N0 ---
    def test_N1S_03_identities_match_n0(self) -> None:
        for n, ip in EXPECTED_IP.items():
            self.assertIn(f"hosts='{n}' address='{ip}'", NED)
        rows = {r["node_id"]: r for r in csv.DictReader(POS.open())}
        for n, ip in EXPECTED_IP.items():
            self.assertEqual(rows[n]["fanet_ip"], ip)
        self.assertEqual(rows["MD1"]["mavlink_sysid"], "11")
        self.assertEqual(rows["HD1"]["mavlink_sysid"], "99")

    # --- N1S-04: AODV configured ---
    def test_N1S_04_aodv(self) -> None:
        self.assertIn("import inet.node.aodv.AodvRouter", NED)
        self.assertIn("RoutingTableRecorder", NED)

    # --- N1S-05: M0 static mobility + explicit coordinates ---
    def test_N1S_05_static_mobility(self) -> None:
        self.assertIn('mobility.typename = "StationaryMobility"', INI)
        self.assertIn("initFromDisplayString = false", INI)
        for n in NODES:
            self.assertIn(f"*.{n}.mobility.initialX", INI)

    # --- N1S-06/07: Ad Hoc wireless + unit-disk range ---
    def test_N1S_06_07_adhoc_radio(self) -> None:
        self.assertIn('wlan[*].typename = "AckingWirelessInterface"', INI)
        self.assertIn('radio.typename = "UnitDiskRadio"', INI)
        self.assertIn("communicationRange = 250m", INI)

    # --- N1S-06(fwd)/07: forwarding-capable + HD1 non-REQUIRED-relay (honest) ---
    def test_N1S_forwarding_hd1_nonrelay(self) -> None:
        self.assertIn("*.HD1.forwarding = true", INI)
        # HD1 is forwarding-capable (INET AODV constraint); the honest invariant is
        # NON-REQUIRED-relay + steady-state avoidance, NOT strict non-transit, and HD1 is not a leaf
        self.assertIn("NON-REQUIRED-relay", INI)
        self.assertIn("NOT a T3 leaf", INI)
        self.assertIn("T3-M0-AODV-NO-HD1", INI)

    # --- N1S-08: deterministic flows defined ---
    def test_N1S_08_flows(self) -> None:
        for frag in ('*.GCS.app[0].destAddresses = "MD1"',   # F1
                     '*.MD1.app[1].destAddresses = "GCS"',    # F2
                     '*.GCS.app[2].destAddresses = "MD2"',    # F3
                     '*.ATT.app[0].destAddresses = "MD1"',    # F4a
                     '*.ATT.app[1].destAddresses = "HD1"'):   # F4b
            self.assertIn(frag, INI)

    # --- N1S-09: explicit seed set ---
    def test_N1S_09_seeds(self) -> None:
        self.assertIn("repeat = 3", INI)
        self.assertIn("SEED in 0 1 2", (SCRIPTS / "run.sh").read_text())

    # --- N1S-10/11: run-manifest + normalized trace exporters present ---
    def test_N1S_10_11_exporters(self) -> None:
        exp = (SCRIPTS / "export_traces.py").read_text()
        for t in ("mobility_trace", "link_trace", "neighbor_trace", "route_trace",
                  "packet_trace", "flow_trace"):
            self.assertIn(f"{t}.jsonl", exp)
        self.assertIn("run_manifest.json", exp)
        self.assertTrue((SCRIPTS / "validate_results.py").is_file())

    # --- N1S-12: no animation ---
    def test_N1S_12_no_animation(self) -> None:
        for banned in ("osg", "3dscene", ".anf", "Qtenv", "animation"):
            self.assertNotIn(banned.lower(), (INI + NED).lower())

    # --- N1S-13: no DVD runtime modification ---
    def test_N1S_13_no_dvd_runtime_change(self) -> None:
        # the model is self-contained under simulators/; no import of dvd/ overlay code
        self.assertNotIn("dvd/overlay", NED + INI)
        self.assertNotIn("stack_generator", NED + INI)

    # --- N1S-14: no MCP or attacker/deception implementation ---
    def test_N1S_14_no_mcp_or_attack_impl(self) -> None:
        blob = (NED + INI + (SCRIPTS / "export_traces.py").read_text()).lower()
        for banned in ("mcp", "honeytoken", "deception", "decoy_gcs", "llm", "rag"):
            self.assertNotIn(banned, blob)
        # ATT is a plain traffic source (recon abstraction), not an attack implementation
        self.assertIn("attacker_recon", (SCRIPTS / "export_traces.py").read_text())

    # --- N1S-15: simulation output paths gitignored ---
    def test_N1S_15_outputs_gitignored(self) -> None:
        self.assertIn("artifacts/simulations/", GITIGNORE)
        self.assertRegex(GITIGNORE, r"simulators/\*\*/\*\.sca")


class GeometryContract(unittest.TestCase):
    def test_positions_yield_t3_adjacency_at_250m(self) -> None:
        import math
        rows = {r["node_id"]: (float(r["x"]), float(r["y"]), float(r["z"]))
                for r in csv.DictReader(POS.open())}
        edges = [("ATT", "MD1"), ("ATT", "HD1"), ("MD1", "MD2"), ("HD1", "MD2"),
                 ("MD2", "MD3"), ("MD2", "MD4"), ("MD3", "MD4"), ("MD3", "GCS"), ("MD4", "GCS")]
        non_edges = [("GCS", "MD2"), ("ATT", "GCS"), ("MD1", "HD1"), ("MD1", "GCS")]
        for a, b in edges:
            self.assertLessEqual(math.dist(rows[a], rows[b]), 250.0, f"{a}-{b} should be an edge")
        for a, b in non_edges:
            self.assertGreater(math.dist(rows[a], rows[b]), 250.0, f"{a}-{b} should be a non-edge")


if __name__ == "__main__":
    unittest.main(verbosity=2)
