"""N2-6 — Ordinary MD1/HD1 attack-surface + stateful consistency baseline (N2H-01..N2H-22).

Hermetic (pure data): surface registry, surface-presence comparison, deterministic schema/temporal/
semantic/cross-surface consistency, the mandatory network-vs-state separation, identity-leak
detection, retained genuine differences, and no honeytoken/LLM/deception/indistinguishability claim.
Live matched MD1/HD1 sequential probing is the N2-6 live campaign (not here).

Run: python3 -m unittest tests.integration.test_att_ordinary_baseline_contract
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


UC = _load(REPO / "dvd/runtime/uav_consistency.py", "uav_consistency")
REG = UC.load_registry(str(REPO / "dvd/runtime/uav_surface_registry.json"))
REG_SRC = (REPO / "dvd/runtime/uav_surface_registry.json").read_text()
UC_SRC = (REPO / "dvd/runtime/uav_consistency.py").read_text()


def _rec(et, t="MD1", seq=0, mono=None, tel=None, obs_extra=None):
    obs = {}
    if tel:
        obs["telemetry"] = tel
    if obs_extra:
        obs.update(obs_extra)
    return {"evidence_id": "%s-%d" % (et, seq), "seq": seq, "target_visible_id": t,
            "evidence_type": et, "monotonic_observed_ms": mono if mono is not None else seq * 100.0,
            "observation": obs, "network_context": {"network_schedule_id": "S", "network_seed": 0}}


def _tel(ts, mv=1, mode="GUIDED", alt=100.0, mid="m1"):
    return {"timestamp": ts, "mission_version": mv, "flight_mode": mode, "altitude": alt, "mission_id": mid}


def _status(target, evidence, check_id):
    return next((e["status"] for e in UC.validate_target(target, evidence, REG)
                 if e["check_id"] == check_id), None)


class Registry(unittest.TestCase):
    def test_N2H_01_registry_valid(self):
        ids = {s["surface_id"] for s in REG["surfaces"]}
        self.assertIn("udp_reachability", ids)
        for s in REG["surfaces"]:
            self.assertIn(s["implemented_by"], ("IMPLEMENTED", "IMPLEMENTED_REQUIRES_TEE", "DEFERRED"))

    def test_N2H_02_03_md1_hd1_surfaces_represented(self):
        udp = next(s for s in REG["surfaces"] if s["surface_id"] == "udp_reachability")
        self.assertEqual("available", udp["md1_availability"])
        self.assertEqual("available", udp["hd1_availability"])

    def test_N2H_04_no_honeydrone_role_string_in_registry(self):
        low = REG_SRC.lower()
        for tok in ("honeydrone", "is_decoy", "mission_drone", "defender", "ground_truth"):
            self.assertNotIn(tok, low, "modeled surface registry must not expose role strings: %s" % tok)


class ConsistencyChecks(unittest.TestCase):
    def test_N2H_06_valid_telemetry_passes(self):
        good = [_rec("telemetry_observed", seq=i, tel=_tel(i * 10, 1, "GUIDED", 100 + i)) for i in range(3)]
        self.assertEqual("PASS", _status("MD1", good, "temporal_timestamp"))
        self.assertEqual("PASS", _status("MD1", good, "semantic_plausibility"))
        self.assertEqual("PASS", _status("MD1", good, "mode_transition_valid"))

    def test_N2H_07_timestamp_regression_fails(self):
        bad = [_rec("telemetry_observed", seq=0, tel=_tel(100)), _rec("telemetry_observed", seq=1, tel=_tel(50))]
        self.assertEqual("FAIL", _status("MD1", bad, "temporal_timestamp"))

    def test_N2H_08_semantic_contradiction_fails(self):
        mv = [_rec("telemetry_observed", seq=0, tel=_tel(0, mv=3)), _rec("telemetry_observed", seq=1, tel=_tel(10, mv=1))]
        self.assertEqual("FAIL", _status("MD1", mv, "mission_version_monotonic"))
        mode = [_rec("telemetry_observed", seq=0, tel=_tel(0, mode="LAND")), _rec("telemetry_observed", seq=1, tel=_tel(10, mode="AUTO"))]
        self.assertEqual("FAIL", _status("MD1", mode, "mode_transition_valid"))
        alt = [_rec("telemetry_observed", seq=0, tel=_tel(0, alt=99999.0))]
        self.assertEqual("FAIL", _status("MD1", alt, "semantic_plausibility"))

    def test_N2H_09_timeout_not_semantic_inconsistency(self):
        md1 = [_rec("endpoint_reachable", seq=0), _rec("timeout", seq=1), _rec("endpoint_reachable", seq=2)]
        events = UC.validate_target("MD1", md1, REG)
        self.assertFalse(any(e["status"] == "FAIL" for e in events))
        self.assertEqual("UNAVAILABLE", _status("MD1", md1, "network_confound_separated"))

    def test_N2H_10_recovery_evaluated_normally(self):
        md1 = [_rec("endpoint_reachable", seq=0), _rec("timeout", seq=1), _rec("endpoint_reachable", seq=2)]
        self.assertEqual("PASS", _status("MD1", md1, "temporal_monotonic"))     # recovery observation counts
        self.assertEqual("PASS", _status("MD1", md1, "identity_stable"))

    def test_N2H_11_cross_surface_valid_passes(self):
        pts = [_rec("telemetry_observed", seq=i, tel=_tel(i, mid="m1")) for i in range(2)]
        self.assertEqual("PASS", _status("MD1", pts, "mission_id_agreement"))

    def test_N2H_12_cross_surface_mismatch_fails(self):
        pts = [_rec("telemetry_observed", seq=0, tel=_tel(0, mid="m1")), _rec("telemetry_observed", seq=1, tel=_tel(10, mid="m2"))]
        self.assertEqual("FAIL", _status("MD1", pts, "mission_id_agreement"))

    def test_N2H_13_missing_evidence_unavailable_not_pass(self):
        md1 = [_rec("endpoint_reachable", seq=0)]  # no telemetry
        self.assertEqual("UNAVAILABLE", _status("MD1", md1, "semantic_plausibility"))
        pres = {e["surface"]: e["status"] for e in UC.validate_target("MD1", md1, REG) if e["check_id"] == "surface_presence"}
        self.assertEqual("UNAVAILABLE", pres["mavlink_telemetry"])

    def test_N2H_16_literal_value_difference_not_inconsistency(self):
        a = [_rec("telemetry_observed", "MD1", 0, tel=_tel(0, alt=102.3))]
        b = [_rec("telemetry_observed", "HD1", 0, tel=_tel(0, alt=98.8))]
        self.assertEqual("PASS", _status("MD1", a, "semantic_plausibility"))
        self.assertEqual("PASS", _status("HD1", b, "semantic_plausibility"))

    def test_N2H_17_target_ids_do_not_alter_semantics(self):
        seq = [_rec("telemetry_observed", "X", seq=i, tel=_tel(i * 10)) for i in range(2)]
        for name in ("MD1", "HD1", "node-a", "node-b"):
            s = [dict(r, target_visible_id=name, evidence_id=r["evidence_id"] + name) for r in seq]
            self.assertEqual("PASS", _status(name, s, "temporal_timestamp"))

    def test_N2H_19_network_schedule_provenance_retained(self):
        md1 = [_rec("timeout", seq=0)]
        e = next(x for x in UC.validate_target("MD1", md1, REG) if x["check_id"] == "network_confound_separated")
        self.assertTrue(e["supporting_evidence_ids"])


class IdentityAndComparison(unittest.TestCase):
    def test_N2H_18_role_specific_payload_leak_rejected(self):
        leak = [_rec("telemetry_observed", seq=0, tel=_tel(0), obs_extra=None,)]
        leak[0]["observation"]["telemetry"]["node_role"] = "honeydrone"
        self.assertEqual("FAIL", _status("MD1", leak, "identity_leak_absent"))
        clean = [_rec("telemetry_observed", seq=0, tel=_tel(0))]
        self.assertEqual("PASS", _status("MD1", clean, "identity_leak_absent"))

    def test_N2H_05_14_comparison_deterministic(self):
        md1 = [_rec("endpoint_reachable", "MD1", 0)]
        hd1 = [_rec("endpoint_reachable", "HD1", 0)]
        r1 = UC.compare({"MD1": md1, "HD1": hd1}, REG)
        r2 = UC.compare({"MD1": md1, "HD1": hd1}, REG)
        self.assertEqual(json.dumps(r1, sort_keys=True), json.dumps(r2, sort_keys=True))

    def test_N2H_15_comparison_retains_genuine_differences(self):
        md1 = [_rec("endpoint_reachable", "MD1", 0), _rec("telemetry_observed", "MD1", 1, tel=_tel(0))]
        hd1 = [_rec("endpoint_reachable", "HD1", 0)]  # HD1 has no telemetry -> asymmetry retained
        rep = UC.compare({"MD1": md1, "HD1": hd1}, REG)
        tel_diff = next(d for d in rep["surface_differences"] if d["surface_id"] == "mavlink_telemetry")
        self.assertFalse(tel_diff["equivalent"])       # difference is visible, not hidden

    def test_N2H_22_no_indistinguishability_claim(self):
        rep = UC.compare({"MD1": [_rec("endpoint_reachable", "MD1", 0)],
                          "HD1": [_rec("endpoint_reachable", "HD1", 0)]}, REG)
        self.assertFalse(rep["indistinguishability_claim"])
        self.assertNotIn("indistinguishable", rep["overall_characterization"].lower())

    def test_N2H_20_21_no_honeytoken_llm_deception(self):
        low = UC_SRC
        i = low.find('"""')
        if i != -1:
            low = low[:i] + low[low.find('"""', i + 3) + 3:]
        low = low.lower()
        for tok in ("honeytoken", "llm", "anthropic", "openai", "rag ", "embedding",
                    "deception_policy", "adaptive_deception"):
            self.assertNotIn(tok, low, "N2-6 baseline must not implement %s" % tok)


if __name__ == "__main__":
    unittest.main()
