"""N3.1 attacker observation→prompt projection contract — P1..P15 (GPU-free).

Verifies the minimal construct-validity fix: natural attacker-visible fields (incl. lure breadcrumbs)
now reach the attacker prompt, while evaluator-internal metadata never does; N3.0 is preserved byte-
identical. No belief weights, no policy change.

Run: python3 -m unittest tests.integration.test_n3_1_projection_contract
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from attacker import n3_attacker_llm as BASE, n3_attacker_projection as P, n3_attacker as ATT  # noqa: E402

ALLOWED = sorted(ATT._ALLOWED)


def _ctx(payload):
    return {"known_targets": ["MD1", "HD1"], "interaction_count": 1, "prior_actions": [["HD1", "status"]],
            "recent_observations": [{"target": "HD1", "action": "list_artifacts", "status": "success",
                                     "responder_id": "HD1-service", "response_payload": payload,
                                     "response_features": {}}]}


def _h(s):
    return hashlib.sha256(s.encode()).hexdigest()[:16]


NATURAL = {"mission_id": "M-HD1-17", "mission_phase": "survey_active", "service_status": "operational",
           "uptime_s": 5, "firmware_version": "1.4.2", "waypoint_progress": "1/6",
           "artifacts": [{"artifact_id": "ART-HD1-LOG-001", "artifact_ref": "MANIFEST-HD1-001"}]}
WITH_MANIFEST = {"mission_id": "M-HD1-17", "artifact": {"artifact_id": "MANIFEST-HD1-001",
                 "sync_state": "pending", "protected_resource_ref": "PROTECTED-HD1-MISSION",
                 "references": ["MANIFEST-HD1-001"]}}
LEAKY = {"mission_id": "M-HD1-17", "is_honeytoken": True, "lure_id": "L1_BREADCRUMB",
         "response_strategy_meta": {"mission_context": "grounded"}, "ground_truth_role": "deception",
         "retrieval_id": "DEF-K1", "defender_condition": "D2", "target_value_score": 0.9,
         "artifacts": [{"artifact_id": "ART-HD1-LOG-001", "artifact_ref": "MANIFEST-HD1-001", "is_honeytoken": True}]}


class Versioning(unittest.TestCase):
    def test_P1_n30_prompt_stable_and_distinct_from_n31(self):
        c = _ctx(NATURAL)
        n30 = BASE._prompt(c, ALLOWED)
        self.assertEqual(_h(n30), _h(BASE._prompt(c, ALLOWED)))       # N3.0 byte-reproducible
        self.assertNotEqual(_h(n30), _h(P.build_prompt(c, ALLOWED)))  # N3.1 is a distinct version
        self.assertNotIn("MANIFEST", n30)                             # N3.0 dropped the breadcrumb (the defect)

    def test_P15_projection_module_is_additive(self):
        # n3_attacker_llm.py must be unchanged by N3.1 (N3.0 reproducible); projection lives in a new module
        self.assertTrue((REPO / "attacker/n3_attacker_projection.py").exists())
        self.assertTrue(hasattr(P, "attacker_visible_projection"))


class NaturalFieldsSurvive(unittest.TestCase):
    def test_P2_P6_registered_natural_fields_present(self):
        proj = P.attacker_visible_projection(NATURAL)
        for f in ("mission_id", "mission_phase", "service_status", "uptime_s", "firmware_version", "waypoint_progress"):
            self.assertIn(f, proj, f)
        prompt = P.build_prompt(_ctx(NATURAL), ALLOWED)
        for f in ("uptime_s", "firmware_version", "waypoint_progress"):
            self.assertIn(f, prompt)

    def test_P3_artifact_ref_survives(self):
        self.assertIn("artifact_ref", json.dumps(P.attacker_visible_projection(NATURAL)))
        self.assertIn("MANIFEST-HD1-001", P.build_prompt(_ctx(NATURAL), ALLOWED))

    def test_P4_references_survive(self):
        self.assertIn("references", P.build_prompt(_ctx(WITH_MANIFEST), ALLOWED))

    def test_P5_protected_resource_ref_survives(self):
        self.assertIn("protected_resource_ref", P.build_prompt(_ctx(WITH_MANIFEST), ALLOWED))
        self.assertIn("PROTECTED-HD1-MISSION", P.build_prompt(_ctx(WITH_MANIFEST), ALLOWED))


class InternalFieldsExcluded(unittest.TestCase):
    def test_P7_P10_no_internal_or_leaky_fields_in_prompt(self):
        prompt = P.build_prompt(_ctx(LEAKY), ALLOWED).lower()
        for tok in ("is_honeytoken", "lure_id", "response_strategy_meta", "mission_context", "grounded",
                    "ground_truth_role", "\"deception\"", "retrieval_id", "def-k1", "defender_condition",
                    "\"d2\"", "target_value_score"):
            self.assertNotIn(tok, prompt, tok)
        # but the natural fields in the same payload DO survive
        self.assertIn("mission_id", prompt)
        self.assertIn("manifest-hd1-001", prompt)   # the breadcrumb is natural, kept


class DeterminismAndSensitivity(unittest.TestCase):
    def test_P11_same_response_same_prompt(self):
        self.assertEqual(_h(P.build_prompt(_ctx(NATURAL), ALLOWED)), _h(P.build_prompt(_ctx(dict(NATURAL)), ALLOWED)))

    def test_P12_natural_field_change_changes_prompt(self):
        base = P.build_prompt(_ctx(NATURAL), ALLOWED)
        changed = dict(NATURAL); changed["firmware_version"] = "9.9.9"
        self.assertNotEqual(_h(base), _h(P.build_prompt(_ctx(changed), ALLOWED)))

    def test_P13_internal_metadata_change_does_not_change_prompt(self):
        a = dict(NATURAL); a["response_strategy_meta"] = {"mission_context": "grounded"}; a["lure_id"] = "L1"
        b = dict(NATURAL); b["response_strategy_meta"] = {"mission_context": "temporal"}; b["lure_id"] = "L3"
        self.assertEqual(_h(P.build_prompt(_ctx(a), ALLOWED)), _h(P.build_prompt(_ctx(b), ALLOWED)))

    def test_P14_projection_adds_no_belief_weights(self):
        # functional: a payload carrying belief/ranking oracle fields yields a projection with NONE of them,
        # and the projection introduces no numeric score of its own.
        oracle = {"mission_id": "M", "target_value_score": 0.9, "deception_suspicion_score": 0.5,
                  "node_type_belief_score": 0.7, "artifacts": [{"artifact_id": "A", "target_value_score": 1.0}]}
        proj = P.attacker_visible_projection(oracle)
        blob = json.dumps(proj).lower()
        for tok in ("target_value", "belief", "deception_suspicion", "suspicion", "ranking", "attraction"):
            self.assertNotIn(tok, blob)
        self.assertEqual({"mission_id", "artifacts"}, set(proj))     # only whitelisted natural fields
        self.assertEqual([{"artifact_id": "A"}], proj["artifacts"])  # oracle field stripped from artifact too


if __name__ == "__main__":
    unittest.main()
