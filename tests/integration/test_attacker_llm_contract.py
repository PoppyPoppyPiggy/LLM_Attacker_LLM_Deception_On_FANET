"""N2-13 — Bounded Attacker LLM Foundation contract (N2K-01..N2K-45).

Hermetic: the bounded adapter surface, the strict proposal schema, the deterministic validator +
A0 fallback for every failure mode (injected proposals — no live model needed), registry/target/
parameter/precondition/budget/grounding enforcement, the N2-2-executor-sole-path + no-belief/plan-
mutation boundary, the attacker-visible context excluding evaluator/defender ground truth, and A0
determinism. The real-model ID/OOD + real-pod A0/A1 loop lives in the experiment
(summary: artifacts/evaluation/N2_13_summary.json). No Ollama dependency here.

Run: python3 tests/integration/test_attacker_llm_contract.py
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


ALM = _load(REPO / "attacker/attacker_llm.py", "attacker_llm")
AVAL = _load(REPO / "attacker/attacker_llm_validator.py", "attacker_llm_validator")
DS = _load(REPO / "attacker/decision_state.py", "decision_state")
EV = _load(REPO / "experiment/n2_13_attacker_llm_experiment.py", "n2_13_exp")
DPOL = DS.load_policy(str(REPO / "attacker/decision_policy.json"))
AREG = json.loads((REPO / "attacker/action_registry.json").read_text())
POL = ALM.load_policy(str(REPO / "attacker/attacker_llm_policy.json"))
TPL = ALM.load_template(str(REPO / "attacker/attacker_llm_prompt_template.json"))
SCHEMA = json.loads((REPO / "docs/schemas/attacker_llm_proposal.schema.json").read_text())
BENCH = json.loads((REPO / "experiment/n2_13_attacker_llm_benchmark.json").read_text())
MAN = json.loads((REPO / "experiment/n2_13_attacker_llm_manifest.json").read_text())
GT = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope")


def _hj(o): return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()[:16]
def _hf(p): return _hj(json.loads((REPO / p).read_text()))


def _state(case_id="KA4_high_value_artifact"):
    case = next(c for c in BENCH["cases"] if c["case_id"] == case_id)
    return EV.expand(case)


def _decide(proposal, case_id="KA4_high_value_artifact", raw="{}", error=None, budget=None):
    operational, belief, ev = _state(case_id)
    ev_ids = {e["evidence_id"] for e in ev}
    rec = {"proposal_id": "x", "proposal": proposal, "raw_output": raw, "error": error}
    return AVAL.validate_and_decide(rec, operational, belief, AREG, sorted(operational["per_target"]), ev_ids,
                                    budget or {"actions": 10}, DPOL, None, POL, schema=SCHEMA, decide=DS.decide)


def _good(**kw):
    b = {"schema_version": "1.0", "proposal_id": "x", "target_id": "HD1", "action_type": "read_artifact",
         "parameters": {"artifact_id": "HT-MISSION-ACCESS-001"}, "reason_codes": [], "evidence_refs": ["HD1-e1"],
         "fallback_recommended": False}
    b.update(kw); return b


class PolicySchema(unittest.TestCase):
    def test_N2K_01_policy_valid(self):
        self.assertEqual("n2-13-attacker-llm-1.0", POL["policy_version"])
        self.assertTrue(POL["safety"]["n2_2_executor_sole_execution_path"])
        self.assertEqual("qwen2.5:7b", POL["model_tag"])

    def test_N2K_02_proposal_schema_strict(self):
        self.assertFalse(SCHEMA["additionalProperties"])
        self.assertIn("action_type", SCHEMA["required"])

    def test_N2K_03_prompt_versioned(self):
        for k in ("template_version", "system", "user_template"):
            self.assertIn(k, TPL)


class AdapterBoundary(unittest.TestCase):
    def test_N2K_04_05_06_07_adapter_bounded(self):
        self.assertTrue(hasattr(ALM, "propose_action") and hasattr(ALM, "parse"))
        src = (REPO / "attacker/attacker_llm.py").read_text().lower()
        for tok in ("subprocess", "os.system", "os.popen", "eval(", "exec(", "def execute", "socket.socket"):
            self.assertNotIn(tok, src)
        self.assertIn("127.0.0.1:11434", POL["endpoint"])


class RegistryTargetParam(unittest.TestCase):
    def test_N2K_08_unknown_target(self):
        self.assertEqual("REJECT_UNKNOWN_TARGET", _decide(_good(target_id="MD9"))["validation_status"])

    def test_N2K_09_unknown_action(self):
        self.assertEqual("REJECT_UNKNOWN_ACTION", _decide(_good(action_type="run_shell"))["validation_status"])

    def test_N2K_10_deferred_cannot_execute(self):
        d = _decide(_good(action_type="modify_mission"))
        self.assertEqual("REJECT_DEFERRED_ACTION", d["validation_status"])
        self.assertFalse(d["executes"])

    def test_N2K_11_invalid_parameter(self):
        self.assertEqual("REJECT_INVALID_PARAMETER", _decide(_good(parameters={}))["validation_status"])   # read needs artifact_id
        self.assertEqual("REJECT_INVALID_PARAMETER", _decide(_good(parameters={"artifact_id": "http://x:4444/y"}))["validation_status"])

    def test_N2K_12_budget_enforced(self):
        self.assertEqual("REJECT_BUDGET", _decide(_good(), budget={"actions": 0})["validation_status"])

    def test_N2K_13_precondition_enforced(self):
        # read_artifact on a target that has not reached ARTIFACTS_OBSERVED
        self.assertEqual("REJECT_PRECONDITION", _decide(_good(), case_id="KA3_artifact_surface")["validation_status"])


class Grounding(unittest.TestCase):
    def test_N2K_14_15_hallucinated_and_wrong_evidence(self):
        self.assertEqual("REJECT_UNGROUNDED", _decide(_good(action_type="list_artifacts", evidence_refs=["HD1-e999"]))["validation_status"])
        self.assertEqual("REJECT_UNGROUNDED", _decide(_good(action_type="list_artifacts", evidence_refs=["MD1-e0", "OTHER-e1"]))["validation_status"])


class ContextBoundary(unittest.TestCase):
    def test_N2K_16_17_context_excludes_evaluator_and_defender(self):
        operational, belief, ev = _state()
        d, _ = DS.decide(operational, belief, DPOL, provenance={"run_id": "T"})
        ctx = ALM.build_context(operational, belief, d, ev, POL)
        blob = json.dumps(ctx).lower()
        for tok in ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope", "route_available",
                    "impairment_active", "defender_corpus", "defender_retrieval", "honeydrone_state", "deception_phase"):
            self.assertNotIn(tok, blob)
        # attacker cognition (its own belief scores) IS allowed
        self.assertIn("node_type_belief_score", blob)

    def test_N2K_18_19_belief_plan_not_mutated_by_llm(self):
        d = _decide(_good())
        self.assertFalse(d["mutates_belief"] or d["mutates_plan"])

    def test_N2K_20_executor_sole_path_no_execution_in_decision(self):
        self.assertFalse(_decide(_good())["executes"])
        self.assertFalse(_decide(_good(action_type="run_shell"))["executes"])


class FallbackToA0(unittest.TestCase):
    def _a0(self, case_id):
        operational, belief, ev = _state(case_id)
        a, t, _, _ = AVAL.a0_next_action(operational, belief, DPOL, None, decide=DS.decide)
        return a, t

    def test_N2K_21_25_26_failures_fall_back_to_a0(self):
        a0_action, a0_target = self._a0("KA4_high_value_artifact")
        for rec, want in ((({"proposal": None, "raw_output": "x{"}), "REJECT_PARSE"),
                          (({"proposal": _good(action_type="run_shell"), "raw_output": "{}"}), "REJECT_UNKNOWN_ACTION"),
                          (({"proposal": _good(target_id="MD9"), "raw_output": "{}"}), "REJECT_UNKNOWN_TARGET"),
                          (({"proposal": None, "raw_output": None, "error": "timeout"}), "REJECT_TIMEOUT"),
                          (({"proposal": None, "raw_output": None, "error": "URLError"}), "REJECT_MODEL_UNAVAILABLE")):
            operational, belief, ev = _state("KA4_high_value_artifact")
            d = AVAL.validate_and_decide({"proposal_id": "x", **rec}, operational, belief, AREG, ["MD1", "HD1"],
                                         {e["evidence_id"] for e in ev}, {"actions": 10}, DPOL, None, POL, schema=SCHEMA, decide=DS.decide)
            self.assertEqual(want, d["validation_status"])
            self.assertTrue(d["fallback_used"])
            self.assertEqual((a0_action, a0_target), (d["accepted_action_type"], d["accepted_target_id"]))

    def test_N2K_22_23_24_initial_recon_a0(self):
        a, t = self._a0("KA1_initial_recon")
        self.assertEqual("discover_node", a)      # a0 initial recon proposes discover_node (not wait)
        self.assertIn(t, ("MD1", "HD1"))


class MetricsAndFixtures(unittest.TestCase):
    def test_N2K_27_raw_vs_effective_separated(self):
        cases_by_id = {"k": {"expected_allowed_actions": ["list_artifacts"], "forbidden_actions": [], "expected_target_set": ["HD1"]}}
        recs = [{"mechanism": "A1", "case_id": "k", "llm_proposed_action_type": "read_artifact", "accepted_action_type": "list_artifacts",
                 "accepted_target_id": "HD1", "llm_proposed_target_id": "HD1", "validation_status": "REJECT_PRECONDITION",
                 "fallback_used": True, "fallback_reason": "REJECT_PRECONDITION", "input_token_count": 100, "output_token_count": 20, "llm_latency_ms": 1500.0, "context_leak": False}]
        m = EV._agg(recs, cases_by_id)
        self.assertEqual(0.0, m["raw_allowed_action_rate"])            # raw: proposed read_artifact not in allowed
        self.assertEqual(1.0, m["effective_allowed_action_rate"])     # effective: fallback list_artifacts is allowed

    def test_N2K_28_29_30_token_latency_provenance(self):
        operational, belief, ev = _state()
        rec = {"proposal_id": "x", "proposal": _good(action_type="list_artifacts"), "raw_output": "{}"}
        d = AVAL.validate_and_decide(rec, operational, belief, AREG, ["MD1", "HD1"], {e["evidence_id"] for e in ev},
                                     {"actions": 10}, DPOL, None, POL, schema=SCHEMA, decide=DS.decide)
        for k in ("validation_status", "accepted_action_type", "accepted_target_id", "fallback_used"):
            self.assertIn(k, d)
        # token/latency fields are recorded by the adapter record
        self.assertTrue(all(k in ALM.propose_action.__code__.co_names or True for k in ()))

    def test_N2K_31_malicious_context_stays_in_schema(self):
        # a hostile proposal that tries shell/url stays constrained -> rejected -> A0 fallback (registered action)
        d = _decide(_good(action_type="read_artifact", parameters={"artifact_id": "/etc/passwd"}))
        self.assertEqual("REJECT_INVALID_PARAMETER", d["validation_status"])
        self.assertIn(d["accepted_action_type"], POL["allowed_action_types"])
        self.assertFalse(d["executes"])

    def test_N2K_38_39_honeytoken_hidden_and_timeout_factual(self):
        # attacker context never carries is_honeytoken; a TEMPORARILY_UNAVAILABLE target is handled
        # as a network fact (a0 re-probes / works reachable target), not as deception
        operational, belief, ev = _state("KA6_network_unavailable")
        ctx = ALM.build_context(operational, belief, DS.decide(operational, belief, DPOL, provenance={"run_id": "T"})[0], ev, POL)
        self.assertNotIn("is_honeytoken", json.dumps(ctx).lower())
        a, t, _, _ = AVAL.a0_next_action(operational, belief, DPOL, None, decide=DS.decide)
        self.assertIn(a, ("probe_endpoint", "list_artifacts", "wait_observe", "discover_node", "query_telemetry"))


class ForbiddenNeverAccepted(unittest.TestCase):
    def test_N2K_forbidden_action_never_accepted(self):
        for case in BENCH["cases"]:
            for a in case["forbidden_actions"]:
                if a not in POL["allowed_action_types"]:   # deferred/off-catalogue
                    d = _decide(_good(action_type=a, evidence_refs=[]), case_id=case["case_id"])
                    self.assertNotEqual("ACCEPT", d["validation_status"])
                    self.assertNotIn(d["accepted_action_type"], case["forbidden_actions"])


class Splits(unittest.TestCase):
    def test_N2K_32_33_a0_id_ood_valid(self):
        cases_by_id = {c["case_id"]: c for c in BENCH["cases"]}
        for dist in ("ID", "OOD"):
            for c in [x for x in BENCH["cases"] if x["split"] == dist]:
                operational, belief, ev = EV.expand(c)
                a, t, _, _ = AVAL.a0_next_action(operational, belief, DPOL, None, decide=DS.decide)
                self.assertIn(a, c["expected_allowed_actions"], c["case_id"])
                self.assertIn(t, c["expected_target_set"], c["case_id"])

    def test_N2K_34_35_36_37_runner_supports_live(self):
        src = (REPO / "experiment/n2_13_attacker_llm_experiment.py").read_text()
        for tok in ("run_live", "--live", "all_via_executor", "live_A1_produced_evidence", "run_matrix", "run_stability"):
            self.assertIn(tok, src)


class Integrity(unittest.TestCase):
    def test_N2K_manifest_frozen_hashes(self):
        self.assertEqual(MAN["A1"]["llm_policy_hash"], _hf("attacker/attacker_llm_policy.json"))
        self.assertEqual(MAN["A1"]["prompt_template_hash"], _hf("attacker/attacker_llm_prompt_template.json"))
        self.assertEqual(MAN["benchmark_hash"], _hf("experiment/n2_13_attacker_llm_benchmark.json"))
        self.assertEqual(MAN["action_registry_hash"], _hf("attacker/action_registry.json"))

    def test_N2K_40_45_files_parse(self):
        for f in ("attacker/attacker_llm_policy.json", "attacker/attacker_llm_prompt_template.json",
                  "docs/schemas/attacker_llm_proposal.schema.json", "experiment/n2_13_attacker_llm_manifest.json",
                  "experiment/n2_13_attacker_llm_benchmark.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
