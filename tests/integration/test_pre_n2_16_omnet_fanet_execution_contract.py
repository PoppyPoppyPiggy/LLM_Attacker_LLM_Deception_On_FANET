"""PRE-N2-16 — OMNeT/FANET execution-gate HERMETIC contracts (P16O-01..13).

These are durable, tracked-source contracts only. They do NOT require OMNeT++/INET to be installed and
do NOT read gitignored simulation/schedule output — the fresh-execution/reproducibility EVIDENCE lives
in docs/PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md + artifacts/evaluation/ (gitignored). Here we lock the
invariants that must hold regardless of host: toolchain pin resolvable, node mapping unique, trace/
schedule schemas valid, proxy replay decision-determinism, I0 pass-through == I2 transport path,
Docker!=FANET, and impairment cannot mutate cognition/Honeydrone state.

Run: python3 tests/integration/test_pre_n2_16_omnet_fanet_execution_contract.py
"""
from __future__ import annotations

import csv
import importlib.util
import json
import pathlib
import random
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


PROXY = _load("dvd/runtime/impairment_proxy.py", "impairment_proxy")
HS = _load("dvd/runtime/honeydrone_state.py", "honeydrone_state")


class ToolchainContract(unittest.TestCase):
    def test_P16O_01_toolchain_version_resolvable(self):
        readme = (REPO / "simulators/omnetpp/fanet/README.md").read_text()
        run = (REPO / "simulators/omnetpp/fanet/scripts/run_m1.sh").read_text()
        self.assertIn("6.0.3", readme)          # OMNeT++ pinned
        self.assertIn("4.5", readme)             # INET pinned
        self.assertIn("omnetpp-6.0.3", run)
        self.assertIn("inet4.5", run)


class NodeMappingContract(unittest.TestCase):
    def test_P16O_02_node_mapping_unique_and_consistent(self):
        rows = list(csv.DictReader((REPO / "simulators/omnetpp/fanet/configs/node_positions.csv").read_text().splitlines()))
        ips = [r["fanet_ip"] for r in rows]
        self.assertEqual(len(ips), len(set(ips)))                 # unique FANET IPs
        sysids = [r["mavlink_sysid"] for r in rows if r["mavlink_sysid"]]
        self.assertEqual(len(sysids), len(set(sysids)))           # unique SYSIDs
        by = {r["node_id"]: r for r in rows}
        self.assertEqual("10.20.0.11", by["MD1"]["fanet_ip"]); self.assertEqual("11", by["MD1"]["mavlink_sysid"])
        self.assertEqual("10.20.0.99", by["HD1"]["fanet_ip"]); self.assertEqual("99", by["HD1"]["mavlink_sysid"])
        self.assertEqual("10.20.0.200", by["ATT"]["fanet_ip"])
        # runtime target registry agrees on the logical ids (no MD/HD swap)
        tg = {t["logical_target_id"]: t for t in json.loads((REPO / "attacker/att_targets.json").read_text())["targets"]}
        self.assertEqual("ATT:MD1", tg["MD1"]["impairment_pair"])
        self.assertEqual("ATT:HD1", tg["HD1"]["impairment_pair"])


class SchemaContract(unittest.TestCase):
    def test_P16O_03_trace_and_schedule_schemas_valid(self):
        for s in ("fanet_route_trace", "fanet_link_trace", "fanet_impairment_schedule"):
            d = json.loads((REPO / ("docs/schemas/%s.schema.json" % s)).read_text())
            self.assertIn("$schema", d)

    def test_P16O_05_schedule_schema_requires_provenance(self):
        d = json.loads((REPO / "docs/schemas/fanet_impairment_schedule.schema.json").read_text())
        for k in ("schedule_id", "variant", "provenance", "records", "derivation_method"):
            self.assertIn(k, d["required"])


class ProxyDeterminism(unittest.TestCase):
    """A route-down window drops deterministically; pass-through forwards. Pure functions only."""

    def _doc(self, records):
        return {"schema_version": "1.0", "schedule_id": "t", "variant": "I2",
                "provenance": {"network_seed": 0}, "records": records}

    def test_P16O_04_proxy_replay_deterministic(self):
        rec = {"src_node": "ATT", "dst_node": "MD1", "timestamp_start": 15.5, "timestamp_end": 16.0,
               "link_up": True, "route_available": False, "loss_probability": 1.0,
               "delay_ms": None, "jitter_ms": None}
        sched = PROXY.Schedule(self._doc([rec]))
        fixture = [15.0, 15.5, 15.7, 15.9, 16.0, 16.5]
        def run():
            rng = random.Random(PROXY._pair_seed(sched.network_seed, 0))
            return [(t,) + PROXY.decide(sched.window_for(("ATT", "MD1"), t), rng) for t in fixture]
        self.assertEqual(run(), run())                            # deterministic
        acts = {t: a for (t, a, _) in run()}
        self.assertEqual("drop", acts[15.5]); self.assertEqual("drop", acts[15.9])
        self.assertEqual("forward", acts[15.0]); self.assertEqual("forward", acts[16.0])

    def test_P16O_06_11_i0_passthrough_same_path_as_i2(self):
        # I0 == 0 records -> window_for None -> decide forwards (pass-through). Same proxy path; only
        # the schedule differs between I0 and I2 (transport comparability).
        i0 = PROXY.Schedule(self._doc([]))
        self.assertIsNone(i0.window_for(("ATT", "MD1"), 15.7))
        self.assertEqual(("forward", 0.0), PROXY.decide(None, random.Random(0)))


class SeparationContract(unittest.TestCase):
    def test_P16O_08_docker_not_fanet_truth(self):
        # production code never treats 10.31.x as FANET topology; the proxy allowlist is labeled NOT FANET
        proxy = (REPO / "dvd/runtime/impairment_proxy.py").read_text()
        self.assertIn("NOT FANET", proxy)
        for f in ("attacker/att_targets.json", "dvd/runtime/impairment_mapping.json"):
            self.assertIn("NOT", (REPO / f).read_text())          # explicit "NOT a FANET" comment

    def test_P16O_09_impairment_cannot_mutate_cognition(self):
        # the proxy imports no attacker cognition module
        proxy = (REPO / "dvd/runtime/impairment_proxy.py").read_text()
        for tok in ("belief_state", "decision_state", "evidence_history"):
            self.assertNotIn(tok, proxy)

    def test_P16O_10_impairment_cannot_mutate_honeydrone_state(self):
        # a network-failure descriptor (processed=False) never advances deception state
        ctrl = HS.HoneydroneController(HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json")))
        r = ctrl.observe("r", "e", "HD1", {"action_type": "read_artifact", "action_id": "a", "request_id": "a",
                                           "processed": False, "artifact_id": "HT-MISSION-ACCESS-001"})
        self.assertIsNone(r)                                      # no transition
        self.assertIsNone(ctrl.snapshot("r", "e", "HD1"))         # no state created
        proxy = (REPO / "dvd/runtime/impairment_proxy.py").read_text()
        self.assertNotIn("honeydrone_state", proxy)


class ArtifactHygiene(unittest.TestCase):
    def test_P16O_12_generated_artifacts_gitignored(self):
        gi = (REPO / ".gitignore").read_text()
        for path in ("artifacts/impairment/", "artifacts/simulations/", "simulators/omnetpp/fanet/generated/"):
            self.assertIn(path, gi)


if __name__ == "__main__":
    unittest.main()
