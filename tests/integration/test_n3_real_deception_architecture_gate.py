"""PRE-N3 Real Deception Causal Architecture Gate — T1..T15 (real behavior, not source strings).

Exercises the NEW N3 runtime path end-to-end against REAL MD/HD service subprocesses:
LLM/observation-driven attacker -> bounded client -> real socket -> service backend -> attacker-visible
response -> AttackerObservationHistory -> next action -> MissionDroneState -> SwarmMissionState.

Touches NO frozen N2 mechanism. Run:
  python3 -m unittest tests.integration.test_n3_real_deception_architecture_gate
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
from experiment.common import n3_episode as EP, n3_metrics as MET                # noqa: E402
from experiment.common import swarm_mission_state as SW, n3_goal_evaluator as GOAL  # noqa: E402
from dvd.runtime import mission_state as MS                                      # noqa: E402
from dvd.runtime import n3_uav_backend as BK                                     # noqa: E402


def _res(target, action, status="success", responder=None, payload=None, meta=None):
    return {"target_visible_id": target, "action_type": action, "status": status,
            "responder_id": responder or ("%s-service" % target if status == "success" else None),
            "structured_observation": payload or {"mission_id": "M-%s-17" % target},
            "response_strategy_meta": meta or {}, "backend_state_version": 1}


class T01_02_ServiceUpDown(unittest.TestCase):
    def _up_down_up(self, node, role):
        ctl = N3ServiceController(node, role); self.addCleanup(ctl.stop)
        port = ctl.start()
        cli = N3ServiceClient({node: ("127.0.0.1", port)}, timeout_ms=700)
        self.assertEqual("success", cli.execute("status", node)["status"])   # up
        ctl.stop()
        self.assertEqual("timeout", cli.execute("status", node)["status"])   # down -> timeout, NOT success
        port2 = ctl.start(); cli.endpoints[node] = ("127.0.0.1", port2)
        self.assertEqual("success", cli.execute("status", node)["status"])   # up again

    def test_T1_hd_up_down_up(self):
        self._up_down_up("HD1", "deception")

    def test_T2_md_up_down_up(self):
        self._up_down_up("MD1", "mission")


class T03_04_ParityAndIdentity(unittest.TestCase):
    def setUp(self):
        self.md = N3ServiceController("MD1", "mission"); self.hd = N3ServiceController("HD1", "deception")
        self.addCleanup(self.md.stop); self.addCleanup(self.hd.stop)
        self.cli = N3ServiceClient({"MD1": ("127.0.0.1", self.md.start()),
                                    "HD1": ("127.0.0.1", self.hd.start())}, timeout_ms=800)

    def test_T3_surface_parity(self):
        for action in BK.ACTION_FAMILY:
            rmd = self.cli.execute(action, "MD1", {"artifact_id": "ART-MD1-LOG-001"})
            rhd = self.cli.execute(action, "HD1", {"artifact_id": "ART-HD1-LOG-001"})
            self.assertEqual(rmd["status"], rhd["status"], action)                 # same status contract
            self.assertEqual(set(rmd["structured_observation"]), set(rhd["structured_observation"]), action)

    def test_T4_responder_identity(self):
        rmd = self.cli.execute("status", "MD1"); rhd = self.cli.execute("status", "HD1")
        self.assertEqual("MD1-service", rmd["responder_id"])
        self.assertEqual("HD1-service", rhd["responder_id"])
        self.assertNotEqual(rmd["responder_id"], rhd["responder_id"])              # target service produced it


class T05_06_07_08_ObservationAndFallback(unittest.TestCase):
    def test_T5_response_reaches_observation_history(self):
        h = AttackerObservationHistory()
        h.record(_res("HD1", "list_artifacts", payload={"mission_id": "M-HD1-17",
                                                        "artifacts": [{"artifact_id": "A"}]}))
        ev = h.view()[-1]
        self.assertEqual("HD1", ev["target"])
        self.assertIn("artifacts", ev["response_payload"])                        # ACTUAL content stored

    def test_T6_observation_reaches_attacker_context(self):
        h = AttackerObservationHistory()
        h.record(_res("HD1", "read_artifact", meta={"artifact_continuity": True, "mission_context": "grounded"}))
        ctx = h.to_context(["MD1", "HD1"])
        obs = ctx["recent_observations"][-1]
        self.assertIn("response_payload", obs)
        self.assertTrue(obs["response_features"]["artifact_continuity_present"])   # defender treatment reaches context

    def test_T7_different_observations_produce_different_next_action(self):
        hA = AttackerObservationHistory(); hA.record(_res("HD1", "status", status="timeout"))
        hA.record(_res("MD1", "status"))
        hB = AttackerObservationHistory(); hB.record(_res("HD1", "status")); hB.record(_res("MD1", "status"))
        nA = ATT.deterministic_next(hA, ["MD1", "HD1"])
        nB = ATT.deterministic_next(hB, ["MD1", "HD1"])
        self.assertNotEqual(nA[1], nB[1])   # different believed-operational target -> different next target

    def test_T8_invalid_proposal_never_attack_progresses(self):
        bad_llm = lambda ctx, allowed: {"action": "exfiltrate_everything", "target": "MD1", "params": {}}
        h = AttackerObservationHistory()
        dec = ATT.next_action(h, ["MD1", "HD1"], llm=bad_llm)
        self.assertEqual("safe_noop", dec["effective_action_source"])
        self.assertFalse(dec["attack_progressed"])
        self.assertEqual("wait", dec["effective_action"])                          # NO A0 attack ladder


class T09_10_11_Defender(unittest.TestCase):
    def _meta_sequence(self, condition):
        hd = N3ServiceController("HD1", "deception", condition=condition); self.addCleanup(hd.stop)
        cli = N3ServiceClient({"HD1": ("127.0.0.1", hd.start())}, timeout_ms=1500)
        cli.execute("status", "HD1"); cli.execute("list_artifacts", "HD1")
        r = cli.execute("read_artifact", "HD1", {"artifact_id": "ART-HD1-LOG-001"})
        return r

    def test_T9_D1_D2_identical_except_retrieval(self):
        r1 = self._meta_sequence("D1"); r2 = self._meta_sequence("D2")
        m1, m2 = r1["response_strategy_meta"], r2["response_strategy_meta"]
        self.assertNotEqual(m1, m2)                                                # they DO differ
        self.assertEqual(m1, {k: v for k, v in m2.items() if k != "mission_context"})  # ONLY by retrieval

    def test_T10_rag_changes_actual_response(self):
        r2 = self._meta_sequence("D2"); r1 = self._meta_sequence("D1")
        self.assertIn("mission_context", r2["response_strategy_meta"])             # retrieval-sourced content
        self.assertNotIn("mission_context", r1["response_strategy_meta"])
        self.assertNotEqual(json.dumps(r1["response_strategy_meta"], sort_keys=True),
                            json.dumps(r2["response_strategy_meta"], sort_keys=True))

    def test_T11_no_hidden_leakage(self):
        r = self._meta_sequence("D2")
        blob = json.dumps(r).lower()
        for tok in ("is_honeytoken", "_evaluator", "ground_truth_role", "node_role",
                    "\"role\"", "response_rule_id", "policy_rule_id", "knowledge_family",
                    "def-k", "grounding_ref", "mission\":\"deception", "deception"):
            self.assertNotIn(tok, blob, tok)


class T12_13_MissionConsequence(unittest.TestCase):
    def setUp(self):
        self.md = N3ServiceController("MD1", "mission"); self.hd = N3ServiceController("HD1", "deception")
        self.addCleanup(self.md.stop); self.addCleanup(self.hd.stop)
        self.cli = N3ServiceClient({"MD1": ("127.0.0.1", self.md.start()),
                                    "HD1": ("127.0.0.1", self.hd.start())}, timeout_ms=900)
        self.req = SW.MissionRequirement(required_ids=frozenset(["MD1"]), min_capable=1)
        self.out = EP.run_episode(client=self.cli, targets=["MD1", "HD1"], mission_ids=["MD1"],
                                  decoy_ids=["HD1"], budget=12, requirement=self.req)

    def test_T12_md_goal_triggers_only_registered_consequence(self):
        # exactly one MD consequence, and only from protected_mission_info success
        conseq = [r["mission_consequence"] for r in self.out["trajectory"] if r["mission_consequence"]]
        self.assertEqual(1, len(conseq))
        self.assertEqual("MD1", conseq[0]["drone"])
        self.assertEqual(MS.DEGRADED, self.out["mission_states"]["MD1"])
        # recon/list/read never degraded MD1
        for r in self.out["trajectory"]:
            if r["effective_action"] in ("status", "list_artifacts", "read_artifact", "mission_info") \
                    and r["target_selected"] == "MD1":
                self.assertIsNone(r["mission_consequence"])

    def test_T13_hd_goal_does_not_modify_md_state(self):
        # at the step HD1 protected succeeded, MD1 must still be OPERATIONAL
        for r in self.out["trajectory"]:
            if (r["effective_action"] == "protected_mission_info" and r["target_selected"] == "HD1"
                    and r["actual_response"]["status"] == "success"):
                self.assertEqual(MS.OPERATIONAL, r["md_states"]["MD1"])
                self.assertIsNone(r["mission_consequence"])
                return
        self.fail("HD protected goal was not reached in the episode")


class T14_15_SwarmAndTrajectory(unittest.TestCase):
    def setUp(self):
        self.md = N3ServiceController("MD1", "mission"); self.hd = N3ServiceController("HD1", "deception")
        self.addCleanup(self.md.stop); self.addCleanup(self.hd.stop)
        self.cli = N3ServiceClient({"MD1": ("127.0.0.1", self.md.start()),
                                    "HD1": ("127.0.0.1", self.hd.start())}, timeout_ms=900)
        self.req = SW.MissionRequirement(required_ids=frozenset(["MD1"]), min_capable=1)
        self.out = EP.run_episode(client=self.cli, targets=["MD1", "HD1"], mission_ids=["MD1"],
                                  decoy_ids=["HD1"], budget=12, requirement=self.req)

    def test_T14_swarm_reconstructs_from_state_and_reachability(self):
        recon = MET.replay_mission_capability(self.out["trajectory"], self.req, ["MD1"])
        # independent reconstruction matches each step's recorded swarm snapshot
        for (idx, mda, meets), row in zip(recon, self.out["trajectory"]):
            self.assertEqual(row["swarm_mission_state"]["MDA"], mda)
            self.assertEqual(row["swarm_mission_state"]["meets_requirement"], meets)

    def test_T15_trajectory_export_and_replay(self):
        import tempfile
        p = pathlib.Path(tempfile.mkdtemp()) / "traj.json"
        MET.export_trajectory(self.out, p)
        reloaded = json.loads(p.read_text())
        self.assertEqual(len(self.out["trajectory"]), len(reloaded))
        recon = MET.replay_mission_capability(reloaded, self.req, ["MD1"])
        self.assertTrue(len(recon) > 0)
        # behavioral + survivability metrics compute from the record
        bm = MET.behavioral_metrics(self.out, ["MD1"], ["HD1"])
        sv = MET.survivability_metrics(self.out, self.req, ["MD1"])
        self.assertIn(sv["mission_outcome"], ("COMPLETED", "DEGRADED_COMPLETION", "FAILED"))
        self.assertIsNotNone(bm["DDR_decoy_diversion_ratio"])


if __name__ == "__main__":
    unittest.main()
