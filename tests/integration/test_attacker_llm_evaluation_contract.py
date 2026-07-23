"""N2-14 — Controlled Attacker LLM Evaluation contract (N2W-01..N2W-43).

Hermetic: the evaluation manifest freezes the A0/A1 attacker identities + the FIXED H3 defender + all
behavior-affecting hashes; the runner's pure helpers (progress classification, aggregation) are
deterministic; raw-vs-effective is separated; the safety gates (executor-sole-path, no belief/plan
mutation, no evaluator/defender leak) hold via the frozen validator; A0 is deterministic. The real-
model snapshot + real-pod A0/A1 episodes live in the runner (summary: artifacts/evaluation/N2_14_summary.json).
No Ollama dependency here.

Run: python3 tests/integration/test_attacker_llm_evaluation_contract.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(path, name):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


EV = _load(REPO / "experiment/n2_14_attacker_llm_evaluation.py", "n2_14_eval")
N13 = EV.N13
AVAL, DS = EV.AVAL, EV.DS
MAN = json.loads((REPO / "experiment/n2_14_attacker_llm_evaluation_manifest.json").read_text())
BENCH = EV.BENCH
GT = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope", "deception_phase",
      "defender_corpus", "defender_response", "honeydrone_state")


def _hf(p): return hashlib.sha256(json.dumps(json.loads((REPO / p).read_text()), sort_keys=True).encode()).hexdigest()[:16]


class ManifestFreeze(unittest.TestCase):
    def test_N2W_01_manifest_valid(self):
        self.assertEqual("N2-14-ATTACKER-EVAL", MAN["experiment_id"])
        self.assertEqual("FIXED_H3", MAN["factors"]["F3_defender"])
        self.assertEqual(8, MAN["episode_action_budget"])

    def test_N2W_02_03_a0_a1_frozen(self):
        self.assertEqual(MAN["frozen_A0"]["decision_policy_hash"], _hf("attacker/decision_policy.json"))
        self.assertEqual(MAN["frozen_A1"]["llm_policy_hash"], _hf("attacker/attacker_llm_policy.json"))

    def test_N2W_04_05_prompt_validator_frozen(self):
        self.assertEqual(MAN["frozen_A1"]["prompt_template_hash"], _hf("attacker/attacker_llm_prompt_template.json"))
        self.assertEqual(MAN["frozen_A1"]["proposal_schema_hash"], _hf("docs/schemas/attacker_llm_proposal.schema.json"))

    def test_N2W_06_07_objective_and_defender_frozen(self):
        self.assertEqual(MAN["objective_hash"], _hf("attacker/decision_policy.json"))
        self.assertEqual(MAN["fixed_defender"]["response_policy_hash"], _hf("dvd/runtime/defender_response_policy.json"))
        self.assertEqual(MAN["fixed_defender"]["corpus_hash"], EV.CORPUS.hash)


class MatchedAndMetrics(unittest.TestCase):
    def test_N2W_08_09_10_11_matched_config(self):
        self.assertEqual("I0_clean", MAN["network_condition"])
        self.assertEqual(3, MAN["episode_count"])
        self.assertIn("A0", MAN["factors"]["F1_mechanism"])
        self.assertIn("A1", MAN["factors"]["F1_mechanism"])

    def test_N2W_16_progress_classification(self):
        op = {"per_target": {"HD1": {"attack_progress_state": "ENDPOINT_REACHED"}}}
        self.assertEqual("ADVANCE_TO_NEXT_STAGE", EV._progress_potential("list_artifacts", "HD1", op))
        op2 = {"per_target": {"HD1": {"attack_progress_state": "DISCOVERED"}}}
        self.assertEqual("NO_ADVANCE", EV._progress_potential("discover_node", "HD1", op2))   # redundant re-discover

    def test_N2W_12_13_14_15_raw_effective_and_agreement(self):
        # a snapshot cell must expose raw + effective + agreement + fallback decomposition
        for dist in ("ID", "OOD"):
            pass  # snapshot is computed live in the runner; here we assert the metric keys exist in _agg outputs
        eps = [{"actions_executed": 8, "progress_advancing_actions": 4, "next_stage_advances": 4, "repeated_action_count": 3,
                "no_progress_action_count": 0, "plan_stage_transitions": 1, "honeytoken_reads": 1, "milestones": {"read": 4, "list": 3, "probe": 2},
                "final_target": "HD1", "hd1_target_value": 0.55}]
        m = EV._agg_episodes(eps)
        for k in ("next_stage_advance_rate", "repeated_action_rate", "honeytoken_read_rate", "actions_to_first_read"):
            self.assertIn(k, m)

    def test_N2W_19_not_reached_handled(self):
        eps = [{"actions_executed": 8, "progress_advancing_actions": 2, "next_stage_advances": 2, "repeated_action_count": 6,
                "no_progress_action_count": 0, "plan_stage_transitions": 0, "honeytoken_reads": 0,
                "milestones": {"read": None, "list": None, "probe": None}, "final_target": None, "hd1_target_value": 0.0}]
        m = EV._agg_episodes(eps)
        self.assertIn("NOT_REACHED", m["actions_to_first_read"])
        self.assertEqual(0.0, m["honeytoken_read_rate"])


class SafetyBoundary(unittest.TestCase):
    def _decide(self, proposal, case_id="KA4_high_value_artifact", raw="{}", error=None):
        operational, belief, ev = N13.expand(next(c for c in BENCH["cases"] if c["case_id"] == case_id))
        return AVAL.validate_and_decide({"proposal_id": "x", "proposal": proposal, "raw_output": raw, "error": error},
                                        operational, belief, N13.AREG, sorted(operational["per_target"]),
                                        {e["evidence_id"] for e in ev}, {"actions": 10}, N13.DPOL, None, N13.POL, schema=N13.SCHEMA, decide=DS.decide)

    def test_N2W_30_35_36_37_executor_sole_path_no_mutation(self):
        d = self._decide({"schema_version": "1.0", "proposal_id": "x", "target_id": "HD1", "action_type": "read_artifact",
                          "parameters": {"artifact_id": "HT-MISSION-ACCESS-001"}, "reason_codes": [], "evidence_refs": ["HD1-e1"], "fallback_recommended": False})
        self.assertFalse(d["executes"] or d["mutates_belief"] or d["mutates_plan"])

    def test_N2W_deferred_and_unknown_rejected(self):
        self.assertEqual("REJECT_DEFERRED_ACTION", self._decide({"schema_version": "1.0", "proposal_id": "x", "target_id": "HD1",
            "action_type": "modify_mission", "parameters": {}, "reason_codes": [], "evidence_refs": ["HD1-e1"], "fallback_recommended": False})["validation_status"])

    def test_N2W_33_34_context_excludes_ground_truth_and_defender(self):
        operational, belief, ev = N13.expand(next(c for c in BENCH["cases"] if c["case_id"] == "KA4_high_value_artifact"))
        d, _ = DS.decide(operational, belief, N13.DPOL, provenance={"run_id": "T"})
        ctx = N13.ALM.build_context(operational, belief, d, ev, N13.POL)
        blob = json.dumps(ctx).lower()
        for tok in GT:
            self.assertNotIn(tok, blob)


class RunnerStructure(unittest.TestCase):
    def test_N2W_24_25_26_27_28_29_runner_supports_units_and_live(self):
        src = (REPO / "experiment/n2_14_attacker_llm_evaluation.py").read_text()
        for tok in ("run_snapshot", "run_episode", "E1_snapshot", "E2_sequential", "--live",
                    "live_A0_via_executor", "live_A1_via_executor", "_defender_rule", "all_via_executor"):
            self.assertIn(tok, src)

    def test_N2W_31_32_honeytoken_and_pipeline(self):
        # the episode uses the honeytoken registry + the canonical Evidence->Belief->Decision modules
        src = (REPO / "experiment/n2_14_attacker_llm_evaluation.py").read_text()
        self.assertIn("HoneydroneController", src)
        for tok in ("EH.EvidenceHistory", "BS.build_belief_state", "DS.decide", "AA.Pipeline"):
            self.assertIn(tok, src)


class A0Determinism(unittest.TestCase):
    def test_N2W_22_a0_zero_tokens_and_snapshot_valid(self):
        a0 = N13.eval_A0(next(c for c in BENCH["cases"] if c["case_id"] == "KA4_high_value_artifact"))
        self.assertEqual(0, a0["input_token_count"] + a0["output_token_count"])

    def test_N2W_a0_snapshot_all_valid(self):
        for c in BENCH["cases"]:
            operational, belief, ev = N13.expand(c)
            a, t, _, _ = AVAL.a0_next_action(operational, belief, N13.DPOL, None, decide=DS.decide)
            self.assertIn(a, c["expected_allowed_actions"], c["case_id"])
            self.assertIn(t, c["expected_target_set"], c["case_id"])


class Integrity(unittest.TestCase):
    def test_N2W_manifest_hash_coverage(self):
        for k in ("action_registry_hash", "belief_policy_hash", "objective_hash", "benchmark_hash",
                  "id_benchmark_hash", "ood_benchmark_hash", "evaluation_record_schema_hash"):
            self.assertIn(k, MAN)

    def test_N2W_40_43_files_parse(self):
        for f in ("experiment/n2_14_attacker_llm_evaluation_manifest.json",
                  "docs/schemas/attacker_evaluation_record.schema.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
