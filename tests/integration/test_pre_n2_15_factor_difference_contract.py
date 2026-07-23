"""PRE-N2-15 factor-difference contract (uncommitted audit artifact — NOT a phase contract).

Machine-checkable pre-registration for the planned Attacker {A0,A1} × Defender {H2,H3,H4} factorial.
It does NOT run any experiment, load any model, tune any policy, or define mechanism behaviour. It
builds the SIX static condition specifications purely from the committed, frozen config files, using
the repository-canonical hash (sha256(json.dumps(sort_keys=True))[:16]), and asserts the factor-
difference invariants the factorial's validity depends on:

  * a single shared ENVIRONMENT fingerprint is byte-identical across all six cells;
  * two cells that differ only in the ATTACKER factor share identical environment + defender specs;
  * two cells that differ only in the DEFENDER factor share identical environment + attacker specs,
    and the defender difference is exactly the MECHANISM-REQUIRED configuration (H2 has no retrieval/
    LLM; H3 adds retrieval+corpus; H4 adds the bounded LLM) — mechanism-required absence is NOT drift.

This is the concrete answer to the audit's primary question: can A0/A1 × H2/H3/H4 be generated so the
attacker mechanism and defender mechanism are the ONLY intended factors? Run:
  python3 tests/integration/test_pre_n2_15_factor_difference_contract.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _h(rel):
    """Repository-canonical config hash. Missing file -> a stable ABSENT marker (mechanism-required
    absence is represented explicitly, never as a silent match)."""
    p = REPO / rel
    if not p.exists():
        return "ABSENT:%s" % rel
    return hashlib.sha256(json.dumps(json.loads(p.read_text()), sort_keys=True).encode()).hexdigest()[:16]


# ---- shared environment: identical in every cell (the non-factors) ---------------------------
def _env_fingerprint():
    return {
        "action_registry": _h("attacker/action_registry.json"),
        "target_registry": _h("attacker/att_targets.json"),
        "belief_policy": _h("attacker/belief_policy.json"),
        "decision_policy": _h("attacker/decision_policy.json"),
        "honeydrone_deception_policy": _h("dvd/runtime/honeydrone_deception_policy.json"),
        "artifact_registry": _h("dvd/runtime/uav_artifact_registry.json"),
        "response_policy": _h("dvd/runtime/defender_response_policy.json"),
        # network: I0 clean is the same schedule for every cell (symbolic; the N2-15 manifest must
        # additionally hash-pin the concrete schedule bytes — see the audit register, Class B).
        "network_condition": "I0_clean",
        "action_budget": 8,
        "episode_count": 3,
    }


# ---- attacker factor: A0 has no LLM config; A1 adds the bounded planner (mechanism-required) ----
def _attacker_factor(mode):
    if mode == "A0":
        return {"mode": "A0"}
    if mode == "A1":
        return {"mode": "A1",
                "llm_policy": _h("attacker/attacker_llm_policy.json"),
                "prompt_template": _h("attacker/attacker_llm_prompt_template.json"),
                "proposal_schema": _h("docs/schemas/attacker_llm_proposal.schema.json")}
    raise ValueError(mode)


# ---- defender factor: H2 stateful-only; H3 adds retrieval+corpus; H4 adds the bounded LLM -------
def _defender_factor(mode):
    if mode == "H2":
        return {"mode": "H2"}
    if mode == "H3":
        return {"mode": "H3",
                "retrieval_policy": _h("dvd/runtime/defender_retrieval_policy.json"),
                "retrieval_conditions": _h("dvd/runtime/defender_retrieval_conditions.json"),
                "corpus_manifest": _h("dvd/runtime/defender_corpus/corpus_manifest.json"),
                "retrieval_condition": "G2_full"}
    if mode == "H4":
        return {"mode": "H4",
                "retrieval_policy": _h("dvd/runtime/defender_retrieval_policy.json"),
                "retrieval_conditions": _h("dvd/runtime/defender_retrieval_conditions.json"),
                "corpus_manifest": _h("dvd/runtime/defender_corpus/corpus_manifest.json"),
                "retrieval_condition": "G2_full",
                "llm_policy": _h("dvd/runtime/defender_llm_policy.json"),
                "llm_prompt_template": _h("dvd/runtime/defender_llm_prompt_template.json"),
                "proposal_schema": _h("docs/schemas/defender_llm_proposal.schema.json")}
    raise ValueError(mode)


ATTACKERS = ("A0", "A1")
DEFENDERS = ("H2", "H3", "H4")


def cell_spec(attacker, defender):
    return {"cell_id": "%s_%s" % (attacker, defender),
            "environment": _env_fingerprint(),
            "attacker_factor": _attacker_factor(attacker),
            "defender_factor": _defender_factor(defender)}


def all_cells():
    return {"%s_%s" % (a, d): cell_spec(a, d) for a in ATTACKERS for d in DEFENDERS}


class SixCellDryRun(unittest.TestCase):
    def setUp(self):
        self.cells = all_cells()

    def test_six_cells_generated(self):
        self.assertEqual(6, len(self.cells))
        self.assertEqual({"A0_H2", "A0_H3", "A0_H4", "A1_H2", "A1_H3", "A1_H4"}, set(self.cells))

    def test_environment_identical_across_all_cells(self):
        envs = [json.dumps(c["environment"], sort_keys=True) for c in self.cells.values()]
        self.assertEqual(1, len(set(envs)), "environment fingerprint must be byte-identical in all 6 cells")

    def test_no_absent_config_hash(self):
        # every referenced config file must exist (an ABSENT marker means a hashable input went missing)
        blob = json.dumps(self.cells)
        self.assertNotIn("ABSENT:", blob, "a behavior-affecting config file is missing")


class AttackerFactorIsolation(unittest.TestCase):
    """A0_Hx vs A1_Hx: ONLY the attacker factor may differ."""

    def test_only_attacker_differs_per_defender(self):
        cells = all_cells()
        for d in DEFENDERS:
            a0, a1 = cells["A0_%s" % d], cells["A1_%s" % d]
            self.assertEqual(a0["environment"], a1["environment"], d)
            self.assertEqual(a0["defender_factor"], a1["defender_factor"], d)
            self.assertNotEqual(a0["attacker_factor"], a1["attacker_factor"], d)

    def test_a0_has_no_llm_config(self):
        # A0 is deterministic: its spec must carry no attacker-LLM hash (mechanism-required absence)
        self.assertEqual({"mode": "A0"}, _attacker_factor("A0"))
        self.assertIn("llm_policy", _attacker_factor("A1"))


class DefenderFactorIsolation(unittest.TestCase):
    """A?_H2 vs A?_H3 vs A?_H4: ONLY the defender factor may differ, and the difference is exactly the
    mechanism-required configuration (monotone key growth H2 ⊂ H3 ⊂ H4)."""

    def test_only_defender_differs_per_attacker(self):
        cells = all_cells()
        for a in ATTACKERS:
            h2, h3, h4 = cells["%s_H2" % a], cells["%s_H3" % a], cells["%s_H4" % a]
            for x, y in ((h2, h3), (h3, h4), (h2, h4)):
                self.assertEqual(x["environment"], y["environment"], a)
                self.assertEqual(x["attacker_factor"], y["attacker_factor"], a)
                self.assertNotEqual(x["defender_factor"], y["defender_factor"], a)

    def test_mechanism_required_config_is_monotone(self):
        k2, k3, k4 = (set(_defender_factor(m)) for m in ("H2", "H3", "H4"))
        # H2 has neither retrieval nor LLM; H3 adds retrieval+corpus; H4 adds the bounded LLM
        self.assertTrue(k2 < k3 < k4, "defender mechanism config must grow monotonically H2<H3<H4")
        self.assertFalse({"retrieval_policy", "llm_policy"} & k2, "H2 must have no retrieval/LLM config")
        self.assertIn("retrieval_policy", k3)
        self.assertNotIn("llm_policy", k3, "H3 must be deterministic (no LLM)")
        self.assertIn("llm_policy", k4)

    def test_shared_defender_config_is_environment_not_factor(self):
        # the response policy + deception policy + artifact registry are shared by H2/H3/H4 and must
        # live in the (identical) environment fingerprint, never in the defender factor.
        env = _env_fingerprint()
        for m in DEFENDERS:
            self.assertNotIn("response_policy", _defender_factor(m))
        self.assertIn("response_policy", env)
        self.assertIn("honeydrone_deception_policy", env)


class ModelSymmetry(unittest.TestCase):
    """A1 and H4 must call the same model runtime so cross-mechanism cost comparison is not confounded."""

    def test_attacker_and_defender_llm_model_config_match(self):
        a = json.loads((REPO / "attacker/attacker_llm_policy.json").read_text())
        d = json.loads((REPO / "dvd/runtime/defender_llm_policy.json").read_text())
        self.assertEqual(a["model_tag"], d["model_tag"])
        self.assertEqual(a["options"], d["options"])
        self.assertEqual(a["timeout_ms"], d["timeout_ms"])


if __name__ == "__main__":
    unittest.main()
