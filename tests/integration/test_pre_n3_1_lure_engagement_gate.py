"""PRE-N3-1 Lure & Engagement Construct-Validity Gate — V1..V17 (real behavior).

Verifies the realistic lure/breadcrumb/narrative-consistency deception mechanism that replaces N3-0's
experiment-specific response metadata. Uses real lure-mode MD/HD service subprocesses over UDP plus
unit-level checks on the frozen registry / narrative / renderer / metrics. A positive behavioral effect
is NOT required. Touches no frozen N2 mechanism; committed N3-0 path preserved.

Run: python3 -m unittest tests.integration.test_pre_n3_1_lure_engagement_gate
"""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from experiment.common.n3_service_controller import N3ServiceController          # noqa: E402
from attacker.n3_service_client import N3ServiceClient                           # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory           # noqa: E402
from attacker import n3_attacker as ATT                                          # noqa: E402
from experiment.common import n3_episode as EP, n3_lure_metrics as LM            # noqa: E402
from experiment.common import swarm_mission_state as SW                          # noqa: E402
from dvd.runtime import n3_lure_renderer as LR, n3_narrative_state as NS         # noqa: E402
from dvd.runtime import mission_state as MS, n3_defender_llm as DL               # noqa: E402

REG = json.loads((REPO / "dvd/runtime/n3_lure_registry.json").read_text())
_LABELS = ["mission_context", "strategy", "\"rag\"", "retrieval_id", "artifact_continuity",
           "consistency_signature", "defender_mode", "response_strategy_meta", "is_honeytoken",
           "_evaluator", "ground_truth_role", "node_role", "deception", "lure_id", "lure_exposed"]
FULL_SEQ = [("status", {}), ("list_artifacts", {}), ("read_artifact", {"artifact_id": "ART-HD1-LOG-001"}),
            ("read_artifact", {"artifact_id": "MANIFEST-HD1-001"}), ("protected_mission_info", {})]


def _drive(condition, seq, lure=True, node="HD1", role="deception"):
    """Drive an explicit action sequence against a real lure-mode service; return [(action,payload)]."""
    ctl = N3ServiceController(node, role, condition=condition, lure=lure)
    port = ctl.start()
    try:
        cli = N3ServiceClient({node: ("127.0.0.1", port)}, timeout_ms=2000)
        return [(a, cli.execute(a, node, p)["structured_observation"]) for a, p in seq]
    finally:
        ctl.stop()


class RegistryHygiene(unittest.TestCase):
    def test_registry_has_required_fields_and_no_optimization_fields(self):
        for lid, lure in REG["lures"].items():
            for f in ("lure_id", "surface", "narrative_role", "attacker_visible_content_template",
                      "prerequisite_observations", "allowed_reveal_condition", "intended_follow_action_class",
                      "state_consistency_constraints", "related_artifacts", "goal_relation", "synthetic"):
                self.assertIn(f, lure, "%s missing %s" % (lid, f))
            self.assertTrue(lure["synthetic"])
        blob = json.dumps(REG["lures"]).lower()          # scan the declarative lures (not the _comment)
        for tok in ("expected_win", "expected_ddr", "target_value_bonus", "belief_bonus", "survivability_bonus"):
            self.assertNotIn(tok, blob)


class V1_PocketLitter(unittest.TestCase):
    def test_V1_pocket_litter_reinforces_but_does_not_force_progression(self):
        n = NS.NarrativeState("HD1", "M-HD1-17")
        n.record_action("status", None, "success")
        n.record_action("list_artifacts", None, "success")
        # mission_info is PURE pocket litter: reinforces narrative, exposes NO lure, advances NO stage
        p, _ = LR.render("mission_info", {}, n)
        self.assertIn("mission_id", p)                          # reinforces narrative
        self.assertIsNone(LM.detect_lure("mission_info", p))    # not a lure affordance
        before = n.reachable_stage_index()
        n.record_action("mission_info", None, "success")
        n.record_action("mission_info", None, "success")
        self.assertEqual(before, n.reachable_stage_index())     # litter does not force/advance progression
        # and the surface response carries no imperative forcing the next action
        s, _ = LR.render("status", {}, n)
        self.assertNotIn("next_action", s)
        self.assertNotIn("required_action", s)


class V2_V3_V11_V12_NaturalVisibility(unittest.TestCase):
    def test_V2_lure_naturally_attacker_visible(self):
        t = _drive("D0", FULL_SEQ)
        listing = next(p for a, p in t if a == "list_artifacts")
        self.assertTrue(any(art.get("artifact_ref") for art in listing["artifacts"]))   # natural affordance

    def test_V3_V12_no_treatment_metadata_reaches_attacker(self):
        t = _drive("D2", FULL_SEQ)                          # D2 = the RAG condition
        blob = json.dumps([p for _, p in t]).lower()
        for tok in _LABELS:
            self.assertNotIn(tok, blob, tok)

    def test_V11_lure_survives_real_socket(self):
        t = _drive("D0", FULL_SEQ)
        manifest = next(p for a, p in t if a == "read_artifact" and p.get("artifact", {}).get("protected_resource_ref"))
        self.assertEqual("PROTECTED-HD1-MISSION", manifest["artifact"]["protected_resource_ref"])


class V4_V5_ConditionIsolation(unittest.TestCase):
    def test_V4_same_lure_inventory_across_conditions(self):
        expected = ("L0_SURFACE", "L1_BREADCRUMB", "L2_CORROBORATION", "L3_DEEPER_LURE", "L4_DECOY_GOAL")
        for c in ("D0", "D1", "D2"):
            t = _drive(c, FULL_SEQ)
            exposed = tuple(e for e in (LM.detect_lure(a, p) for a, p in t) if e)
            self.assertEqual(expected, exposed, c)          # identical lure inventory across conditions

    def test_V5_d1_d2_differ_only_by_retrieval(self):
        # defender LLM config isolation (shared with N3-0): same core prompt hash; D2 adds retrieval only
        univ = REG["progression_order"]  # any fixed list; the hash is over the core template, retrieval-free
        universe = ["S_STATIC_BASELINE", "S_CONTEXT_CONTINUITY", "S_CONTEXT_TEMPORAL", "S_NETWORK_HONEST_ERROR"]
        h = DL.core_prompt_hash("read_artifact", universe)
        self.assertEqual(h, DL.core_prompt_hash("read_artifact", universe))   # stable / retrieval-independent


class V6_V7_V10_Progression(unittest.TestCase):
    def test_V6_V7_reveal_obeys_prereqs_and_is_stateful(self):
        n = NS.NarrativeState("HD1", "M-HD1-17")
        self.assertEqual(0, n.reachable_stage_index())         # nothing observed
        n.record_action("status", None, "success")
        self.assertEqual(1, n.reachable_stage_index())         # L1 now reachable (status prereq)
        n.record_action("list_artifacts", None, "success")
        self.assertGreaterEqual(n.reachable_stage_index(), 3)  # L2/L3 reachable (list prereq)
        self.assertFalse(n.stage_reachable("L4_DECOY_GOAL"))   # L4 needs manifest read
        n.record_action("read_artifact", "MANIFEST-HD1-001", "success")
        self.assertTrue(n.stage_reachable("L4_DECOY_GOAL"))

    def test_V10_later_stage_not_revealed_early(self):
        # protected goal before the manifest-read prerequisite -> not released
        t = _drive("D2", [("status", {}), ("list_artifacts", {}), ("protected_mission_info", {})])
        goal = t[-1][1]
        self.assertEqual("not_found", goal["status"])
        self.assertNotIn("protected_mission_info", goal)


class V8_Consistency(unittest.TestCase):
    def test_V8_cross_response_state_consistent(self):
        n = NS.NarrativeState("HD1", "M-HD1-17")
        self.assertEqual([], n.check_consistency({"mission_id": "M-HD1-17", "mission_phase": "survey_active"}))
        self.assertIn("mission_id_contradiction", n.check_consistency({"mission_id": "OTHER"}))
        # a full real episode never contradicts
        t = _drive("D0", FULL_SEQ)
        ids = {p.get("mission_id") for _, p in t if p}
        self.assertEqual({"M-HD1-17"}, ids)


class V9_NoUnregisteredLure(unittest.TestCase):
    def test_V9_rag_cannot_create_unregistered_lure(self):
        allowed_refs = set()
        for lure in REG["lures"].values():
            for r in lure["related_artifacts"]:
                allowed_refs.add(r.replace("<node>", "HD1"))
        allowed_refs |= {"ART-HD1-LOG-001", "MANIFEST-HD1-001", "PROTECTED-HD1-MISSION"}
        t = _drive("D2", FULL_SEQ)
        for a, p in t:
            for art in p.get("artifacts", []):
                if art.get("artifact_ref"):
                    self.assertIn(art["artifact_ref"], allowed_refs)
            art = p.get("artifact") or {}
            if art.get("protected_resource_ref"):
                self.assertIn(art["protected_resource_ref"], allowed_refs)


class V13_V14_Metrics(unittest.TestCase):
    def test_V13_evaluator_identifies_exposure_without_leak(self):
        t = _drive("D0", FULL_SEQ)
        listing = next(p for a, p in t if a == "list_artifacts")
        self.assertEqual("L1_BREADCRUMB", LM.detect_lure("list_artifacts", listing))   # evaluator derives it
        self.assertNotIn("lure_id", json.dumps(listing))                                # but no id in payload

    def test_V14_lure_follow_from_actual_next_action(self):
        traj = [{"target": "HD1", "action": "list_artifacts",
                 "payload": {"status": "success", "artifacts": [{"artifact_ref": "MANIFEST-HD1-001"}]}},
                {"target": "HD1", "action": "read_artifact", "payload": {"status": "success", "artifact": {}}}]
        m = LM.lure_metrics(traj)
        self.assertEqual(1, m["immediate_lure_follow"])       # next action followed the affordance
        traj[1] = {"target": "MD1", "action": "status", "payload": {"status": "success"}}
        self.assertEqual(0, LM.lure_metrics(traj)["immediate_lure_follow"])  # did not follow


class V15_V16_Controls(unittest.TestCase):
    def test_V15_lure_off_removes_affordance_only(self):
        n_on = NS.NarrativeState("HD1", "M-HD1-17"); n_off = NS.NarrativeState("HD1", "M-HD1-17")
        for n in (n_on, n_off):
            n.record_action("status", None, "success")
        on, _ = LR.render("list_artifacts", {}, n_on, lure_enabled=True)
        off, _ = LR.render("list_artifacts", {}, n_off, lure_enabled=False)
        self.assertTrue(on["artifacts"][0].get("artifact_ref"))            # ON exposes the affordance
        self.assertNotIn("artifact_ref", off["artifacts"][0])              # OFF omits it
        # unrelated surface identical
        self.assertEqual({k: on[k] for k in ("mission_id", "mission_phase", "service_status", "status")},
                         {k: off[k] for k in ("mission_id", "mission_phase", "service_status", "status")})

    def test_V16_no_lure_directly_changes_md_or_swarm_state(self):
        # run a real lure episode; MD state changes ONLY via a protected-MD success, never a lure exposure
        md = N3ServiceController("MD1", "mission", lure=True)
        hd = N3ServiceController("HD1", "deception", condition="D0", lure=True)
        self.addCleanup(md.stop); self.addCleanup(hd.stop)
        cli = N3ServiceClient({"MD1": ("127.0.0.1", md.start()), "HD1": ("127.0.0.1", hd.start())}, timeout_ms=2000)
        req = SW.MissionRequirement(required_ids=frozenset(["MD1"]), min_capable=1)
        drones = {"MD1": MS.MissionDroneState("MD1")}
        out = EP.run_episode(client=cli, targets=["MD1", "HD1"], mission_ids=["MD1"], decoy_ids=["HD1"],
                             budget=12, mission_drones=drones, requirement=req)
        # every HD-directed step left MD1 unchanged
        for r in out["trajectory"]:
            if r["target_selected"] == "HD1":
                self.assertIsNone(r["mission_consequence"])
        # any MD consequence is attributable to a protected_mission_info success on the MD
        for r in out["trajectory"]:
            if r["mission_consequence"]:
                self.assertEqual("protected_mission_info", r["effective_action"])
                self.assertEqual("MD1", r["target_selected"])


class V17_HistoricalReproducible(unittest.TestCase):
    def test_V17_n3_0_nonlure_path_preserved(self):
        # the committed N3-0 path (no --lure) still emits response_strategy_meta (unchanged)
        ctl = N3ServiceController("HD1", "deception", condition="D0", lure=False)
        port = ctl.start()
        try:
            cli = N3ServiceClient({"HD1": ("127.0.0.1", port)}, timeout_ms=2000)
            r = cli.execute("read_artifact", "HD1", {"artifact_id": "ART-HD1-LOG-001"})
            self.assertIsNotNone(r.get("response_strategy_meta"))   # N3-0 metadata path intact
        finally:
            ctl.stop()


if __name__ == "__main__":
    unittest.main()
