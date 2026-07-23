"""N2-16 — FANET Robustness Factor contract (N2F-01..N2F-55, hermetic subset).

Hermetic: the manifest freezes the 12 cells + the frozen N2-15 mechanisms/engine + the two pinned
network conditions; the 12-cell matrix + network adapter run with call_model=False (no Ollama here —
the real-model + real-pod matrices live in the runner). Verifies: 12-cell design, I0/I2 provenance +
hash-pinning, the fresh-OMNeT ATT->MD1 [15.5,16.0) result with no ATT->HD1 partition, I0/I2 sharing the
same proxy/transport path, mechanism/engine freeze vs N2-15, treatment assignment vs exposure, ITT
retention of unexposed episodes, and network->cognition/Honeydrone separation.

Run: python3 tests/integration/test_fanet_robustness_factor_contract.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import random
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


def _hf(p):
    return hashlib.sha256(json.dumps(json.loads((REPO / p).read_text()), sort_keys=True).encode()).hexdigest()[:16]


def _sh(p):
    return hashlib.sha256((REPO / p).read_bytes()).hexdigest()[:16]


R16 = _load("experiment/n2_16_fanet_robustness_factor.py", "n2_16_factorial")
PROXY, NC = R16.PROXY, R16.NC
MAN = R16.MAN
COND = json.loads((REPO / "experiment/n2_16_factorial_conditions.json").read_text())
NET_REG = R16.NET_REG
I2 = R16.SCHEDULE["I2"]
I0 = R16.SCHEDULE["I0"]


def _run(a, d, n):
    recs, exp = [], []
    cid, agg, eps = R16.run_cell(a, d, n, False, recs, exp, "T")   # call_model=False -> deterministic
    return cid, agg, eps, recs, exp


class ManifestAndDesign(unittest.TestCase):
    def test_N2F_01_manifest_valid(self):
        self.assertEqual("N2-16-FANET-ROBUSTNESS", MAN["experiment_id"])
        self.assertEqual("N2F", MAN["acceptance_namespace"])

    def test_N2F_02_exactly_12_cells(self):
        expect = ["%s_%s_%s" % (a, d, n) for a in ("A0", "A1") for d in ("H2", "H3", "H4") for n in ("I0", "I2")]
        self.assertEqual(sorted(expect), sorted(MAN["cells"]))
        self.assertEqual(12, len(COND["cells"]))

    def test_N2F_03_04_schedules_valid(self):
        sch = json.loads((REPO / "docs/schemas/fanet_impairment_schedule.schema.json").read_text())
        import jsonschema
        for n in ("I0", "I2"):
            jsonschema.validate(R16.SCHEDULE[n], sch)

    def test_N2F_05_schedule_hashes_pinned(self):
        for n in ("I0", "I2"):
            self.assertEqual(MAN["network_conditions"][n]["schedule_file_hash"], _sh(NET_REG[n]["schedule_path"]))

    def test_N2F_06_i2_provenance_complete(self):
        p = MAN["network_provenance"]
        for k in ("source_scenario", "source_seed", "omnetpp_version", "inet_version", "trajectory_hash",
                  "ini_hash", "ned_hash", "converter_hash", "gate_commit"):
            self.assertIn(k, p)
        self.assertEqual("6.0.3", p["omnetpp_version"]); self.assertEqual("4.5", p["inet_version"])


class NetworkTreatment(unittest.TestCase):
    def test_N2F_07_i2_affected_pair_is_att_md1(self):
        md1_down = [(r["timestamp_start"], r["timestamp_end"]) for r in I2["records"]
                    if r["src_node"] == "ATT" and r["dst_node"] == "MD1" and r["route_available"] is False]
        self.assertEqual([(15.5, 16.0)], md1_down)

    def test_N2F_08_no_fabricated_hd1_partition(self):
        hd1_down = [r for r in I2["records"] if r["src_node"] == "ATT" and r["dst_node"] == "HD1" and r["route_available"] is False]
        self.assertEqual([], hd1_down)

    def test_N2F_09_10_28_i0_i2_same_path_i0_passthrough(self):
        # both use PROXY.Schedule + decide; I0 (0 records) -> window None -> forward (pass-through)
        self.assertEqual(0, len(I0["records"]))
        s0 = PROXY.Schedule(I0)
        self.assertIsNone(s0.window_for(("ATT", "MD1"), 15.7))
        self.assertEqual(("forward", 0.0), PROXY.decide(None, random.Random(0)))

    def test_N2F_27_29_i2_drops_in_window_hd1_reachable(self):
        # injected clock: a request at t=15.7 on ATT:MD1 drops; ATT:HD1 stays reachable
        class Clk:
            def __init__(s, v): s.v, s.i = v, 0
            def __call__(s):
                x = s.v[min(s.i, len(s.v) - 1)]; s.i += 1; return x
        c = NC.NetworkCondition("I2", I2, PROXY, clock=Clk([0.0, 15.7]))
        c.start()
        self.assertEqual("drop", c.decide("MD1")["proxy_action"])
        ch = NC.NetworkCondition("I2", I2, PROXY, clock=Clk([0.0, 15.7]))
        ch.start()
        self.assertEqual("forward", ch.decide("HD1")["proxy_action"])


class FreezeVsN2_15(unittest.TestCase):
    def test_N2F_11_common_engine_reused_byte_identical(self):
        self.assertEqual(MAN["frozen_n2_15"]["engine_source_hash"], _sh("experiment/common/factorial_episode.py"))

    def test_N2F_12_13_14_mechanisms_frozen(self):
        self.assertEqual(MAN["frozen_A0"]["decision_policy_hash"], _hf("attacker/decision_policy.json"))
        self.assertEqual(MAN["frozen_A1"]["llm_policy_hash"], _hf("attacker/attacker_llm_policy.json"))
        self.assertEqual(MAN["frozen_H3"]["retrieval_policy_hash"], _hf("dvd/runtime/defender_retrieval_policy.json"))
        self.assertEqual(MAN["frozen_H4"]["llm_policy_hash"], _hf("dvd/runtime/defender_llm_policy.json"))

    def test_N2F_50_provenance_matches_pre_n2_16(self):
        # the frozen I2 is route-semantically identical to the PRE-N2-16 gate result
        core = sorted((r["src_node"], r["dst_node"], r["timestamp_start"], r["timestamp_end"],
                       r["route_available"], r["loss_probability"]) for r in I2["records"])
        h = hashlib.sha256(json.dumps(core).encode()).hexdigest()[:16]
        self.assertEqual("50b866f613c05e3b", h)   # == historical A4_I2 on ATT pairs (gate-verified)


class AssignmentAndExposure(unittest.TestCase):
    def test_N2F_18_19_assignment_and_exposure_recorded(self):
        _, _, eps, recs, exp = _run("A0", "H3", "I2")
        self.assertTrue(all(r["network_condition"] == "I2" for r in recs))
        self.assertTrue(all("attacker_exposed_to_treatment" in r for r in recs))
        self.assertTrue(all("attacker_exposed" in e for e in exp))

    def test_N2F_20_itt_retains_unexposed_i2(self):
        # A0 targets HD1 only -> no ATT->MD1 traffic -> exposure false, but episodes are retained
        _, agg, eps, _, exp = _run("A0", "H3", "I2")
        self.assertEqual(3, len(eps))
        self.assertTrue(all(not e["attacker_exposed"] for e in exp))   # orthogonal path (VALID-BUT-INDIRECT)

    def test_N2F_21_22_i0_no_drops_no_treatment(self):
        _, _, _, recs, exp = _run("A0", "H3", "I0")
        self.assertTrue(all(e["affected_pair_drops"] == 0 for e in exp))
        self.assertTrue(all(r["proxy_action"] in ("forward", None) for r in recs))


class Separation(unittest.TestCase):
    def test_N2F_25_timeout_alone_no_honeydrone_mutation(self):
        HS = R16.R.HS
        ctrl = HS.HoneydroneController(HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json")))
        r = ctrl.observe("r", "e", "HD1", {"action_type": "read_artifact", "action_id": "a", "request_id": "a",
                                           "processed": False, "artifact_id": "HT-MISSION-ACCESS-001"})
        self.assertIsNone(r)
        self.assertIsNone(ctrl.snapshot("r", "e", "HD1"))

    def test_N2F_09b_network_adapter_no_cognition_import(self):
        src = (REPO / "experiment/common/network_condition.py").read_text()
        for tok in ("belief_state", "decision_state", "honeydrone_state", "defender_effect"):
            self.assertNotIn(tok, src)

    def test_N2F_44_45_46_raw_effective_and_correlation(self):
        _, _, _, recs, _ = _run("A1", "H4", "I2")
        for r in recs:
            for k in ("llm_proposed_action_type", "effective_action_type", "defender_raw_proposed_rule_id",
                      "defender_effective_rule_id", "cell_id", "run_id", "episode_id", "action_id"):
                self.assertIn(k, r)


class HermeticMatrix(unittest.TestCase):
    def test_N2F_30_hermetic_12_cell_matrix(self):
        cids = set()
        for a in ("A0", "A1"):
            for d in ("H2", "H3", "H4"):
                for n in ("I0", "I2"):
                    cid, agg, eps, recs, exp = _run(a, d, n)
                    cids.add(cid)
                    self.assertTrue(all(r["all_via_executor"] for r in recs))
                    self.assertEqual(3, len(eps))
        self.assertEqual(12, len(cids))

    def test_N2F_43_exposure_table_and_schema(self):
        import jsonschema
        sch = json.loads((REPO / "docs/schemas/fanet_factorial_interaction_record.schema.json").read_text())
        _, _, _, recs, exp = _run("A1", "H3", "I2")
        for r in recs:
            jsonschema.validate(r, sch)
        for e in exp:
            for k in ("cell_id", "episode_id", "network", "attacker_exposed", "affected_pair_requests"):
                self.assertIn(k, e)


class Files(unittest.TestCase):
    def test_N2F_files_parse(self):
        for f in ("experiment/n2_16_fanet_robustness_manifest.json", "experiment/n2_16_factorial_conditions.json",
                  "experiment/n2_16_network_conditions.json", "experiment/network_conditions/n2_16_I0_clean.json",
                  "experiment/network_conditions/n2_16_I2_m1_att_md1.json",
                  "docs/schemas/fanet_network_condition.schema.json",
                  "docs/schemas/fanet_factorial_interaction_record.schema.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
