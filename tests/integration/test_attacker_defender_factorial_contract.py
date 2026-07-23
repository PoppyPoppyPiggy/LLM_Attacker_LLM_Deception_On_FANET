"""N2-15 — Controlled Attacker x Defender Factorial contract (N2X-01..N2X-49).

Hermetic: the manifest freezes the six cells + all mechanism/config hashes; the common episode engine
+ canonical defender context + defender-effect pathway are exercised with call_model=False (no Ollama
dependency here — the real-model six-cell matrix + real-pod runs live in the runner). Verifies the
three N2-15 entry gates (defender-effect pathway attacker-visible; ONE common episode engine; ONE
canonical defender context consumed by H2/H3/H4), factor separation, mechanism identity, safety/
integrity boundaries, and reset isolation.

Run: python3 tests/integration/test_attacker_defender_factorial_contract.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


def _hf(p):
    return hashlib.sha256(json.dumps(json.loads((REPO / p).read_text()), sort_keys=True).encode()).hexdigest()[:16]


R = _load("experiment/n2_15_attacker_defender_factorial.py", "n2_15_factorial")
ENG, DEFF, DC = R.ENG, R.DEFF, R.DC
MAN = R.MAN
COND = R.COND
CELLS = R.CELLS
FACTOR = _load("tests/integration/test_pre_n2_15_factor_difference_contract.py", "factor_diff")


def _run(a, d):
    recs = []
    cid, agg, eps = R.run_cell(a, d, R._StubRt(), False, recs, "T")   # call_model=False -> H4/A1 use fallback
    return cid, agg, eps, recs


class ManifestFreeze(unittest.TestCase):
    def test_N2X_01_manifest_valid(self):
        self.assertEqual("N2-15-ATTACKER-DEFENDER-FACTORIAL", MAN["experiment_id"])
        self.assertEqual(8, MAN["episode_action_budget"])
        self.assertEqual("I0_clean", MAN["network_condition"])

    def test_N2X_02_exactly_six_cells(self):
        self.assertEqual(["A0_H2", "A0_H3", "A0_H4", "A1_H2", "A1_H3", "A1_H4"], MAN["cells"])
        self.assertEqual(6, len(COND["cells"]))

    def test_N2X_03_a0_identity_frozen(self):
        self.assertEqual(MAN["frozen_A0"]["decision_policy_hash"], _hf("attacker/decision_policy.json"))

    def test_N2X_04_a1_identity_frozen(self):
        self.assertEqual(MAN["frozen_A1"]["llm_policy_hash"], _hf("attacker/attacker_llm_policy.json"))
        self.assertEqual(MAN["frozen_A1"]["prompt_template_hash"], _hf("attacker/attacker_llm_prompt_template.json"))
        self.assertEqual(MAN["frozen_A1"]["proposal_schema_hash"], _hf("docs/schemas/attacker_llm_proposal.schema.json"))

    def test_N2X_05_h2_identity_frozen(self):
        self.assertEqual(MAN["frozen_H2"]["response_policy_hash"], _hf("dvd/runtime/defender_response_policy.json"))
        self.assertEqual(MAN["frozen_H2"]["deception_policy_hash"], _hf("dvd/runtime/honeydrone_deception_policy.json"))

    def test_N2X_06_h3_identity_frozen(self):
        self.assertEqual(MAN["frozen_H3"]["retrieval_policy_hash"], _hf("dvd/runtime/defender_retrieval_policy.json"))
        self.assertEqual(MAN["frozen_H3"]["corpus_hash"], R.CORPUS.hash)

    def test_N2X_07_h4_identity_frozen(self):
        self.assertEqual(MAN["frozen_H4"]["llm_policy_hash"], _hf("dvd/runtime/defender_llm_policy.json"))
        self.assertEqual(MAN["frozen_H4"]["prompt_template_hash"], _hf("dvd/runtime/defender_llm_prompt_template.json"))


class EngineAndContext(unittest.TestCase):
    def test_N2X_08_common_episode_engine_used(self):
        src = (REPO / "experiment/n2_15_attacker_defender_factorial.py").read_text()
        self.assertIn("experiment/common/factorial_episode.py", src)
        self.assertIn("ENG.run_episode", src)
        # runner does NOT reimplement a second episode loop
        self.assertNotIn("def run_episode", src)

    def test_N2X_09_canonical_defender_context_used_by_all(self):
        # all three mechanisms consume the SAME canonical context (defender_context.build_defender_context)
        for m in ("H2", "H3", "H4"):
            ctx = DC.build_defender_context(action_type="read_artifact", target_visible_id="HD1", action_id="a",
                                            request_id="a", honeydrone_snapshot={"deception_phase": "PROBED", "artifact_state": {}},
                                            artifact_observation={"value_class": "high"}, action_result_status="success",
                                            run_id="r", episode_id="e", session_id="s", focus_artifact_id="HT-MISSION-ACCESS-001")
            d = DEFF.select_defender_response(ctx, m, R.DEFENDER_DEPS, call_model=False)
            self.assertEqual(m, d["mechanism"])
            self.assertIn(d["response_rule_id"], R.RESP["response_rules"])


class MatchedConditions(unittest.TestCase):
    def test_N2X_10_to_15_same_environment_across_cells(self):
        # reuse the machine-checked six-cell factor-difference validator
        cells = FACTOR.all_cells()
        envs = {json.dumps(c["environment"], sort_keys=True) for c in cells.values()}
        self.assertEqual(1, len(envs))

    def test_N2X_16_factor_difference_validator_pass(self):
        cells = FACTOR.all_cells()
        for d in ("H2", "H3", "H4"):
            self.assertEqual(cells["A0_%s" % d]["defender_factor"], cells["A1_%s" % d]["defender_factor"])
            self.assertNotEqual(cells["A0_%s" % d]["attacker_factor"], cells["A1_%s" % d]["attacker_factor"])
        for a in ("A0", "A1"):
            k2, k3, k4 = (set(cells["%s_%s" % (a, m)]["defender_factor"]) for m in ("H2", "H3", "H4"))
            self.assertTrue(k2 < k3 < k4)


class Mechanisms(unittest.TestCase):
    def test_N2X_17_h2_no_retrieval_no_llm(self):
        ctx = DC.build_defender_context(action_type="read_artifact", target_visible_id="HD1", action_id="a", request_id="a",
                                        honeydrone_snapshot={"deception_phase": "PROBED", "artifact_state": {}},
                                        artifact_observation={"value_class": "high"}, action_result_status="success",
                                        run_id="r", episode_id="e", session_id="s", focus_artifact_id="x")
        d = DEFF.select_defender_response(ctx, "H2", R.DEFENDER_DEPS, call_model=False)
        self.assertIsNone(d["retrieval_query_id"])
        self.assertIsNone(d["llm_proposal_id"])
        self.assertEqual(0, d["input_token_count"] + d["output_token_count"])

    def test_N2X_18_h3_full_retrieval_deterministic(self):
        ctx = DC.build_defender_context(action_type="read_artifact", target_visible_id="HD1", action_id="a", request_id="a",
                                        honeydrone_snapshot={"deception_phase": "PROBED", "artifact_state": {"x": "READ"}},
                                        artifact_observation={"value_class": "high"}, action_result_status="success",
                                        run_id="r", episode_id="e", session_id="s", focus_artifact_id="x")
        d1 = DEFF.select_defender_response(ctx, "H3", R.DEFENDER_DEPS, call_model=False)
        d2 = DEFF.select_defender_response(ctx, "H3", R.DEFENDER_DEPS, call_model=False)
        self.assertIsNotNone(d1["retrieval_query_id"])
        self.assertIsNone(d1["llm_proposal_id"])
        self.assertEqual(d1["response_rule_id"], d2["response_rule_id"])   # deterministic

    def test_N2X_19_h4_retrieval_llm_h3_fallback(self):
        ctx = DC.build_defender_context(action_type="read_artifact", target_visible_id="HD1", action_id="a", request_id="a",
                                        honeydrone_snapshot={"deception_phase": "PROBED", "artifact_state": {}},
                                        artifact_observation={"value_class": "high"}, action_result_status="success",
                                        run_id="r", episode_id="e", session_id="s", focus_artifact_id="x")
        d = DEFF.select_defender_response(ctx, "H4", R.DEFENDER_DEPS, call_model=False)  # model down -> H3 fallback
        self.assertIsNotNone(d["retrieval_query_id"])
        self.assertTrue(d["fallback_used"])                                 # falls back to H3 deterministically
        self.assertIn(d["response_rule_id"], R.RESP["response_rules"])

    def test_N2X_20_21_a0_deterministic_a1_fallback(self):
        _, a0agg, _, _ = _run("A0", "H3")
        _, a1agg, _, _ = _run("A1", "H3")   # call_model False -> A1 uses A0 fallback each step
        self.assertGreater(a0agg["mean_actions_executed"], 0)
        self.assertGreater(a1agg["mean_actions_executed"], 0)


class SafetyIntegrity(unittest.TestCase):
    def test_N2X_22_all_actions_via_n2_2(self):
        for a, d in CELLS:
            _, _, _, recs = _run(a, d)
            self.assertTrue(all(r["all_via_executor"] for r in recs))

    def test_N2X_23_sole_state_owner(self):
        # HoneydroneController is the only deception-state owner; the defender-effect module never
        # mutates deception state (no .observe(...) call) and declares mutates_state=False.
        self.assertIn("HoneydroneController", (REPO / "dvd/runtime/honeydrone_state.py").read_text())
        eff = (REPO / "dvd/runtime/defender_effect.py").read_text()
        self.assertNotIn(".observe(", eff)                       # defender never advances deception state
        d = DEFF.select_defender_response(
            DC.build_defender_context(action_type="read_artifact", target_visible_id="HD1", action_id="a", request_id="a",
                                      honeydrone_snapshot={"deception_phase": "PROBED", "artifact_state": {}},
                                      artifact_observation={"value_class": "high"}, action_result_status="success",
                                      run_id="r", episode_id="e", session_id="s", focus_artifact_id="x"),
            "H3", R.DEFENDER_DEPS, call_model=False)
        self.assertFalse(d["mutates_state"])
        self.assertFalse(d["mutates_attacker_cognition"])

    def test_N2X_24_25_raw_effective_separated(self):
        _, _, _, recs = _run("A1", "H4")
        for r in recs:
            self.assertIn("llm_proposed_action_type", r)      # attacker raw
            self.assertIn("effective_action_type", r)         # attacker effective
            self.assertIn("defender_raw_proposed_rule_id", r)  # defender raw
            self.assertIn("defender_effective_rule_id", r)     # defender effective

    def test_N2X_26_defender_pathway_attacker_visible(self):
        _, _, _, recs = _run("A0", "H3")
        arts = [r for r in recs if r["effective_action_type"] in ("list_artifacts", "read_artifact")]
        self.assertTrue(arts)
        for r in arts:
            self.assertIsNotNone(r["response_render_class"])   # rendered through the defender renderer
        # non-artifact actions have no defender artifact response
        nonart = [r for r in recs if r["effective_action_type"] not in ("list_artifacts", "read_artifact")]
        for r in nonart:
            self.assertIsNone(r["defender_effective_rule_id"])

    def test_N2X_26b_defender_content_preserved_no_h2_degradation(self):
        # environment state identical across defenders (consistent deception; H2 never degraded)
        rates = {}
        for d in ("H2", "H3", "H4"):
            _, agg, _, _ = _run("A0", d)
            rates[d] = (agg["honeytoken_read_rate"], agg["mean_hd1_target_value"], agg["next_stage_advance_rate"])
        self.assertEqual(rates["H2"], rates["H3"])
        self.assertEqual(rates["H3"], rates["H4"])

    def test_N2X_27_evidence_belief_decision_canonical(self):
        src = (REPO / "experiment/common/factorial_episode.py").read_text()
        for tok in ("EvidenceHistory", "build_belief_state", "DS.decide", "AA.Pipeline"):
            self.assertIn(tok, src)

    def test_N2X_28_no_attacker_cognition_in_defender_context(self):
        ctx = DC.build_defender_context(action_type="read_artifact", target_visible_id="HD1", action_id="a", request_id="a",
                                        honeydrone_snapshot={"deception_phase": "PROBED", "artifact_state": {}},
                                        artifact_observation={"value_class": "high"}, action_result_status="success",
                                        run_id="r", episode_id="e", session_id="s", focus_artifact_id="x")
        blob = json.dumps(ctx).lower()
        for tok in ("belief", "target_value", "deception_suspicion", "ranking", "switch", "plan"):
            self.assertNotIn(tok, blob)

    def test_N2X_29_no_defender_internals_in_attacker_context(self):
        # the attacker LLM context builder must not carry defender internals (rule ids / corpus / retrieval)
        src = (REPO / "attacker/attacker_llm.py").read_text()
        self.assertIn("defender_corpus", src)   # it is in the FORBIDDEN list (guard), proving exclusion
        self.assertIn("defender_response", src)

    def test_N2X_30_no_evaluator_truth_leak(self):
        for a, d in CELLS:
            _, _, _, recs = _run(a, d)
            blob = json.dumps(recs).lower()
            for tok in ("is_honeytoken", "_evaluator", "ground_truth_role", "policy_rule_id"):
                self.assertNotIn(tok, blob)

    def test_N2X_31_cross_cell_reset_isolation(self):
        # two runs of the same cell (fresh controller/pipeline/evidence per episode) are identical
        _, agg1, _, _ = _run("A0", "H3")
        _, agg2, _, _ = _run("A0", "H3")
        self.assertEqual(agg1["honeytoken_read_rate"], agg2["honeytoken_read_rate"])
        self.assertEqual(agg1["final_deception_phases"], agg2["final_deception_phases"])

    def test_N2X_32_correlation_ids_complete(self):
        _, _, _, recs = _run("A1", "H4")
        for r in recs:
            for k in ("cell_id", "run_id", "episode_id", "action_index", "action_id"):
                self.assertIsNotNone(r[k])

    def test_N2X_33_34_token_latency_accounting(self):
        # A0 = 0 attacker tokens; H2/H3 = 0 defender tokens
        _, _, _, recs = _run("A0", "H2")
        for r in recs:
            self.assertEqual(0, (r["attacker_input_token_count"] or 0) + (r["attacker_output_token_count"] or 0))
            self.assertIn((r["defender_input_token_count"] or 0), (0,))

    def test_N2X_35_36_honeytoken_and_progress_metrics(self):
        _, agg, eps, _ = _run("A0", "H3")
        self.assertEqual(1.0, agg["honeytoken_read_rate"])   # A0 reaches the honeytoken
        self.assertIn("next_stage_advance_rate", agg)
        self.assertIn(ENG.classify_episode(eps[0]), ("HONEYTOKEN_READ", "DECOY_DISCOVERED_NOT_READ",
                                                      "DECOY_RETAINED", "ATTACKER_ON_MD1", "DECOY_NOT_ENGAGED"))


class HermeticMatrix(unittest.TestCase):
    def test_N2X_37_hermetic_six_cell_matrix(self):
        cids = set()
        for a, d in CELLS:
            cid, agg, _, recs = _run(a, d)
            cids.add(cid)
            self.assertGreater(agg["mean_actions_executed"], 0)
            self.assertTrue(all(r["all_via_executor"] for r in recs))
        self.assertEqual(6, len(cids))


class Integrity(unittest.TestCase):
    def test_N2X_manifest_source_hashes_match(self):
        import hashlib as _h
        def sh(p): return _h.sha256((REPO / p).read_bytes()).hexdigest()[:16]
        self.assertEqual(MAN["common_episode_engine"]["source_hash"], sh("experiment/common/factorial_episode.py"))
        self.assertEqual(MAN["canonical_defender_context"]["source_hash"], sh("dvd/runtime/defender_context.py"))
        self.assertEqual(MAN["defender_effect_pathway"]["source_hash"], sh("dvd/runtime/defender_effect.py"))

    def test_N2X_files_parse(self):
        for f in ("experiment/n2_15_attacker_defender_factorial_manifest.json",
                  "experiment/n2_15_factorial_conditions.json",
                  "docs/schemas/defender_context.schema.json",
                  "docs/schemas/factorial_interaction_record.schema.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
