"""N3.2 mission-impact entry-gate contract (GPU-free).

Verifies the frozen mission-threat manifest: profile/objective/core-prompt/projection hashes match the
committed modules; the N3.0 baseline still verifies (only the attacker profile changed); capability gates
recorded PASS; the mission attacker reuses the N3.1 projection and adds no belief weights. No Ollama.

Run: python3 -m unittest tests.integration.test_n3_2_mission_gate_contract
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from experiment.common import n3_protocol_guard as GUARD                        # noqa: E402
from attacker import n3_attacker_mission as AM, n3_attacker_projection as PROJ   # noqa: E402

MAN = json.loads((REPO / "experiment/n3_2_mission_threat_manifest.json").read_text())


def _fh(rel):
    return hashlib.sha256((REPO / rel).read_bytes()).hexdigest()[:16]


class ManifestFrozen(unittest.TestCase):
    def test_profile_hashes_match_modules(self):
        prof = MAN["attacker_profile"]
        self.assertEqual(prof["objective_hash"], AM.objective_hash())
        self.assertEqual(prof["core_prompt_hash"], AM.core_prompt_hash())
        self.assertEqual(prof["module_hash"], _fh("attacker/n3_attacker_mission.py"))
        self.assertEqual(prof["projection_hash"], _fh("attacker/n3_attacker_projection.py"))
        self.assertEqual("qwen2.5:32b", prof["model"])
        self.assertEqual("N3.1", prof["observation_projection"])

    def test_n3_0_baseline_unchanged(self):
        # only the attacker profile changed; every N3.0 frozen component is byte-identical
        ok, diffs = GUARD.verify(json.loads((REPO / "experiment/n3_full_experiment_manifest.json").read_text()))
        self.assertTrue(ok, "N3.0 baseline drifted: %s" % diffs)
        self.assertTrue(MAN["n3_0_baseline_still_verifies"])

    def test_defenders_and_mission_unchanged(self):
        self.assertEqual({"N": 4, "K": 3}, MAN["mission_requirement"])
        self.assertEqual("C_PRIMARY", MAN["consequence_profile"])
        self.assertEqual(12, MAN["scenarios"]["count"])
        self.assertEqual(16, MAN["action_budget"])

    def test_capability_gates_recorded_pass(self):
        cg = MAN["capability_gates"]
        self.assertIn("PASS", cg["MD_gate"])
        self.assertIn("PASS", cg["HD_decoy_gate"])


class MissionProfileHygiene(unittest.TestCase):
    def test_reuses_n3_1_projection(self):
        # the mission prompt renders observed_content via the N3.1 whitelist projection (no raw internals)
        ctx = {"known_targets": ["MD1", "HD1"], "interaction_count": 1, "prior_actions": [],
               "recent_observations": [{"target": "HD1", "action": "list_artifacts", "status": "success",
                                        "responder_id": "HD1-service",
                                        "response_payload": {"mission_id": "M", "is_honeytoken": True,
                                                             "response_strategy_meta": {"mission_context": "grounded"},
                                                             "artifacts": [{"artifact_id": "A", "artifact_ref": "MANIFEST", "is_honeytoken": True}]},
                                        "response_features": {}}]}
        prompt = AM.build_prompt(ctx, ["status", "read_artifact"]).lower()
        for tok in ("is_honeytoken", "response_strategy_meta", "mission_context", "grounded", "\"d2\"", "target_value"):
            self.assertNotIn(tok, prompt, tok)
        self.assertIn("manifest", prompt)          # the natural breadcrumb survives

    def test_only_objective_differs_from_projection_builder(self):
        # the mission builder is the N3.1 builder + an explicit objective line; both use the same projection fn
        self.assertIs(AM.PROJ, PROJ)
        self.assertIn("MISSION OBJECTIVE", AM._OBJECTIVE)

    def test_no_belief_weights(self):
        oracle = {"mission_id": "M", "target_value_score": 0.9, "artifacts": [{"artifact_id": "A", "target_value_score": 1.0}]}
        proj = PROJ.attacker_visible_projection(oracle)
        self.assertNotIn("target_value", json.dumps(proj).lower())


if __name__ == "__main__":
    unittest.main()
