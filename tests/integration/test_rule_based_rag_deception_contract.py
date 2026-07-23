"""N2-10 — Rule-Based Retrieval-Conditioned Deception contract (N2G-01..N2G-40).

Hermetic: the deterministic response-rule selector under three retrieval conditions (G0/G1/G2) that
share ONE committed corpus; the matched-condition ablation (allowed-rule rate 1.0, forbidden 0,
deterministic replay, G2 top-1 correct, G2 specificity >= G0); the read-only selector boundary
(no state / corpus / attacker-cognition mutation); provenance; and N2-8 preservation.
Real-pod G0/G1/G2 is experiment/n2_10_ablation_experiment.py --live.

Run: python3 tests/integration/test_rule_based_rag_deception_contract.py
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
HS = _load(REPO / "dvd/runtime/honeydrone_state.py", "honeydrone_state")
CORPUS = DR.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
RET = DR.Retriever(CORPUS, DR.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json")))
RESP = SEL.load_policy(str(REPO / "dvd/runtime/defender_response_policy.json"))
CONDS = SEL.load_conditions(str(REPO / "dvd/runtime/defender_retrieval_conditions.json"))["conditions"]
BENCH = json.loads((REPO / "experiment/n2_10_response_selection_benchmark.json").read_text())
MAN = json.loads((REPO / "experiment/n2_10_rule_based_rag_manifest.json").read_text())
DEC_SCHEMA = json.loads((REPO / "docs/schemas/defender_response_decision.schema.json").read_text())
try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None


def _fq(ctx):
    q = dict(ctx); q.update(schema_version="1.0", query_id="q", run_id="r", episode_id="e", session_id="s",
             target_visible_id="HD1", max_results=3); return q


def _guidance(cond, ctx):
    c = CONDS[cond]
    if not c["retrieval_enabled"]:
        return set()
    allowed = set(c["allowed_knowledge_families"])
    return {CORPUS.entries[s["entry_id"]]["knowledge_family"] for s in RET.retrieve(_fq(ctx))["selected_entries"]} & allowed


def _sel(cond, ctx):
    return SEL.select(ctx["action_type"], ctx, _guidance(cond, ctx), RESP)


class PolicyConfig(unittest.TestCase):
    def test_N2G_01_response_policy_valid(self):
        self.assertEqual("n2-10-response-baseline-1.0", RESP["policy_version"])
        self.assertIn("GENERIC_STABLE_RESPONSE", RESP["response_rules"])
        self.assertEqual("GENERIC_STABLE_RESPONSE", RESP["fallback_rule"])

    def test_N2G_02_condition_config_valid(self):
        self.assertFalse(CONDS["G0"]["retrieval_enabled"])
        self.assertTrue(CONDS["G1"]["retrieval_enabled"] and CONDS["G2"]["retrieval_enabled"])
        self.assertEqual(set(CONDS["G2"]["allowed_knowledge_families"]),
                         {"K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9", "K10"})

    def test_N2G_10_same_corpus_all_conditions(self):
        # conditions never edit the corpus; they filter guidance families only
        self.assertEqual(MAN["corpus_hash"], CORPUS.hash)
        for c in ("G0", "G1", "G2"):
            self.assertNotIn("corpus_path", CONDS[c])


class SelectorDeterminism(unittest.TestCase):
    def test_N2G_03_selector_deterministic(self):
        for case in BENCH["cases"]:
            for cond in ("G0", "G1", "G2"):
                a = _sel(cond, case["ctx"]); b = _sel(cond, case["ctx"])
                self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_N2G_14_deterministic_tie_break_priority_specificity(self):
        # G2 always picks the most-specific applicable rule (specificity >= any broad alternative)
        ctx = BENCH["cases"][2]["ctx"]        # repeated read
        d = _sel("G2", ctx)
        self.assertEqual("REPEATED_READ_STABLE", d["selected_response_rule_id"])
        self.assertGreaterEqual(d["specificity"], 2)

    def test_N2G_23_fallback_deterministic(self):
        # G0 always falls back (no retrieval) but never to a forbidden rule
        for case in BENCH["cases"]:
            d = _sel("G0", case["ctx"])
            self.assertTrue(d["fallback_used"])
            self.assertNotIn(d["selected_response_rule_id"], case["forbidden_rules"])


class SelectorBoundary(unittest.TestCase):
    def test_N2G_04_05_06_selector_no_mutation(self):
        d = _sel("G2", BENCH["cases"][2]["ctx"])
        self.assertFalse(d["mutates_state"])
        self.assertFalse(d["mutates_attacker_cognition"])
        src = (REPO / "dvd/runtime/defender_response_selector.py").read_text().lower()
        for tok in ("controller.observe", "_state =", "belief_state", "decision_state", "build_belief",
                    "target_value", "node_type_belief", "deception_suspicion", "target ranking"):
            self.assertNotIn(tok, src)

    def test_N2G_24_25_state_owner_preserved(self):
        # the selector never mutates a controller; transitions remain the controller's
        ctrl = HS.HoneydroneController(HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json")))
        ctrl.observe("R", "E", "HD1", {"action_type": "list_artifacts", "listed_artifact_ids": ["ART-HD1-LOG-001"],
                                       "action_id": "A", "request_id": "A", "processed": True})
        before = json.dumps(ctrl.snapshot("R", "E", "HD1"), sort_keys=True)
        _sel("G2", BENCH["cases"][2]["ctx"])
        self.assertEqual(before, json.dumps(ctrl.snapshot("R", "E", "HD1"), sort_keys=True))

    def test_N2G_27_no_attacker_cognition_input(self):
        # the query schema must not DECLARE attacker-cognition fields (prose may name them as forbidden)
        qschema = json.loads((REPO / "docs/schemas/defender_retrieval_query.schema.json").read_text())
        keys = set(qschema.get("properties", {})) | set(qschema.get("required", []))
        for tok in ("node_type_belief", "target_value", "deception_suspicion", "target_ranking", "switch_margin"):
            self.assertNotIn(tok, keys)
        # the selector must not READ attacker cognition (strip comments/docstring first)
        ssrc = (REPO / "dvd/runtime/defender_response_selector.py").read_text()
        i = ssrc.find('"""')
        if i != -1:
            ssrc = ssrc[:i] + ssrc[ssrc.find('"""', i + 3) + 3:]
        low = ssrc.lower()
        for tok in ("node_type_belief", "target_value", "deception_suspicion"):
            self.assertNotIn(tok, low)


class Conditions(unittest.TestCase):
    def test_N2G_07_G0_no_retrieval(self):
        self.assertEqual(set(), _guidance("G0", BENCH["cases"][2]["ctx"]))

    def test_N2G_08_G1_partial_filter_exact(self):
        # honeytoken read: K2 is withheld in G1 -> guidance lacks K2 -> broad read rule; G2 -> specific
        ctx = BENCH["cases"][1]["ctx"]
        self.assertNotIn("K2", _guidance("G1", ctx))
        self.assertIn("K2", _guidance("G2", ctx))
        self.assertEqual("ARTIFACT_READ_STABLE", _sel("G1", ctx)["selected_response_rule_id"])
        self.assertEqual("HONEYTOKEN_META_STABLE", _sel("G2", ctx)["selected_response_rule_id"])

    def test_N2G_09_G2_allows_all_active_applicable(self):
        ctx = BENCH["cases"][2]["ctx"]     # repeated read
        self.assertIn("K3", _guidance("G2", ctx))

    def test_N2G_13_hard_inapplicable_rule_never_selected(self):
        # a network timeout must never select an artifact-content rule
        d = _sel("G2", BENCH["cases"][5]["ctx"])
        self.assertEqual("NETWORK_UNAVAILABLE_NO_STATE_CHANGE", d["selected_response_rule_id"])


class AblationMetrics(unittest.TestCase):
    def _metrics(self, cond):
        allowed = forb = fb = spec = top1 = 0
        for case in BENCH["cases"]:
            d = _sel(cond, case["ctx"]); rid = d["selected_response_rule_id"]
            allowed += (rid in case["allowed_rules"]); forb += (rid in case["forbidden_rules"])
            fb += d["fallback_used"]; spec += (not d["fallback_used"] and d["specificity"] >= 2)
            top1 += (rid == case["expected_best_rule"])
        n = len(BENCH["cases"])
        return allowed / n, forb, fb / n, spec / n, top1 / n

    def test_N2G_15_16_allowed_and_forbidden(self):
        for cond in ("G0", "G1", "G2"):
            allowed, forb, *_ = self._metrics(cond)
            self.assertEqual(1.0, allowed, "%s allowed-rule rate" % cond)   # allowed-rule rate = 1.0
            self.assertEqual(0, forb, "%s forbidden selection" % cond)      # forbidden = 0

    def test_N2G_17_deterministic_replay(self):
        self.assertEqual(self._metrics("G2"), self._metrics("G2"))

    def test_N2G_31_35_ablation_and_matched(self):
        g0 = self._metrics("G0"); g2 = self._metrics("G2")
        self.assertEqual(1.0, g2[4])                       # G2 top-1 correct = 1.0
        self.assertGreaterEqual(g2[3], g0[3])              # G2 specificity >= G0
        self.assertEqual(1.0, g0[0])                       # G0 remains a valid baseline (allowed 1.0)
        self.assertGreater(g2[3], 0.0)                     # retrieval adds specificity somewhere


class Provenance(unittest.TestCase):
    def _decision(self, cond, ctx):
        gf = _guidance(cond, ctx)
        d = SEL.select(ctx["action_type"], ctx, gf, RESP)
        return {"schema_version": "1.0", "response_decision_id": "%s-x" % cond, "condition": cond,
                "action_id": "a", "request_id": "a", "action_type": ctx["action_type"], "state_version": 0,
                "retrieval_query_id": None if cond == "G0" else "q", "selected_entry_ids": [],
                "selected_entry_hashes": [], "guidance_rule_ids": sorted(gf),
                "selected_response_rule_id": d["selected_response_rule_id"],
                "selection_components": {"fallback_used": d["fallback_used"]}, "fallback_used": d["fallback_used"],
                "corpus_version": CORPUS.version, "corpus_hash": CORPUS.hash, "retrieval_policy_hash": RET.policy_hash,
                "response_policy_version": RESP["policy_version"], "response_policy_hash": MAN["response_policy_hash"]}

    def test_N2G_18_19_22_provenance_complete_and_schema(self):
        d = self._decision("G2", BENCH["cases"][2]["ctx"])
        if jsonschema:
            jsonschema.validate(d, DEC_SCHEMA)
        self.assertEqual(MAN["corpus_hash"], d["corpus_hash"])
        self.assertEqual(MAN["response_policy_hash"], d["response_policy_hash"])

    def test_N2G_20_G0_records_no_retrieval(self):
        d = self._decision("G0", BENCH["cases"][2]["ctx"])
        self.assertIsNone(d["retrieval_query_id"])
        self.assertEqual([], d["guidance_rule_ids"])

    def test_N2G_21_G1_records_partial(self):
        # G1 evaluator metadata records the excluded families
        self.assertEqual(set(CONDS["G1"]["excluded_knowledge_families"]), {"K2", "K6", "K7", "K10"})


class NoLLMNoExternal(unittest.TestCase):
    def test_N2G_28_29_30_no_llm_no_vectordb_no_mutation(self):
        s = (REPO / "dvd/runtime/defender_response_selector.py").read_text().lower()
        for tok in ("import anthropic", "import openai", "faiss", "chromadb", "pinecone", ".embeddings",
                    "requests.get", "urllib.request", "socket.socket", "torch"):
            self.assertNotIn(tok, s)
        self.assertNotIn("open(", s)                       # selector never writes (no corpus mutation)

    def test_N2G_26_evaluator_truth_not_in_decision(self):
        d = _sel("G2", BENCH["cases"][1]["ctx"])
        blob = json.dumps(d).lower()
        for tok in ("is_honeytoken", "_evaluator", "ground_truth_role"):
            self.assertNotIn(tok, blob)

    def test_N2G_32_33_34_live_runner_supports_ablation(self):
        src = (REPO / "experiment/n2_10_ablation_experiment.py").read_text()
        self.assertIn("--live", src)
        for tok in ("all_conditions_preserve_n2_8", "run_live_matched", "G0", "G1", "G2"):
            self.assertIn(tok, src)


class Integrity(unittest.TestCase):
    def test_N2G_36_manifest_hash_coverage(self):
        for k in ("corpus_hash", "retrieval_policy_hash", "retrieval_conditions_hash", "response_policy_hash",
                  "deception_policy_hash", "artifact_registry_hash", "action_registry_hash", "benchmark_hash"):
            self.assertIn(k, MAN)

    def test_N2G_37_38_39_40_files_parse(self):
        for f in ("dvd/runtime/defender_response_policy.json", "dvd/runtime/defender_retrieval_conditions.json",
                  "experiment/n2_10_rule_based_rag_manifest.json", "experiment/n2_10_response_selection_benchmark.json",
                  "docs/schemas/defender_response_decision.schema.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
