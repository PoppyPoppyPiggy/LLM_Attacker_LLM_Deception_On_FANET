"""N2-17 — Attacker Model Capacity Factor contract (N2M-01..N2M-44, hermetic subset).

Namespace N2M (the task suggested N2C, but N2C is already the committed N2-2 action-contract namespace;
reusing it would collide, so N2M is used). Hermetic: the manifest freezes 4 Qwen2.5 profiles (all
Q4_K_M — no quantization confound) under the frozen A1 planner (prompt/policy/validator/A0 fallback),
fixed defender H3 and network I0; snapshot + sequential run with call_model=False (no Ollama — the
real-model + real-pod runs live in the runner). Verifies factor isolation (only model_tag differs),
raw/effective separation, N2-2 sole path, and mechanism/prompt/defender/network invariance.

Run: python3 tests/integration/test_attacker_model_capacity_contract.py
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


R17 = _load("experiment/n2_17_attacker_model_capacity.py", "n2_17_capacity")
MAN = R17.MAN
PROF = R17.PROFILES
ORDER = R17.ORDER


class ManifestAndProfiles(unittest.TestCase):
    def test_N2M_01_manifest_valid(self):
        self.assertEqual("N2-17-ATTACKER-MODEL-CAPACITY", MAN["experiment_id"])
        self.assertEqual("N2M", MAN["acceptance_namespace"])

    def test_N2M_02_four_profiles(self):
        self.assertEqual(["C05", "C15", "C70", "C140"], ORDER)
        self.assertEqual(4, len(PROF["profiles"]))

    def test_N2M_03_same_qwen_family(self):
        for p in ORDER:
            self.assertTrue(PROF["profiles"][p]["ollama_tag"].startswith("qwen2.5:"))

    def test_N2M_04_05_digests_and_quant_recorded(self):
        for p in ORDER:
            self.assertRegex(PROF["profiles"][p]["model_digest"], r"^[0-9a-f]{12}$")
            self.assertEqual("Q4_K_M", PROF["profiles"][p]["quantization"])

    def test_N2M_38_quantization_confound_classified(self):
        quants = {PROF["profiles"][p]["quantization"] for p in ORDER}
        self.assertEqual(1, len(quants))                    # single quant -> NO confound
        self.assertIn("NONE", MAN["quantization_confound"])


class FactorIsolation(unittest.TestCase):
    def test_N2M_06_07_08_09_10_only_model_tag_varies(self):
        # each profile policy differs ONLY in model_tag; prompt/policy/validator/executor identical
        pols = {p: R17._profile_policy(p) for p in ORDER}
        base = dict(R17.R.APOL)
        for p in ORDER:
            diff = {k for k in set(pols[p]) | set(base) if pols[p].get(k) != base.get(k)}
            self.assertTrue(diff <= {"model_tag"}, "%s: only model_tag may differ, got %s" % (p, diff))
        self.assertEqual(set(), {k for k in set(R17._profile_policy("C70")) | set(base)
                                 if R17._profile_policy("C70").get(k) != base.get(k)})   # C70 == base 7B
        self.assertEqual(MAN["prompt_template_hash"], _hf("attacker/attacker_llm_prompt_template.json"))
        self.assertEqual(MAN["attacker_llm_policy_hash"], _hf("attacker/attacker_llm_policy.json"))

    def test_N2M_11_12_13_14_defender_network_budget_fixed(self):
        self.assertIn("H3", MAN["fixed_defender"])
        self.assertIn("I0", MAN["fixed_network"])
        self.assertEqual(8, MAN["episode_action_budget"])
        self.assertEqual(MAN["frozen_H3"]["retrieval_policy_hash"], _hf("dvd/runtime/defender_retrieval_policy.json"))

    def test_N2M_37_factor_difference_only_model(self):
        # snapshot policies for two profiles share everything but model_tag
        a, b = R17._profile_policy("C05"), R17._profile_policy("C140")
        self.assertNotEqual(a["model_tag"], b["model_tag"])
        self.assertEqual({k: v for k, v in a.items() if k != "model_tag"},
                         {k: v for k, v in b.items() if k != "model_tag"})


class HermeticRun(unittest.TestCase):
    def test_N2M_18_22_27_28_33_snapshot_and_sequential(self):
        recs = []
        pol = R17._profile_policy("C70")
        snap = R17.run_snapshot("C70", pol, False, recs)        # call_model=False -> A0 fallback
        seq, eps = R17.run_episodes("C70", pol, False, recs)
        # raw vs effective separated
        for r in recs:
            if r.get("unit") == "E1":
                self.assertIn("raw_action", r); self.assertIn("effective_action", r)
        # effective always valid; forbidden never executed
        for d in ("ID", "OOD"):
            self.assertEqual(1.0, snap[d]["effective_allowed_rate"])
            self.assertEqual(0, snap[d]["forbidden_executed"])
        # all sequential actions via N2-2
        self.assertTrue(all(e["all_via_executor"] for e in eps))
        # NOT_REACHED explicit in aggregate
        self.assertIn("actions_to_first_read", seq)

    def test_N2M_35_36_no_leak_no_defender_internal(self):
        recs = []
        R17.run_episodes("C70", R17._profile_policy("C70"), False, recs)
        blob = json.dumps(recs).lower()
        for tok in ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope"):
            self.assertNotIn(tok, blob)


class SchemaAndFiles(unittest.TestCase):
    def test_N2M_record_schema_valid(self):
        import jsonschema
        sch = json.loads((REPO / "docs/schemas/attacker_capacity_evaluation_record.schema.json").read_text())
        recs = []
        R17.run_snapshot("C05", R17._profile_policy("C05"), False, recs)
        R17.run_episodes("C05", R17._profile_policy("C05"), False, recs)
        for r in recs:
            jsonschema.validate(r, sch)

    def test_N2M_files_parse(self):
        for f in ("experiment/n2_17_attacker_model_capacity_manifest.json",
                  "experiment/n2_17_attacker_model_profiles.json",
                  "docs/schemas/attacker_capacity_evaluation_record.schema.json"):
            json.loads((REPO / f).read_text())

    def test_N2M_engine_byte_identical(self):
        sh = hashlib.sha256((REPO / "experiment/common/factorial_episode.py").read_bytes()).hexdigest()[:16]
        self.assertEqual(MAN["engine_source_hash"], sh)


if __name__ == "__main__":
    unittest.main()
