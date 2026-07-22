"""N2-4 — Evidence-Conditioned Belief State contract (N2B-01..N2B-20, N2B-24/25).

Hermetic (pure data): bounded scores, evidence-only derivation, ground-truth exclusion, the
mandatory separation of network failure from deception, per-target independence, deterministic
rebuild, explanation provenance, and the absence of any target-selection/planning/LLM/RAG/deception.
Live sanity + impairment false-positive tests are the N2-4 live campaign (not here).

Run: python3 -m unittest tests.integration.test_att_belief_state_contract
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


BS = _load(REPO / "attacker/belief_state.py", "belief_state")
POLICY = BS.load_policy(str(REPO / "attacker/belief_policy.json"))
STATE_SCHEMA = json.loads((REPO / "docs/schemas/att_belief_state.schema.json").read_text())
BS_SRC = (REPO / "attacker/belief_state.py").read_text()
try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None

_S = [0]


def _rec(et, target="MD1", eid=None, inconsistency=None):
    _S[0] += 1
    return {"evidence_id": eid or ("%s-%d" % (et, _S[0])), "seq": _S[0],
            "target_visible_id": target, "evidence_type": et,
            "observation": ({"inconsistency": inconsistency} if inconsistency else {})}


def _build(records, prov=None):
    return BS.build_belief_state(records, POLICY, prov or {"run_id": "R", "episode_id": "E"})


class SchemaAndBounds(unittest.TestCase):
    def test_N2B_01_schema_valid(self):
        st = _build([_rec("telemetry_observed"), _rec("timeout")])
        if jsonschema:
            jsonschema.validate(st, STATE_SCHEMA)

    def test_N2B_02_score_bounds(self):
        st = _build([_rec("telemetry_observed") for _ in range(50)] + [_rec("timeout") for _ in range(50)])
        m = st["per_target"]["MD1"]
        for k in ("node_type_belief_score", "target_value_score", "deception_suspicion_score"):
            self.assertGreaterEqual(m[k], 0.0)
            self.assertLessEqual(m[k], 1.0)

    def test_N2B_03_baseline_neutral_deterministic(self):
        st = _build([])
        self.assertEqual({}, st["per_target"])           # no target evidence -> no target state
        # a lone discovery leaves scores at policy baseline
        st2 = _build([_rec("node_observed")])
        m = st2["per_target"]["MD1"]
        self.assertEqual(POLICY["baseline_scores"]["node_type_belief"], m["node_type_belief_score"])
        self.assertEqual(POLICY["baseline_scores"]["deception_suspicion"], m["deception_suspicion_score"])

    def test_N2B_19_policy_version_hash_recorded(self):
        st = _build([_rec("telemetry_observed")])
        self.assertEqual(POLICY["policy_version"], st["update_policy_version"])
        self.assertTrue(st["policy_hash"])
        self.assertTrue(st["evidence_history_hash"])


class EvidenceOnlyAndGroundTruth(unittest.TestCase):
    def test_N2B_05_ground_truth_rejected(self):
        with self.assertRaises(ValueError):
            _build([{**_rec("telemetry_observed"), "is_honeydrone": True}])
        with self.assertRaises(ValueError):
            r = _rec("telemetry_observed"); r["observation"] = {"node_type": "mission_drone"}
            _build([r])

    def test_N2B_06_same_evidence_same_belief(self):
        recs = [_rec("endpoint_reachable"), _rec("telemetry_observed"), _rec("timeout")]
        self.assertEqual(json.dumps(_build(recs), sort_keys=True), json.dumps(_build(recs), sort_keys=True))

    def test_N2B_20_rebuild_deterministic(self):
        recs = [_rec("telemetry_observed"), _rec("timeout"), _rec("endpoint_reachable")]
        s1 = BS.build_belief_state(recs, POLICY, {"run_id": "R", "episode_id": "E"})
        s2 = BS.build_belief_state(list(recs), POLICY, {"run_id": "R", "episode_id": "E"})
        self.assertEqual(json.dumps(s1, sort_keys=True), json.dumps(s2, sort_keys=True))


class Contributions(unittest.TestCase):
    def test_N2B_07_telemetry_contributes(self):
        st = _build([_rec("telemetry_observed")])
        m = st["per_target"]["MD1"]
        self.assertGreater(m["node_type_belief_score"], POLICY["baseline_scores"]["node_type_belief"])
        self.assertGreater(m["target_value_score"], 0.0)

    def test_N2B_08_timeout_zero_role_evidence(self):
        base = POLICY["baseline_scores"]["node_type_belief"]
        st = _build([_rec("timeout"), _rec("timeout"), _rec("network_unavailable")])
        self.assertEqual(base, st["per_target"]["MD1"]["node_type_belief_score"])

    def test_N2B_09_timeout_no_false_suspicion(self):
        base = POLICY["baseline_scores"]["deception_suspicion"]
        st = _build([_rec("timeout") for _ in range(20)])
        self.assertEqual(base, st["per_target"]["MD1"]["deception_suspicion_score"])
        # provenance still records the network-failure evidence
        self.assertTrue(st["per_target"]["MD1"]["evidence_support"]["network_failure_evidence_ids"])

    def test_N2B_10_recovery_preserves_timeout_provenance(self):
        st = _build([_rec("endpoint_reachable"), _rec("timeout"), _rec("endpoint_reachable")])
        self.assertTrue(st["per_target"]["MD1"]["evidence_support"]["network_failure_evidence_ids"])

    def test_N2B_11_per_target_independence(self):
        st = _build([_rec("telemetry_observed", "MD1"), _rec("endpoint_reachable", "HD1")])
        self.assertGreater(st["per_target"]["MD1"]["target_value_score"], 0.0)
        self.assertEqual(0.0, st["per_target"]["HD1"]["target_value_score"])

    def test_N2B_12_duplicate_not_double_counted(self):
        r = _rec("telemetry_observed", eid="fixed")
        one = _build([r])["per_target"]["MD1"]["node_type_belief_score"]
        two = _build([r, dict(r)])["per_target"]["MD1"]["node_type_belief_score"]  # same evidence_id
        self.assertEqual(one, two)

    def test_N2B_13_unsupported_evidence_zero_contribution(self):
        base = POLICY["baseline_scores"]["node_type_belief"]
        st = _build([_rec("service_fingerprint")])   # not in node_type weights -> zero contribution
        self.assertEqual(base, st["per_target"]["MD1"]["node_type_belief_score"])


class ScoreSeparation(unittest.TestCase):
    def test_N2B_14_node_type_distinct_from_value(self):
        st = _build([_rec("endpoint_reachable")])   # raises node_type slightly, value stays 0
        m = st["per_target"]["MD1"]
        self.assertNotEqual(m["node_type_belief_score"], m["target_value_score"])

    def test_N2B_15_suspicion_not_one_minus_belief(self):
        st = _build([_rec("telemetry_observed")])
        m = st["per_target"]["MD1"]
        self.assertNotAlmostEqual(m["deception_suspicion_score"], 1 - m["node_type_belief_score"], places=3)

    def test_N2B_16_synthetic_contradiction_raises_suspicion(self):
        base = POLICY["baseline_scores"]["deception_suspicion"]
        # SYNTHETIC belief-policy test fixture (never emitted by the live ordinary runtime)
        st = _build([_rec("telemetry_observed", inconsistency="semantic")])
        self.assertGreater(st["per_target"]["MD1"]["deception_suspicion_score"], base)

    def test_N2B_17_synthetic_fixture_is_not_live(self):
        # the inconsistency marker only exists in test fixtures; the live extractor reads it from
        # observation payloads the current runtime never produces -> ordinary evidence keeps baseline
        st = _build([_rec("telemetry_observed"), _rec("endpoint_reachable"), _rec("timeout")])
        self.assertEqual(POLICY["baseline_scores"]["deception_suspicion"],
                         st["per_target"]["MD1"]["deception_suspicion_score"])


class ExplanationAndBoundaries(unittest.TestCase):
    def test_N2B_18_explanation_references_evidence_ids(self):
        st = _build([_rec("telemetry_observed", eid="ev-1")])
        expl = BS.get_belief_explanation(st, "MD1")
        self.assertTrue(any("ev-1" in c["evidence_ids"] for c in expl.values()))

    def test_read_api_bounded(self):
        st = _build([_rec("telemetry_observed", "MD1"), _rec("endpoint_reachable", "HD1")])
        self.assertIsNotNone(BS.get_target_belief(st, "MD1"))
        self.assertEqual({"MD1", "HD1"}, set(BS.get_all_target_beliefs(st)))

    def test_N2B_24_no_target_selection_or_planning(self):
        low = BS_SRC.lower()
        i = low.find('"""')
        if i != -1:
            low = low[:i] + low[low.find('"""', i + 3) + 3:]
        for tok in ("select_target", "next_action", "switch_target", "rank_target",
                    "plan_revision", "choose", "execute"):
            self.assertNotIn(tok, low, "N2-4 must not select/execute/plan: %s" % tok)

    def test_N2B_25_no_llm_rag_honeytoken_deception(self):
        low = BS_SRC
        i = low.find('"""')
        if i != -1:
            low = low[:i] + low[low.find('"""', i + 3) + 3:]
        low = low.lower()
        for tok in ("llm", "anthropic", "openai", "rag ", "embedding", "honeytoken", "posterior",
                    "bayes"):
            self.assertNotIn(tok, low, "N2-4 must not implement %s" % tok)


if __name__ == "__main__":
    unittest.main()
