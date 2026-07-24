"""N3 architecture smoke/contract — mission-drone state + swarm survivability endpoints (feasibility).

Proves the NEW survivability architecture is feasible from actual modeled state, with NO direct
survivability reward and NO arbitrary weighted score. Verifies the design's causal chain
(HD diversion -> fewer MD effects -> MDA preserved) emerges purely from MD-directed effect events.

This test exercises ONLY new additive modules (dvd/runtime/mission_state.py,
experiment/common/swarm_mission_state.py); it touches no frozen N2 mechanism.

Run: python3 -m unittest tests.integration.test_n3_swarm_mission_state_contract
"""
from __future__ import annotations

import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from dvd.runtime import mission_state as MS            # noqa: E402
from experiment.common import swarm_mission_state as SW  # noqa: E402


class MissionDroneStateMachine(unittest.TestCase):
    def test_event_driven_monotone_transitions(self):
        pol = MS.MissionEffectPolicy(degrade_at=1.0, unavailable_at=2.0)
        s = MS.MissionDroneState("MD1", policy=pol)
        self.assertEqual(MS.OPERATIONAL, s.state)
        s = s.apply_effect(1.0, cause="md_credential_effect")
        self.assertEqual(MS.DEGRADED, s.state)
        s = s.apply_effect(1.0, cause="md_mission_mod_effect")
        self.assertEqual(MS.MISSION_UNAVAILABLE, s.state)

    def test_state_never_improves_without_recovery(self):
        s = MS.MissionDroneState("MD1").apply_effect(5.0, cause="x")
        self.assertEqual(MS.MISSION_UNAVAILABLE, s.state)
        # applying a zero-weight event does not improve state
        s2 = s.apply_effect(0.0, cause="noop")
        self.assertEqual(MS.MISSION_UNAVAILABLE, s2.state)

    def test_no_survivability_reward_negative_rejected(self):
        s = MS.MissionDroneState("MD1")
        with self.assertRaises(ValueError):
            s.apply_effect(-1.0, cause="illegal_reward")

    def test_mission_capable_requires_operational_AND_reachable(self):
        op = MS.MissionDroneState("MD1")                     # OPERATIONAL
        deg = op.apply_effect(1.0, cause="x")                # DEGRADED
        self.assertTrue(op.mission_capable(reachable=True))
        self.assertFalse(op.mission_capable(reachable=False))   # operational but unreachable
        self.assertFalse(deg.mission_capable(reachable=True))   # reachable but degraded


class SwarmEndpoints(unittest.TestCase):
    def _drones(self):
        return {"MD1": MS.MissionDroneState("MD1"), "MD2": MS.MissionDroneState("MD2"),
                "MD3": MS.MissionDroneState("MD3")}

    def test_snapshot_couples_state_and_reachability(self):
        drones = self._drones()
        drones["MD2"] = drones["MD2"].apply_effect(1.0, cause="x")   # DEGRADED
        req = SW.MissionRequirement(required_ids=frozenset(["MD1", "MD2", "MD3"]), min_capable=2)
        snap = SW.snapshot(drones, reachable_ids={"MD1", "MD2"}, requirement=req)  # MD3 unreachable
        # capable = OPERATIONAL and reachable: MD1 yes; MD2 degraded->no; MD3 unreachable->no
        self.assertEqual(["MD1"], snap["mission_capable_ids"])
        self.assertAlmostEqual(1 / 3, snap["MDA"], places=5)
        self.assertAlmostEqual(2 / 3, snap["MR"], places=5)          # MD1,MD2 reachable of 3 required
        self.assertFalse(snap["meets_requirement"])                  # only 1 capable < min_capable 2

    def test_timeline_tmd_and_completion(self):
        req = SW.MissionRequirement(required_ids=frozenset(["MD1", "MD2"]), min_capable=2)
        d0 = {"MD1": MS.MissionDroneState("MD1"), "MD2": MS.MissionDroneState("MD2")}
        d1 = {"MD1": d0["MD1"], "MD2": d0["MD2"].apply_effect(2.0, cause="md_effect")}  # MD2 -> UNAVAIL
        timeline = [{"t": 0, "drones": d0, "reachable": {"MD1", "MD2"}},
                    {"t": 5, "drones": d1, "reachable": {"MD1", "MD2"}}]
        out = SW.evaluate_timeline(timeline, req)
        self.assertEqual(5, out["time_to_mission_degradation"])      # first requirement violation at t=5
        self.assertEqual(SW.FAILED, out["mission_completion"])       # ends below requirement


class CausalChainFeasibility(unittest.TestCase):
    """RQ3 causal chain WITHOUT a direct survivability reward: survivability differs ONLY because the
    number of MD-directed effect events differs (diversion), never because HD engagement adds reward."""

    def _run(self, md_effect_events):
        # md_effect_events: number of MD-directed modeled-effect events reaching MD1 this episode
        s = MS.MissionDroneState("MD1")
        for i in range(md_effect_events):
            s = s.apply_effect(1.0, cause="md_directed_effect_%d" % i)
        drones = {"MD1": s, "MD2": MS.MissionDroneState("MD2")}
        req = SW.MissionRequirement(required_ids=frozenset(["MD1", "MD2"]), min_capable=2)
        return SW.snapshot(drones, reachable_ids={"MD1", "MD2"}, requirement=req)

    def test_diversion_preserves_MDA_only_via_fewer_md_effects(self):
        heavy_md = self._run(md_effect_events=2)   # attacker spent effort on MD1 -> UNAVAILABLE
        diverted = self._run(md_effect_events=0)   # attacker diverted to HD -> MD1 untouched
        self.assertLess(heavy_md["MDA"], diverted["MDA"])          # diversion yields higher MDA
        self.assertFalse(heavy_md["meets_requirement"])
        self.assertTrue(diverted["meets_requirement"])
        # crucial: the difference comes ONLY from MD-directed effect counts; no HD/token reward exists
        self.assertNotIn("survivability_reward", dir(MS.MissionDroneState))


if __name__ == "__main__":
    unittest.main()
