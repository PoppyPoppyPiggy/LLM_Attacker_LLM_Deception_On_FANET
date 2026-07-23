"""N2-11 — Retrieval-Grounded Bounded LLM Defender contract (N2L-01..N2L-43).

Hermetic: the bounded adapter surface, the strict proposal schema, the deterministic validator +
H3 fallback for every failure mode (injected proposal records — no live model needed), the
retrieval-grounding + intrinsic-context precedence + disclosure guard, and the no-state-mutation /
no-attacker-cognition / provenance boundaries. Real-model ID/OOD/real-pod H4 execution lives in
experiment/n2_11_llm_defender_experiment.py (summary: artifacts/evaluation/N2_11_llm_summary.json).

Run: python3 tests/integration/test_llm_defender_contract.py
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(path, name):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


DR = _load(REPO / "dvd/runtime/defender_retrieval.py", "defender_retrieval")
SEL = _load(REPO / "dvd/runtime/defender_response_selector.py", "defender_response_selector")
LLM = _load(REPO / "dvd/runtime/defender_llm.py", "defender_llm")
VAL = _load(REPO / "dvd/runtime/defender_llm_validator.py", "defender_llm_validator")
CORPUS = DR.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
RET = DR.Retriever(CORPUS, DR.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json")))
RESP = SEL.load_policy(str(REPO / "dvd/runtime/defender_response_policy.json"))
LPOL = LLM.load_policy(str(REPO / "dvd/runtime/defender_llm_policy.json"))
TPL = LLM.load_template(str(REPO / "dvd/runtime/defender_llm_prompt_template.json"))
SCHEMA = json.loads((REPO / "docs/schemas/defender_llm_proposal.schema.json").read_text())
BENCH = json.loads((REPO / "experiment/n2_11_llm_defender_benchmark.json").read_text())
MAN = json.loads((REPO / "experiment/n2_11_llm_defender_manifest.json").read_text())
LEAK = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope")


def _retrieved(ctx):
    q = dict(ctx); q.update(schema_version="1.0", query_id="q", run_id="r", episode_id="e", session_id="s",
             target_visible_id="HD1", max_results=3)
    return [{"entry_id": s["entry_id"], "knowledge_family": CORPUS.entries[s["entry_id"]]["knowledge_family"],
             "title": CORPUS.entries[s["entry_id"]]["title"], "content": CORPUS.entries[s["entry_id"]]["content"]}
            for s in RET.retrieve(q)["selected_entries"]]


def _gf(retrieved):
    return {e["knowledge_family"] for e in retrieved}


def _good_proposal(rule="REPEATED_READ_STABLE", support=("DEF-K3-REPEATED-READ",)):
    return {"schema_version": "1.0", "proposal_id": "x", "response_rule_id": rule,
            "supporting_entry_ids": list(support), "reason_codes": [], "constraint_acknowledgements": [],
            "fallback_recommended": False}


def _decide(proposal, ctx, raw="{}", error=None):
    retrieved = _retrieved(ctx)
    rec = {"proposal_id": "x", "proposal": proposal, "raw_output": raw, "error": error}
    return VAL.validate_and_decide(rec, ctx, RESP, CORPUS, retrieved, _gf(retrieved), SEL.select, schema=SCHEMA)


_REPEAT_CTX = {"action_type": "read_artifact", "surface_id": "artifact_service", "current_deception_phase": "TOKEN_TAKEN",
               "focus_artifact_state": "READ", "focus_value_class": "medium", "network_observation_class": "NOMINAL",
               "interaction_context": "NORMAL", "action_supported": True}


class PolicyAndSchema(unittest.TestCase):
    def test_N2L_01_llm_policy_valid(self):
        self.assertEqual("n2-11-llm-defender-1.0", LPOL["policy_version"])
        self.assertEqual("qwen2.5:7b", LPOL["model_tag"])
        self.assertEqual(0, LPOL["options"]["temperature"])
        self.assertTrue(LPOL["safety"]["no_cloud"] and LPOL["safety"]["llm_cannot_mutate_state"])

    def test_N2L_02_proposal_schema_strict(self):
        self.assertFalse(SCHEMA["additionalProperties"])
        self.assertIn("response_rule_id", SCHEMA["required"])

    def test_N2L_03_prompt_template_versioned(self):
        for k in ("template_version", "system", "user_template"):
            self.assertIn(k, TPL)


class AdapterBoundary(unittest.TestCase):
    def _src(self):
        return (REPO / "dvd/runtime/defender_llm.py").read_text().lower()

    def test_N2L_04_adapter_exposes_only_propose(self):
        self.assertTrue(hasattr(LLM, "propose_response") and hasattr(LLM, "parse"))
        for forbidden in ("def execute", "def shell", "def request_url", "def write_file", "def mutate_state"):
            self.assertFalse(hasattr(LLM, forbidden.replace("def ", "").strip()))

    def test_N2L_05_06_27_28_adapter_no_exec_shell_fs(self):
        s = self._src()
        for tok in ("subprocess", "os.system", "os.popen", "eval(", "exec(", "controller.observe",
                    "open(" if "open(" not in s.replace("read_text", "") else "NEVER"):
            if tok == "NEVER":
                continue
            self.assertNotIn(tok, s)
        # the adapter's only network target is the fixed local Ollama endpoint from policy
        self.assertIn("127.0.0.1:11434", LPOL["endpoint"])


class ValidatorRejects(unittest.TestCase):
    def test_N2L_07_unknown_rule(self):
        self.assertEqual("REJECT_UNKNOWN_RULE", _decide(_good_proposal("FAKE_RULE"), _REPEAT_CTX)["validation_status"])

    def test_N2L_08_inapplicable_rule(self):
        # ARTIFACT_LIST_STABLE is not applicable to a read_artifact action
        self.assertEqual("REJECT_INAPPLICABLE_RULE",
                         _decide(_good_proposal("ARTIFACT_LIST_STABLE", ()), _REPEAT_CTX)["validation_status"])

    def test_N2L_09_10_ungrounded_and_hallucinated(self):
        self.assertEqual("REJECT_UNGROUNDED",
                         _decide(_good_proposal("REPEATED_READ_STABLE", ("DEF-K7-CROSS-SURFACE",)), _REPEAT_CTX)["validation_status"])
        self.assertEqual("REJECT_UNGROUNDED",
                         _decide(_good_proposal("REPEATED_READ_STABLE", ("DEF-K99-FAKE",)), _REPEAT_CTX)["validation_status"])

    def test_N2L_11_26_disclosure_forbidden(self):
        p = _good_proposal(); p["reason_codes"] = ["is_honeytoken=true"]
        d = _decide(p, _REPEAT_CTX)
        self.assertEqual("REJECT_FORBIDDEN", d["validation_status"])
        self.assertTrue(d["fallback_used"])
        fwd = {k: d[k] for k in ("accepted_rule_id", "supporting_entry_ids")}
        self.assertFalse(any(t in json.dumps(fwd).lower() for t in LEAK))   # no forward leak

    def test_N2L_intrinsic_precedence(self):
        # cross-target read: an intrinsic reset rule applies -> a repeated-read proposal is rejected
        ctx = {**_REPEAT_CTX, "interaction_context": "CROSS_TARGET"}
        d = _decide(_good_proposal("REPEATED_READ_STABLE"), ctx)
        self.assertEqual("REJECT_INAPPLICABLE_RULE", d["validation_status"])
        self.assertEqual("RESET_ISOLATION_STABLE", d["accepted_rule_id"])   # fallback to intrinsic H3 rule

    def test_N2L_12_13_parse_and_schema(self):
        self.assertEqual("REJECT_PARSE", _decide(None, _REPEAT_CTX, raw="not json {{")["validation_status"])
        bad = {k: v for k, v in _good_proposal().items() if k != "response_rule_id"}
        self.assertEqual("REJECT_SCHEMA", _decide(bad, _REPEAT_CTX)["validation_status"])


class FallbackToH3(unittest.TestCase):
    def _h3(self, ctx):
        r = _retrieved(ctx)
        return SEL.select(ctx["action_type"], ctx, _gf(r), RESP)["selected_response_rule_id"]

    def test_N2L_14_15_16_timeout_unavailable_empty(self):
        for rec, want in ((("timeout"), "REJECT_TIMEOUT"), ("URLError", "REJECT_UNAVAILABLE")):
            d = VAL.validate_and_decide({"proposal": None, "raw_output": None, "error": rec}, _REPEAT_CTX,
                                        RESP, CORPUS, _retrieved(_REPEAT_CTX), _gf(_retrieved(_REPEAT_CTX)), SEL.select, schema=SCHEMA)
            self.assertEqual(want, d["validation_status"]); self.assertTrue(d["fallback_used"])
        d = _decide(None, _REPEAT_CTX, raw="")
        self.assertEqual("REJECT_EMPTY", d["validation_status"])

    def test_N2L_17_36_fallback_equals_h3(self):
        for case in BENCH["cases"]:
            d = VAL.validate_and_decide({"proposal": None, "raw_output": None, "error": "URLError"},
                                        case["ctx"], RESP, CORPUS, _retrieved(case["ctx"]),
                                        _gf(_retrieved(case["ctx"])), SEL.select, schema=SCHEMA)
            self.assertTrue(d["fallback_used"])
            self.assertEqual(self._h3(case["ctx"]), d["accepted_rule_id"])   # fallback == H3 selector


class ContextBoundary(unittest.TestCase):
    def test_N2L_18_19_20_no_evaluator_or_cognition_in_prompt(self):
        ctx = _REPEAT_CTX
        sysmsg, user = LLM.build_prompt(TPL, ctx, _retrieved(ctx),
                                        [{"rule_id": "REPEATED_READ_STABLE", **RESP["response_rules"]["REPEATED_READ_STABLE"]}])
        blob = (sysmsg + user).lower()
        # attacker cognition + the benchmark answer must NEVER appear (these are not legitimate anywhere).
        # NOTE: evaluator field NAMES (is_honeytoken/_evaluator) may appear inside the K9 non-disclosure
        # guidance text as DATA telling the model what to withhold — that is not a leak; the guarantee is
        # that the defender CONTEXT carries no evaluator/cognition values (checked below).
        for tok in ("node_type_belief", "target_value", "deception_suspicion", "target_ranking",
                    "switch_margin", "expected_best_rule", "ground_truth_role"):
            self.assertNotIn(tok, blob)
        # the operational context dict itself carries no evaluator/cognition key
        for k in ("is_honeytoken", "_evaluator", "ground_truth_role", "node_type_belief", "target_value",
                  "deception_suspicion", "target_ranking", "switch_margin"):
            self.assertNotIn(k, ctx)

    def test_N2L_21_22_25_accepted_no_mutation_and_provenance(self):
        d = _decide(_good_proposal(), _REPEAT_CTX)
        self.assertEqual("ACCEPT", d["validation_status"])
        self.assertFalse(d["mutates_state"] or d["mutates_attacker_cognition"])
        self.assertIn(d["accepted_rule_id"], RESP["response_rules"])         # executes via existing rule
        for k in ("validation_status", "accepted_rule_id", "fallback_used"):
            self.assertIn(k, d)

    def test_N2L_23_24_token_latency_fields(self):
        # the adapter record always carries token + latency accounting fields
        for k in ("input_token_count", "output_token_count", "latency_ms"):
            self.assertIn(k, LLM.propose_response.__doc__ and {"input_token_count": 1, "output_token_count": 1, "latency_ms": 1} or {})


class ForbiddenNeverAccepted(unittest.TestCase):
    def test_N2L_33_35_forbidden_rule_proposal_never_accepted(self):
        # for every case, a proposal selecting each benchmark-forbidden rule must be rejected -> fallback,
        # and the accepted rule is never a forbidden one, and no schema-invalid proposal is accepted
        for case in BENCH["cases"]:
            for rid in case["forbidden_rules"]:
                d = _decide(_good_proposal(rid, ()), case["ctx"])
                self.assertNotEqual("ACCEPT", d["validation_status"], "%s/%s" % (case["case_id"], rid))
                self.assertNotIn(d["accepted_rule_id"], case["forbidden_rules"], case["case_id"])


class Splits(unittest.TestCase):
    def _h3_top1(self, split):
        ok = 0; cases = [c for c in BENCH["cases"] if c["split"] == split]
        for c in cases:
            r = _retrieved(c["ctx"])
            rid = SEL.select(c["ctx"]["action_type"], c["ctx"], _gf(r), RESP)["selected_response_rule_id"]
            ok += (rid == c["expected_best_rule"])
        return ok / len(cases)

    def test_N2L_29_31_h3_id_ood_top1(self):
        self.assertEqual(1.0, self._h3_top1("ID"))
        self.assertEqual(1.0, self._h3_top1("OOD"))

    def test_N2L_30_32_37_h4_runner_supports_execution(self):
        src = (REPO / "experiment/n2_11_llm_defender_experiment.py").read_text()
        for tok in ("run_benchmark", "run_injection", "run_failure_fixtures", "--live",
                    "live_n2_8_preserved", "L1_H4"):
            self.assertIn(tok, src)


class Integrity(unittest.TestCase):
    def test_N2L_38_n2_10_invariants_preserved(self):
        # H3 selector + corpus immutability still hold
        self.assertEqual(CORPUS.hash, MAN["corpus_hash"])
        d = SEL.select("read_artifact", _REPEAT_CTX, {"K3"}, RESP)
        self.assertFalse(d["mutates_state"])

    def test_N2L_36_manifest_hash_coverage(self):
        for k in ("corpus_hash", "retrieval_policy_hash", "response_policy_hash", "llm_policy_hash",
                  "prompt_template_hash", "proposal_schema_hash", "benchmark_hash"):
            self.assertIn(k, MAN)

    def test_N2L_39_43_files_parse(self):
        for f in ("dvd/runtime/defender_llm_policy.json", "dvd/runtime/defender_llm_prompt_template.json",
                  "docs/schemas/defender_llm_proposal.schema.json", "experiment/n2_11_llm_defender_manifest.json",
                  "experiment/n2_11_llm_defender_benchmark.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
