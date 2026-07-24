"""PRE-N3-3 scenario replication gate — contract (GPU-free).

Machine-checks the scenario registry, SV1..SV15 validator, runtime-state fingerprints, protocol hash guard
(refuse-on-mismatch), and balanced run order. Does NOT launch services or Ollama. Touches no frozen N2.

Run: python3 -m unittest tests.integration.test_n3_scenario_gate_contract
"""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from experiment.common import n3_scenario as SCN, n3_protocol_guard as GUARD   # noqa: E402
from experiment.n3_3_scenario_gate import balanced_run_order                    # noqa: E402


class ScenarioRegistry(unittest.TestCase):
    def test_twelve_scenarios_present(self):
        sc = SCN.load_scenarios()
        self.assertEqual(12, len(sc))
        self.assertEqual(12, len({s["scenario_id"] for s in sc}))

    def test_no_forbidden_outcome_fields(self):
        blob = json.dumps(SCN.load_scenarios()).lower()
        for tok in ("expected_ddr", "expected_med", "expected_winner", "expected_d2",
                    "target_value_bonus", "survivability_bonus", "belief_bonus"):
            self.assertNotIn(tok, blob)

    def test_unique_fingerprints(self):
        sc = SCN.load_scenarios()
        fps = {SCN.fingerprint(s) for s in sc}
        self.assertEqual(len(sc), len(fps))            # every scenario is a distinct runtime state


class SVValidator(unittest.TestCase):
    def test_SV1_through_SV15_pass(self):
        ok, checks = SCN.validate()
        failed = [k for k, (p, _) in checks.items() if not p]
        self.assertTrue(ok, "SV failures: %s" % failed)
        self.assertEqual(15, len(checks))

    def test_all_scenarios_mission_valid_at_t0(self):
        for s in SCN.load_scenarios():
            self.assertTrue(s["expected_initial_mission_validity"]["valid"])
            self.assertGreaterEqual(len(s["fanet"]["reachable_mission_drones"]), s["K"])  # >=K reachable

    def test_hd1_never_required_relay(self):
        for s in SCN.load_scenarios():
            self.assertFalse(s["fanet"]["hd1_required_relay"])


class ProtocolGuard(unittest.TestCase):
    def test_manifest_guard_verifies_and_detects_tamper(self):
        m = json.loads((REPO / "experiment/n3_full_experiment_manifest.json").read_text())
        ok, diffs = GUARD.verify(m)
        self.assertTrue(ok, "clean verify failed: %s" % diffs)
        m["frozen_hashes"]["scenario_registry"] = "deadbeefdeadbeef"
        ok2, diffs2 = GUARD.verify(m)
        self.assertFalse(ok2)                          # refuse-on-mismatch
        self.assertIn("scenario_registry", diffs2)


class RunOrder(unittest.TestCase):
    def test_run_order_balanced(self):
        ro = balanced_run_order(SCN.load_scenarios())
        self.assertEqual(12, len(ro["order"]))
        for seq in ro["order"].values():
            self.assertEqual({"D0", "D1", "D2"}, set(seq))     # each scenario runs all three
        # positional frequency balanced (each condition appears in each position 4 times)
        for pos in ro["positional_frequency"]:
            self.assertEqual({4}, set(pos.values()))


if __name__ == "__main__":
    unittest.main()
