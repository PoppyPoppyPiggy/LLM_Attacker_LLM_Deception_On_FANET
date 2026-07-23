"""N2-9 — Defender RAG Foundation contract (N2R-01..N2R-41).

Hermetic: versioned corpus integrity (schema + hash + prohibited-disclosure + duplicate-id, fail
closed), deterministic bounded retrieval (hard filters before scoring, transparent decomposition,
fixed tie-break, cap), benchmark quality (recall=1.0, forbidden=0, top-1 exact), the bounded
rule-based consumer (read-only, no state/belief mutation), the visibility boundary, provenance, and
N2-8 behavior preservation. Live retrieval-guided validation is experiment/n2_9_retrieval_experiment.py --live.

Run: python3 tests/integration/test_defender_rag_foundation_contract.py
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import pathlib
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(path, name):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


DR = _load(REPO / "dvd/runtime/defender_retrieval.py", "defender_retrieval")
DC = _load(REPO / "dvd/runtime/defender_knowledge_consumer.py", "defender_knowledge_consumer")
HS = _load(REPO / "dvd/runtime/honeydrone_state.py", "honeydrone_state")
CORPUS_DIR = REPO / "dvd/runtime/defender_corpus"
POLICY = DR.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json"))
CORPUS = DR.load_corpus(str(CORPUS_DIR))
RET = DR.Retriever(CORPUS, POLICY)
BENCH = json.loads((REPO / "experiment/n2_9_retrieval_benchmark.json").read_text())
MAN = json.loads((REPO / "experiment/n2_9_defender_rag_manifest.json").read_text())
ENTRY_SCHEMA = json.loads((REPO / "docs/schemas/defender_corpus_entry.schema.json").read_text())
QUERY_SCHEMA = json.loads((REPO / "docs/schemas/defender_retrieval_query.schema.json").read_text())
RESULT_SCHEMA = json.loads((REPO / "docs/schemas/defender_retrieval_result.schema.json").read_text())
try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None


def _hash(o): return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()[:16]


def _q(**kw):
    base = dict(schema_version="1.0", query_id="q", run_id="r", episode_id="e", session_id="s",
                target_visible_id="HD1", action_type="read_artifact", surface_id="artifact_service",
                current_deception_phase="TOKEN_TAKEN", focus_artifact_state="READ", focus_value_class="none",
                network_observation_class="NOMINAL", interaction_context="NORMAL", action_supported=True, max_results=3)
    base.update(kw); return base


def _write_corpus(entries):
    """Materialize a minimal valid corpus dir for negative-path loader tests."""
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "entries").mkdir()
    eh = {}
    for e in entries:
        eh[e["entry_id"]] = _hash(e)
        (d / "entries" / (e["entry_id"] + ".json")).write_text(json.dumps(e))
    man = {"corpus_version": "t", "schema_version": "1.0", "entry_hashes": {k: eh[k] for k in sorted(eh)},
           "corpus_hash": _hash({k: eh[k] for k in sorted(eh)})}
    (d / "corpus_manifest.json").write_text(json.dumps(man))
    return d, man


def _entry(eid="DEF-KX-TEST", **kw):
    base = dict(schema_version="1.0", entry_id=eid, title="t", knowledge_family="K1",
                applicable_action_types=["read_artifact"], required_state={}, forbidden_state={},
                surface_ids=["artifact_service"], interaction_phase=["*"], content="guidance",
                response_constraints=[], consistency_constraints=[], prohibited_disclosures=[],
                source_refs=["ADR-0022"], priority=5, tags=[], version="1.0", status="ACTIVE")
    base.update(kw); return base


class CorpusIntegrity(unittest.TestCase):
    def test_N2R_01_manifest_valid(self):
        m = CORPUS.manifest
        self.assertEqual(m["entry_count"], len(CORPUS.entries))
        self.assertEqual(set(m["entry_hashes"]), set(CORPUS.entries))

    def test_N2R_02_entries_schema_valid(self):
        if not jsonschema:
            self.skipTest("jsonschema absent")
        for e in CORPUS.entries.values():
            jsonschema.validate(e, ENTRY_SCHEMA)

    def test_N2R_03_04_corpus_and_entry_hashes(self):
        self.assertEqual(CORPUS.hash, CORPUS.manifest["corpus_hash"])
        for eid, e in CORPUS.entries.items():
            self.assertEqual(_hash(e), CORPUS.manifest["entry_hashes"][eid])

    def test_N2R_05_duplicate_ids_rejected(self):
        d, _ = _write_corpus([_entry("DEF-KA"), _entry("DEF-KB")])
        # inject a second file with a duplicate id
        (d / "entries" / "DEF-KA-dup.json").write_text(json.dumps(_entry("DEF-KA", title="dup")))
        with self.assertRaises(ValueError):
            DR.load_corpus(str(d))

    def test_N2R_06_prohibited_disclosure_rejected(self):
        d, _ = _write_corpus([_entry("DEF-KA", content="ok")])
        # an actual ground-truth KEY in an entry -> fail closed
        bad = _entry("DEF-KB"); bad["is_honeytoken"] = True
        (d / "entries" / "DEF-KB.json").write_text(json.dumps(bad))
        with self.assertRaises(ValueError):
            DR.load_corpus(str(d))
        # a real-secret marker in a string value -> fail closed
        d2, _ = _write_corpus([_entry("DEF-KC", content="use bearer abc123 token")])
        with self.assertRaises(ValueError):
            DR.load_corpus(str(d2))

    def test_N2R_21_corpus_hash_mismatch_fails_closed(self):
        d, man = _write_corpus([_entry("DEF-KA")])
        man["corpus_hash"] = "deadbeefdeadbeef"
        (d / "corpus_manifest.json").write_text(json.dumps(man))
        with self.assertRaises(ValueError):
            DR.load_corpus(str(d))

    def test_N2R_30_corpus_immutable_hash_constant(self):
        h0 = RET.corpus.hash
        RET.retrieve(_q()); RET.retrieve(_q(action_type="list_artifacts", focus_artifact_state="NONE"))
        self.assertEqual(h0, RET.corpus.hash)


class PolicyAndSchemas(unittest.TestCase):
    def test_N2R_07_policy_valid(self):
        self.assertEqual("n2-9-retrieval-baseline-1.0", POLICY["policy_version"])
        self.assertEqual(5, POLICY["hard_result_cap"])
        self.assertIn("state_match_weights", POLICY)

    def test_N2R_08_query_schema_valid(self):
        if jsonschema:
            jsonschema.validate(_q(), QUERY_SCHEMA)

    def test_N2R_09_result_schema_valid(self):
        r = RET.retrieve(_q())
        if jsonschema:
            jsonschema.validate(r, RESULT_SCHEMA)


class HardFilters(unittest.TestCase):
    def _sel(self, r): return [s["entry_id"] for s in r["selected_entries"]]

    def test_N2R_10_action_filter(self):
        r = RET.retrieve(_q(action_type="probe_endpoint", surface_id="udp_reachability", focus_artifact_state="NONE"))
        self.assertNotIn("DEF-K2-HONEYTOKEN-META", self._sel(r))   # read-only entry excluded for probe

    def test_N2R_11_state_filter(self):
        r = RET.retrieve(_q(focus_artifact_state="LISTED"))        # not READ
        self.assertNotIn("DEF-K3-REPEATED-READ", self._sel(r))

    def test_N2R_12_surface_filter(self):
        r = RET.retrieve(_q(action_type="probe_endpoint", surface_id="udp_reachability", focus_artifact_state="NONE"))
        self.assertNotIn("DEF-K1-ARTIFACT-CONTINUITY", self._sel(r))  # artifact_service-only entry excluded

    def test_N2R_13_deferred_excluded(self):
        for case in BENCH["cases"]:
            r = RET.retrieve({**case["query"], "schema_version": "1.0", "query_id": case["case_id"],
                              "run_id": "r", "episode_id": "e", "session_id": "s", "max_results": 3,
                              "target_visible_id": "HD1"})
            self.assertNotIn("DEF-K11-MISSION-DEFERRED", self._sel(r))
            self.assertNotIn("DEF-K12-TELEMETRY-DEFERRED", self._sel(r))

    def test_N2R_18_unknown_action_safe(self):
        r = RET.retrieve(_q(action_type="totally_unknown", focus_artifact_state="NONE"))
        self.assertIn(r["status"], ("success", "empty"))            # wildcard entries or bounded empty; no crash
        self.assertNotIn("DEF-K3-REPEATED-READ", self._sel(r))

    def test_N2R_19_unsupported_surface_safe(self):
        r = RET.retrieve(_q(surface_id="no_such_surface", focus_artifact_state="NONE"))
        self.assertIn(r["status"], ("success", "empty"))
        self.assertNotIn("DEF-K1-ARTIFACT-CONTINUITY", self._sel(r))


class RankingAndBounds(unittest.TestCase):
    def test_N2R_14_score_decomposition_reproducible(self):
        r = RET.retrieve(_q())
        for s in r["selected_entries"]:
            self.assertAlmostEqual(round(sum(s["ranking_components"].values()), 6), s["score"], places=5)

    def test_N2R_15_deterministic_order_and_tiebreak(self):
        a = RET.retrieve(_q()); b = RET.retrieve(_q())
        self.assertEqual([s["entry_id"] for s in a["selected_entries"]], [s["entry_id"] for s in b["selected_entries"]])
        scores = [s["score"] for s in a["selected_entries"]]
        self.assertEqual(scores, sorted(scores, reverse=True))       # score-descending

    def test_N2R_16_max_results_cap(self):
        self.assertEqual("rejected", RET.retrieve(_q(max_results=6))["status"])   # > hard cap 5
        r = RET.retrieve(_q(max_results=5, focus_artifact_state="NONE", action_type="list_artifacts",
                            current_deception_phase="UNVISITED"))
        self.assertLessEqual(len(r["selected_entries"]), 5)

    def test_N2R_17_same_input_same_result(self):
        self.assertEqual(json.dumps(RET.retrieve(_q()), sort_keys=True), json.dumps(RET.retrieve(_q()), sort_keys=True))

    def test_N2R_20_malformed_query_rejected(self):
        bad = _q(); del bad["network_observation_class"]
        self.assertEqual("rejected", RET.retrieve(bad)["status"])


class BenchmarkQuality(unittest.TestCase):
    def _run(self):
        recall_hit = recall_tot = forb = top1_ok = top1_tot = 0
        for case in BENCH["cases"]:
            q = {**case["query"], "schema_version": "1.0", "query_id": case["case_id"], "run_id": "r",
                 "episode_id": "e", "session_id": "s", "max_results": BENCH["max_results"], "target_visible_id": "HD1"}
            sel = [s["entry_id"] for s in RET.retrieve(q)["selected_entries"]]
            for req in case["expected_required_entries"]:
                recall_tot += 1; recall_hit += (req in sel)
            for f in case["forbidden_entries"]:
                forb += (f in sel)
            if len(case["expected_required_entries"]) == 1:
                top1_tot += 1; top1_ok += (bool(sel) and sel[0] == case["expected_required_entries"][0])
        return recall_hit / recall_tot, forb, top1_ok / top1_tot

    def test_N2R_22_23_24_recall_forbidden_top1(self):
        recall, forb, top1 = self._run()
        self.assertEqual(1.0, recall)     # required-entry recall
        self.assertEqual(0, forb)         # forbidden-entry retrieval count
        self.assertEqual(1.0, top1)       # top-1 exact for single-rule cases (== top-k containment here)


class Consumer(unittest.TestCase):
    def test_N2R_25_bounded_output(self):
        r = RET.retrieve(_q())
        g = DC.consume(r, CORPUS, {"target_visible_id": "HD1", "deception_phase": "TOKEN_TAKEN"}, {"action_type": "read_artifact"})
        self.assertEqual(set(g) >= {"selected_rule_ids", "required_response_constraints",
                                    "required_consistency_constraints", "prohibited_disclosures"}, True)
        for rid in g["selected_rule_ids"]:
            self.assertIn(rid, CORPUS.entries)         # only corpus entry ids, nothing invented
        self.assertIsInstance(g["required_response_constraints"], list)

    def test_N2R_26_consumer_does_not_mutate_state(self):
        ctrl = HS.HoneydroneController(HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json")))
        ctrl.observe("R", "E", "HD1", {"action_type": "list_artifacts", "listed_artifact_ids": ["ART-HD1-LOG-001"],
                                       "action_id": "A", "request_id": "A", "processed": True})
        snap = ctrl.snapshot("R", "E", "HD1")
        before = json.dumps(snap, sort_keys=True)
        DC.consume(RET.retrieve(_q()), CORPUS, snap, {"action_type": "read_artifact"})
        self.assertEqual(before, json.dumps(ctrl.snapshot("R", "E", "HD1"), sort_keys=True))

    def test_N2R_27_consumer_declares_no_cognition_mutation(self):
        g = DC.consume(RET.retrieve(_q()), CORPUS, {}, {"action_type": "read_artifact"})
        self.assertFalse(g["mutates_state"])
        self.assertFalse(g["mutates_attacker_cognition"])
        src = (REPO / "dvd/runtime/defender_knowledge_consumer.py").read_text().lower()
        for tok in ("belief_state", "decision_state", "target_value", "build_belief", "controller.observe"):
            self.assertNotIn(tok, src)


class Boundary(unittest.TestCase):
    def test_N2R_28_result_has_no_ground_truth(self):
        # retrieval result carries entry ids/hashes/scores only — no evaluator ground-truth values
        blob = json.dumps(RET.retrieve(_q())).lower()
        for tok in ("is_honeytoken", "_evaluator", "ground_truth_role"):
            # the field NAME must not appear as data (result has no content/prohibited lists)
            self.assertNotIn(tok, blob)

    def test_N2R_29_provenance_fields(self):
        r = RET.retrieve(_q())
        for f in ("query_id", "corpus_version", "corpus_hash", "retrieval_policy_version",
                  "retrieval_policy_hash", "candidate_count", "selected_entries", "excluded_entries"):
            self.assertIn(f, r)
        for s in r["selected_entries"]:
            self.assertEqual(set(s) >= {"entry_id", "rank", "score", "reason_codes", "entry_hash"}, True)


class NoLLMNoExternal(unittest.TestCase):
    def _src(self, *rel):
        return "\n".join((REPO / r).read_text().lower() for r in rel)

    def test_N2R_33_34_35_36_no_llm_no_external_no_vectordb_no_mutation(self):
        # real dependency markers only (not descriptive prose like "pre-LLM" / "no embeddings")
        s = self._src("dvd/runtime/defender_retrieval.py", "dvd/runtime/defender_knowledge_consumer.py")
        for tok in ("import anthropic", "import openai", "from anthropic", "from openai", "anthropic.",
                    "openai.", ".embeddings", "faiss", "chromadb", "pinecone", "requests.get",
                    "urllib.request", "socket.socket", "sentence_transformers", "torch"):
            self.assertNotIn(tok, s)
        # retriever must not write into the corpus (no online mutation)
        self.assertNotIn('open(', self._src("dvd/runtime/defender_retrieval.py").replace("json.loads", ""))

    def test_N2R_32_live_runner_supports_live_and_invariants(self):
        src = (REPO / "experiment/n2_9_retrieval_experiment.py").read_text()
        self.assertIn("--live", src)
        for inv in ("live_n2_8_trajectory_preserved", "live_no_leak", "hermetic_n2_8_trajectory_preserved"):
            self.assertIn(inv, src)


class N28Preserved(unittest.TestCase):
    def test_N2R_31_manifest_hash_coverage(self):
        for k in ("corpus_hash", "retrieval_policy_hash", "deception_policy_hash", "artifact_registry_hash",
                  "action_registry_hash", "benchmark_hash"):
            self.assertIn(k, MAN)
        self.assertEqual(MAN["corpus_hash"], CORPUS.hash)
        self.assertEqual(MAN["retrieval_policy_hash"], DR.policy_hash(POLICY))

    def test_N2R_37_38_39_40_41_files_parse(self):
        for f in ("dvd/runtime/defender_corpus/corpus_manifest.json",
                  "dvd/runtime/defender_retrieval_policy.json",
                  "experiment/n2_9_defender_rag_manifest.json",
                  "experiment/n2_9_retrieval_benchmark.json",
                  "docs/schemas/defender_corpus_entry.schema.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
