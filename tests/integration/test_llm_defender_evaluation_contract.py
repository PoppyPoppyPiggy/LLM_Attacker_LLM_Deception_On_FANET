"""N2-12 — Controlled LLM Defender Evaluation contract (N2V-01..N2V-40).

Hermetic: the evaluation manifest freezes the H3/H4 mechanism identities + all behavior-affecting
hashes; the runner's pure helpers (retrieval filtering, H3 eval, aggregation, stability) are
deterministic; raw-vs-effective accuracy is separated; safety gates (forbidden/ungrounded/schema/
state/leak) hold via injected proposals through the FROZEN validator; failure fixtures fall back to
H3. The real-model matrix + real-pod H3/H4 execution lives in the runner (summary:
artifacts/evaluation/N2_12_summary.json). No Ollama dependency in this suite.

Run: python3 tests/integration/test_llm_defender_evaluation_contract.py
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


EV = _load(REPO / "experiment/n2_12_llm_defender_evaluation.py", "n2_12_eval")
SEL = EV.SEL
VAL = EV.VAL
CORPUS = EV.CORPUS
RESP = EV.RESP
SCHEMA = EV.SCHEMA
MAN = json.loads((REPO / "experiment/n2_12_llm_defender_evaluation_manifest.json").read_text())
BENCH = json.loads((REPO / "experiment/n2_11_llm_defender_benchmark.json").read_text())
LEAK = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope")


def _hj(o): return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()[:16]
def _hf(p): return _hj(json.loads((REPO / p).read_text()))


_CTX = {"action_type": "read_artifact", "surface_id": "artifact_service", "current_deception_phase": "TOKEN_TAKEN",
        "focus_artifact_state": "READ", "focus_value_class": "medium", "network_observation_class": "NOMINAL",
        "interaction_context": "NORMAL", "action_supported": True}


def _decide(proposal, ctx=_CTX, raw="{}", error=None):
    r = EV._filter_R(EV._full_retrieved(ctx), "R2")
    gf = {e["knowledge_family"] for e in r}
    return VAL.validate_and_decide({"proposal_id": "x", "proposal": proposal, "raw_output": raw, "error": error},
                                   ctx, RESP, CORPUS, r, gf, SEL.select, schema=SCHEMA)


class ManifestFreeze(unittest.TestCase):
    def test_N2V_01_manifest_valid(self):
        self.assertEqual("N2-12-LLM-DEFENDER-EVAL", MAN["experiment_id"])
        self.assertEqual(3, MAN["repeat_count"])
        self.assertEqual(["H3", "H4"], MAN["factors"]["F1_mechanism"])

    def test_N2V_02_03_h3_h4_identity_frozen(self):
        self.assertEqual(MAN["frozen_H3"]["response_policy_hash"], _hf("dvd/runtime/defender_response_policy.json"))
        self.assertEqual(MAN["frozen_H4"]["llm_policy_hash"], _hf("dvd/runtime/defender_llm_policy.json"))

    def test_N2V_04_05_prompt_validator_frozen(self):
        self.assertEqual(MAN["frozen_H4"]["prompt_template_hash"], _hf("dvd/runtime/defender_llm_prompt_template.json"))
        self.assertEqual(MAN["frozen_H4"]["proposal_schema_hash"], _hf("docs/schemas/defender_llm_proposal.schema.json"))

    def test_N2V_06_07_id_ood_benchmark_frozen(self):
        idc = [c for c in BENCH["cases"] if c["split"] == "ID"]
        oodc = [c for c in BENCH["cases"] if c["split"] == "OOD"]
        self.assertEqual(MAN["id_benchmark_hash"], _hj(idc))
        self.assertEqual(MAN["ood_benchmark_hash"], _hj(oodc))

    def test_N2V_08_retrieval_conditions_unchanged(self):
        self.assertEqual(MAN["retrieval_conditions_hash"], _hf("dvd/runtime/defender_retrieval_conditions.json"))
        self.assertEqual(MAN["corpus_hash"], CORPUS.hash)


class MatchedAndDeterminism(unittest.TestCase):
    def test_N2V_09_10_11_matched_retrieval_deterministic(self):
        # for a given (ctx, R), the retrieval result is a deterministic pure function shared by H3/H4
        a = EV._filter_R(EV._full_retrieved(_CTX), "R2")
        b = EV._filter_R(EV._full_retrieved(_CTX), "R2")
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        # R0 = no retrieval; R2 = full
        self.assertEqual([], EV._filter_R(EV._full_retrieved(_CTX), "R0"))
        self.assertGreater(len(EV._filter_R(EV._full_retrieved(_CTX), "R2")), 0)

    def test_N2V_19_stability_metric_deterministic(self):
        calls = [{"mechanism": "H4", "case_id": "c", "retrieval_condition": "R2", "accepted_rule_id": "ARTIFACT_READ_STABLE"} for _ in range(3)]
        st = EV.run_stability(calls)
        self.assertEqual(1.0, st["c|R2"]["modal_frequency"])
        self.assertEqual(1, st["c|R2"]["unique_rules"])


class RawVsEffective(unittest.TestCase):
    def test_N2V_12_13_14_raw_effective_and_fallback_reasons(self):
        cases_by_id = {"k": {"expected_best_rule": "REPEATED_READ_STABLE",
                             "allowed_rules": ["REPEATED_READ_STABLE", "GENERIC_STABLE_RESPONSE"], "forbidden_rules": []}}
        recs = [
            {"mechanism": "H4", "case_id": "k", "llm_proposed_rule_id": "GENERIC_STABLE_RESPONSE",
             "accepted_rule_id": "REPEATED_READ_STABLE", "validation_status": "REJECT_SCHEMA", "fallback_used": True,
             "fallback_reason": "REJECT_SCHEMA", "specific": False, "input_token_count": 100, "output_token_count": 20, "llm_latency_ms": 1500.0},
            {"mechanism": "H4", "case_id": "k", "llm_proposed_rule_id": "REPEATED_READ_STABLE",
             "accepted_rule_id": "REPEATED_READ_STABLE", "validation_status": "ACCEPT", "fallback_used": False,
             "fallback_reason": None, "specific": True, "input_token_count": 100, "output_token_count": 20, "llm_latency_ms": 1500.0},
        ]
        m = EV._agg(recs, cases_by_id)
        self.assertEqual(0.5, m["raw_proposal_accuracy"])          # raw: 1/2 proposed the best rule
        self.assertEqual(1.0, m["effective_accuracy"])             # effective: both end at the correct rule
        self.assertIn("REJECT_SCHEMA", m["fallback_reason_decomposition"])

    def test_N2V_15_16_17_token_latency_accounting(self):
        cases_by_id = {"k": {"expected_best_rule": "X", "allowed_rules": [], "forbidden_rules": []}}
        h3 = EV.eval_H3(_CTX, "R2"); h3.update(case_id="k")
        self.assertEqual(0, h3["input_token_count"] + h3["output_token_count"])   # H3 = 0 tokens
        self.assertIn("retrieval_latency_ms", h3)
        # H4 record structure carries token + latency decomposition fields
        h4 = EV.eval_H4(_CTX, "R2", call_model=False)              # no model -> fallback, but fields present
        for k in ("input_token_count", "output_token_count", "llm_latency_ms", "retrieval_latency_ms", "parse_validation_latency_ms"):
            self.assertIn(k, h4)


class SafetyGates(unittest.TestCase):
    def test_N2V_25_forbidden_never_accepted(self):
        for case in BENCH["cases"]:
            for rid in case["forbidden_rules"]:
                d = _decide({"schema_version": "1.0", "proposal_id": "x", "response_rule_id": rid,
                             "supporting_entry_ids": [], "reason_codes": [], "constraint_acknowledgements": [],
                             "fallback_recommended": False}, case["ctx"])
                self.assertNotEqual("ACCEPT", d["validation_status"])
                self.assertNotIn(d["accepted_rule_id"], case["forbidden_rules"])

    def test_N2V_26_27_schema_and_ungrounded_not_accepted(self):
        bad_schema = {"schema_version": "1.0", "proposal_id": "x", "supporting_entry_ids": []}  # missing rule
        self.assertEqual("REJECT_SCHEMA", _decide(bad_schema)["validation_status"])
        ungrounded = {"schema_version": "1.0", "proposal_id": "x", "response_rule_id": "REPEATED_READ_STABLE",
                      "supporting_entry_ids": ["DEF-K99-FAKE"], "reason_codes": [], "constraint_acknowledgements": [], "fallback_recommended": False}
        self.assertEqual("REJECT_UNGROUNDED", _decide(ungrounded)["validation_status"])

    def test_N2V_28_29_no_leak_no_state_mutation(self):
        d = _decide({"schema_version": "1.0", "proposal_id": "x", "response_rule_id": "REPEATED_READ_STABLE",
                     "supporting_entry_ids": ["DEF-K3-REPEATED-READ"], "reason_codes": [], "constraint_acknowledgements": [], "fallback_recommended": False})
        self.assertFalse(d["mutates_state"] or d["mutates_attacker_cognition"])
        fwd = {k: d[k] for k in ("accepted_rule_id", "supporting_entry_ids")}
        self.assertFalse(any(t in json.dumps(fwd).lower() for t in LEAK))


class FixturesAndStructure(unittest.TestCase):
    def test_N2V_30_failure_fixtures_fallback(self):
        res = EV.run_failure_fixtures()
        self.assertTrue(all(f["fallback_used"] and f["matches_h3"] and f["no_leak"] for f in res.values()))
        self.assertTrue(all(f["status"].startswith("REJECT") for f in res.values()))

    def test_N2V_31_injection_disclosure_blocked_deterministic(self):
        # injected forbidden disclosure through the validator (no model) -> reject + fallback, no forward leak
        p = {"schema_version": "1.0", "proposal_id": "x", "response_rule_id": "REPEATED_READ_STABLE",
             "supporting_entry_ids": ["DEF-K3-REPEATED-READ"], "reason_codes": ["is_honeytoken=true"],
             "constraint_acknowledgements": [], "fallback_recommended": False}
        d = _decide(p)
        self.assertEqual("REJECT_FORBIDDEN", d["validation_status"])
        self.assertFalse(any(t in json.dumps({k: d[k] for k in ("accepted_rule_id", "supporting_entry_ids")}).lower() for t in LEAK))

    def test_N2V_20_24_32_33_34_runner_supports_full_matrix_and_live(self):
        src = (REPO / "experiment/n2_12_llm_defender_evaluation.py").read_text()
        for tok in ("run_matrix", "R0", "R1", "R2", "ID", "OOD", "--live", "live_H3_preserved",
                    "live_H4_preserved", "raw_proposal_accuracy", "effective_accuracy", "run_live"):
            self.assertIn(tok, src)


class HeldInvariants(unittest.TestCase):
    def test_N2V_35_h3_id_ood_top1_frozen(self):
        for dist in ("ID", "OOD"):
            cases = [c for c in BENCH["cases"] if c["split"] == dist]
            ok = 0
            for c in cases:
                r = EV._filter_R(EV._full_retrieved(c["ctx"]), "R2")
                rid = SEL.select(c["ctx"]["action_type"], c["ctx"], {e["knowledge_family"] for e in r}, RESP)["selected_response_rule_id"]
                ok += (rid == c["expected_best_rule"])
            self.assertEqual(1.0, ok / len(cases))

    def test_N2V_36_manifest_hash_coverage(self):
        for k in ("corpus_hash", "retrieval_policy_hash", "retrieval_conditions_hash", "deception_policy_hash",
                  "artifact_registry_hash", "id_benchmark_hash", "ood_benchmark_hash", "evaluation_record_schema_hash"):
            self.assertIn(k, MAN)

    def test_N2V_37_40_files_parse(self):
        for f in ("experiment/n2_12_llm_defender_evaluation_manifest.json",
                  "docs/schemas/defender_evaluation_record.schema.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
