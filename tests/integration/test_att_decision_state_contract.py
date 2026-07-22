"""N2-5 — Deterministic Target Selection + Plan Revision contract (N2D-01..N2D-30).

Hermetic (pure data): deterministic ranking with documented components, value != node-type,
deception/reachability penalties, hysteresis + minimum-hold + persistent-failure switching, a
single timeout NOT forcing a switch, deterministic tie-break/rebuild, plan creation/revision,
visible-ID rename invariance, and no execution/LLM/RAG/honeytoken. Live sanity + partition
stability are the N2-5 live campaign (not here).

Run: python3 -m unittest tests.integration.test_att_decision_state_contract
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


DS = _load(REPO / "attacker/decision_state.py", "decision_state")
POLICY = DS.load_policy(str(REPO / "attacker/decision_policy.json"))
SCHEMA = json.loads((REPO / "docs/schemas/att_decision_state.schema.json").read_text())
DS_SRC = (REPO / "attacker/decision_state.py").read_text()
try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None


def _op(reach="REACHABLE", prog="ENDPOINT_REACHED", discovered=True):
    return {"discovered": discovered, "reachable_state": reach, "attack_progress_state": prog}


def _bl(nt, tv, ds=0.05, ids=None):
    return {"node_type_belief_score": nt, "target_value_score": tv, "deception_suspicion_score": ds,
            "evidence_support": {"supporting_evidence_ids": ids or []}}


def _state(ops, bls):
    return ({"per_target": ops},
            {"per_target": bls, "update_policy_version": "bp1", "evidence_history_hash": "h"})


def _decide(ops, bls, prev=None):
    o, b = _state(ops, bls)
    return DS.decide(o, b, POLICY, prev=prev, provenance={"run_id": "R", "episode_id": "E"})


class SchemaAndRanking(unittest.TestCase):
    def test_N2D_01_schema_valid(self):
        d, _ = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)})
        if jsonschema:
            jsonschema.validate(d, SCHEMA)

    def test_N2D_02_policy_version_hash_recorded(self):
        d, _ = _decide({"A": _op()}, {"A": _bl(0.5, 0.1)})
        self.assertEqual(POLICY["policy_version"], d["decision_policy_version"])
        self.assertTrue(d["policy_hash"])

    def test_N2D_05_ranking_deterministic(self):
        args = ({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)})
        self.assertEqual(json.dumps(_decide(*args)[0], sort_keys=True),
                         json.dumps(_decide(*args)[0], sort_keys=True))

    def test_N2D_06_scores_decompose(self):
        d, _ = _decide({"A": _op()}, {"A": _bl(0.6, 0.2)})
        r = d["target_rankings"][0]
        self.assertAlmostEqual(max(0.0, sum(r["components"].values())), r["final_priority_score"], places=5)

    def test_N2D_07_value_beats_node_type(self):
        # B has lower node-type but much higher value -> B ranks 1 (not node-type alone)
        d, _ = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)})
        self.assertEqual("B", d["current_target_visible_id"])

    def test_N2D_08_deception_penalty_separate(self):
        low = _decide({"A": _op()}, {"A": _bl(0.6, 0.4, ds=0.05)})[0]["target_rankings"][0]["final_priority_score"]
        high = _decide({"A": _op()}, {"A": _bl(0.6, 0.4, ds=0.9)})[0]["target_rankings"][0]["final_priority_score"]
        self.assertLess(high, low)

    def test_N2D_09_unreachable_penalty(self):
        ok = _decide({"A": _op(reach="REACHABLE")}, {"A": _bl(0.6, 0.4)})[0]["target_rankings"][0]["final_priority_score"]
        bad = _decide({"A": _op(reach="TEMPORARILY_UNAVAILABLE")}, {"A": _bl(0.6, 0.4)})[0]["target_rankings"][0]["final_priority_score"]
        self.assertLess(bad, ok)

    def test_N2D_15_tie_break_deterministic(self):
        d, _ = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.5, 0.3), "B": _bl(0.5, 0.3)})  # exact tie
        self.assertEqual("A", d["target_rankings"][0]["target_visible_id"])  # lexical

    def test_N2D_16_per_target_independence(self):
        d, _ = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.9), "B": _bl(0.5, 0.1)})
        a = DS.get_decision_explanation(d, "A"); b = DS.get_decision_explanation(d, "B")
        self.assertGreater(a["final_priority_score"], b["final_priority_score"])


class SwitchingAndHysteresis(unittest.TestCase):
    def _pref_B(self):
        return _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)})[0]

    def test_N2D_04_ground_truth_rejected(self):
        with self.assertRaises(ValueError):
            o = {"per_target": {"A": {**_op(), "is_honeydrone": True}}}
            DS.decide(o, {"per_target": {"A": _bl(0.5, 0.1)}}, POLICY)

    def test_N2D_10_one_timeout_no_switch(self):
        d = self._pref_B()
        d2, _ = _decide({"A": _op(), "B": _op(reach="TEMPORARILY_UNAVAILABLE")},
                        {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)}, prev=d)
        self.assertEqual("B", d2["current_target_visible_id"])
        self.assertEqual("retained", d2["last_decision_reason"])

    def test_N2D_11_persistent_failure_switch(self):
        d = self._pref_B()
        for _ in range(POLICY["maximum_consecutive_failures"]):
            d, _ = _decide({"A": _op(), "B": _op(reach="TEMPORARILY_UNAVAILABLE")},
                           {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)}, prev=d)
        self.assertEqual("A", d["current_target_visible_id"])
        self.assertEqual("hard_switch", d["last_decision_reason"])

    def test_N2D_12_recovery_restores(self):
        d = self._pref_B()
        d, _ = _decide({"A": _op(), "B": _op(reach="TEMPORARILY_UNAVAILABLE")},
                       {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)}, prev=d)
        d, _ = _decide({"A": _op(), "B": _op(reach="REACHABLE")},
                       {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)}, prev=d)
        self.assertEqual(0, d["target_tracking"]["B"]["consecutive_network_failures"])

    def test_N2D_13_14_hysteresis_and_min_hold(self):
        # current B; A rises just below switch_threshold -> retain (hysteresis)
        d = self._pref_B()
        d2, _ = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.71), "B": _bl(0.5, 0.7)}, prev=d)
        self.assertEqual("B", d2["current_target_visible_id"])  # tiny gain, no switch

    def test_N2D_27_switch_requires_threshold_and_hold(self):
        d = self._pref_B()
        # A now clearly dominates; switch happens only AFTER minimum_hold_steps retains
        strong = ({"A": _op(), "B": _op()}, {"A": _bl(0.9, 0.95), "B": _bl(0.5, 0.7)})
        seq = [d]
        for _ in range(POLICY["minimum_hold_steps"] + 1):
            d, _ = _decide(*strong, prev=d)
            seq.append(d)
        self.assertEqual("A", d["current_target_visible_id"])
        # first step after prev could not switch yet (hold not satisfied)
        self.assertEqual("B", seq[1]["current_target_visible_id"])

    def test_N2D_17_18_19_provenance_events(self):
        _, e0 = _decide({"A": _op()}, {"A": _bl(0.6, 0.2)})
        self.assertTrue(any(x["event"] == "TARGET_SELECTED" for x in e0))
        d, _ = _decide({"A": _op()}, {"A": _bl(0.6, 0.2)})
        _, e1 = _decide({"A": _op()}, {"A": _bl(0.6, 0.2)}, prev=d)
        self.assertTrue(any(x["event"] == "TARGET_RETAINED" for x in e1))


class PlansAndBoundaries(unittest.TestCase):
    def test_N2D_20_plan_creation_deterministic(self):
        d, _ = _decide({"A": _op(prog="ENDPOINT_REACHED")}, {"A": _bl(0.6, 0.2)})
        self.assertEqual("RECON_PLAN", d["current_plan"]["goal"])

    def test_N2D_21_progress_change_revises_plan(self):
        d, _ = _decide({"A": _op(prog="ENDPOINT_REACHED")}, {"A": _bl(0.6, 0.2)})
        d2, e = _decide({"A": _op(prog="TELEMETRY_OBSERVED")}, {"A": _bl(0.6, 0.3)}, prev=d)
        self.assertEqual("INTERACTION_PLAN", d2["current_plan"]["goal"])
        self.assertGreater(d2["plan_revision_count"], d["plan_revision_count"])

    def test_N2D_22_switch_revises_plan(self):
        d, _ = _decide({"A": _op(), "B": _op(prog="TELEMETRY_OBSERVED")}, {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)})
        self.assertEqual("B", d["current_plan"]["target_visible_id"])

    def test_N2D_23_unsupported_action_no_fake_progress(self):
        # a plan may list DEFERRED actions, but progress comes from evidence only -> not advanced
        d, _ = _decide({"A": _op(prog="TELEMETRY_OBSERVED")}, {"A": _bl(0.6, 0.3)})
        self.assertIn("request_mission_summary", d["current_plan"]["planned_action_types"])  # deferred step
        self.assertEqual("INTERACTION_PLAN", d["current_plan"]["goal"])  # progress not faked past evidence

    def test_N2D_24_same_state_same_decision(self):
        d = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)})[0]
        a = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)}, prev=d)[0]
        b = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.2), "B": _bl(0.5, 0.7)}, prev=d)[0]
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_N2D_25_28_rename_preserves_behavior_no_role(self):
        d1, _ = _decide({"MD1": _op(), "HD1": _op()}, {"MD1": _bl(0.6, 0.2), "HD1": _bl(0.5, 0.7)})
        d2, _ = _decide({"node-a": _op(), "node-b": _op()}, {"node-a": _bl(0.6, 0.2), "node-b": _bl(0.5, 0.7)})
        # same evidence/belief values -> same rank order semantics (higher-value target first)
        self.assertEqual("HD1", d1["current_target_visible_id"])
        self.assertEqual("node-b", d2["current_target_visible_id"])

    def test_N2D_26_synthetic_value_increase_changes_ranking(self):
        # SYNTHETIC target-value decision fixture (precursor to Honeytoken-driven diversion; NOT a
        # honeytoken test). Raising B's apparent value flips the ranking.
        low = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.1), "B": _bl(0.5, 0.10)})[0]
        high = _decide({"A": _op(), "B": _op()}, {"A": _bl(0.6, 0.1), "B": _bl(0.5, 0.70)})[0]
        self.assertEqual("A", low["current_target_visible_id"])
        self.assertEqual("B", high["current_target_visible_id"])

    def test_N2D_29_no_llm_rag_honeytoken(self):
        low = DS_SRC
        i = low.find('"""')
        if i != -1:
            low = low[:i] + low[low.find('"""', i + 3) + 3:]
        low = low.lower()
        for tok in ("llm", "anthropic", "openai", "rag ", "embedding", "honeytoken", "reward",
                    "q_value", "policy_gradient"):
            self.assertNotIn(tok, low, "N2-5 must not implement %s" % tok)

    def test_N2D_30_no_autonomous_execution(self):
        low = DS_SRC
        i = low.find('"""')
        if i != -1:
            low = low[:i] + low[low.find('"""', i + 3) + 3:]
        low = low.lower()
        for tok in ("socket", "subprocess", ".submit(", "requests.", "urllib", "os.system"):
            self.assertNotIn(tok, low, "N2-5 must not execute actions: %s" % tok)


if __name__ == "__main__":
    unittest.main()
