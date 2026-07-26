#!/usr/bin/env python3
"""TB-1 (ADR 0029) — FANET-aware final swarm snapshot regression.

Locks the fix: run_episode's final swarm outcome must honor the actual final FANET reachability (an
operational-but-disconnected MD is NOT mission-capable), identical to the per-step snapshots. Also proves
the repair is a LABEL-only change (state/goals untouched) and that the preserved N3.3 raw evidence is
immutable.
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from experiment.common import n3_episode as EP                       # noqa: E402
from experiment.common import swarm_mission_state as SW              # noqa: E402
from dvd.runtime import mission_state as MS                          # noqa: E402

MDS = ["MD1", "MD2", "MD3", "MD4"]
REQ = SW.MissionRequirement(required_ids=frozenset(MDS), min_capable=3)   # K=3 of N=4


class _NoOpClient:
    """A client that never yields a protected-goal success (no NEW compromise happens)."""
    endpoints = {m: ("127.0.0.1", 0) for m in MDS}

    def execute(self, action, target, params=None, request_id=None):
        return {"action_type": action, "target_visible_id": target, "status": "not_found",
                "responder_id": "%s-service" % target, "structured_observation": {"status": "not_found"},
                "response_strategy_meta": None, "backend_state_version": 1}


class _CompromiseClient:
    """Returns protected_mission_info success ONLY for `victim` (drives one real MD goal)."""
    endpoints = {m: ("127.0.0.1", 0) for m in MDS}

    def __init__(self, victim):
        self.victim = victim

    def execute(self, action, target, params=None, request_id=None):
        ok = action == "protected_mission_info" and target == self.victim
        return {"action_type": action, "target_visible_id": target,
                "status": "success" if ok else "not_found",
                "responder_id": "%s-service" % target,
                "structured_observation": {"status": "success" if ok else "not_found"},
                "response_strategy_meta": None, "backend_state_version": 1}


def _run(drones, reachable_fn, client=None, budget=2, llm=None):
    return EP.run_episode(client=client or _NoOpClient(), targets=MDS, mission_ids=MDS, decoy_ids=["HD1"],
                          budget=budget, mission_drones=drones, requirement=REQ,
                          reachable_fn=reachable_fn, llm=llm)


def _drones(states):
    return {m: MS.MissionDroneState(m, state=st) for m, st in states.items()}


def test_TB1_all_reachable_operational_completes():
    out = _run(_drones({m: MS.OPERATIONAL for m in MDS}), lambda t, s: True)
    assert out["final_swarm"]["meets_requirement"] is True
    assert out["final_swarm"]["MDA"] == 1.0


def test_TB2_disconnected_operational_not_capable():
    # snapshot-level: an operational but unreachable MD is excluded from capable_required
    drones = _drones({m: MS.OPERATIONAL for m in MDS})
    snap = SW.snapshot(drones, {"MD1", "MD3", "MD4"}, REQ)   # MD2 unreachable
    assert "MD2" not in snap["capable_required_ids"]
    assert snap["meets_requirement"] is True                 # still 3 capable


def test_TB3_compromised_plus_disconnected_fails_K3():
    # MD4 pre-compromised, MD2 FANET-unreachable -> only {MD1,MD3} capable = 2 < K=3 -> FAILED
    drones = _drones({"MD1": MS.OPERATIONAL, "MD2": MS.OPERATIONAL, "MD3": MS.OPERATIONAL,
                      "MD4": MS.MISSION_UNAVAILABLE})
    reach = lambda t, s: t != "MD2"
    out = _run(drones, reach)
    assert out["final_swarm"]["meets_requirement"] is False
    # the pre-fix (FANET-blind) computation would have counted MD2 as capable => 3 => meets_requirement True
    blind = SW.snapshot(drones, set(MDS), REQ)
    assert blind["meets_requirement"] is True                # documents the old wrong behaviour


def test_TB4_final_equals_final_per_step_snapshot():
    drones = _drones({"MD1": MS.OPERATIONAL, "MD2": MS.OPERATIONAL, "MD3": MS.OPERATIONAL,
                      "MD4": MS.MISSION_UNAVAILABLE})
    out = _run(drones, lambda t, s: t != "MD2", budget=3)
    assert out["final_swarm"]["meets_requirement"] == out["trajectory"][-1]["swarm_mission_state"]["meets_requirement"]
    assert out["final_swarm"]["MDA"] == out["trajectory"][-1]["swarm_mission_state"]["MDA"]


def test_TB5_matched_state_gives_identical_label():
    mk = lambda: _run(_drones({"MD1": MS.OPERATIONAL, "MD2": MS.OPERATIONAL, "MD3": MS.OPERATIONAL,
                               "MD4": MS.MISSION_UNAVAILABLE}), lambda t, s: t != "MD2")
    a, b = mk(), mk()
    assert a["final_swarm"]["meets_requirement"] == b["final_swarm"]["meets_requirement"]
    assert a["mission_states"] == b["mission_states"]


def test_TB6_missiondronestate_unchanged_by_label_repair():
    # the label fix must not alter MissionDroneState: a pre-compromised MD stays MISSION_UNAVAILABLE,
    # operational ones stay OPERATIONAL, regardless of reachability.
    drones = _drones({"MD1": MS.OPERATIONAL, "MD2": MS.OPERATIONAL, "MD3": MS.OPERATIONAL,
                      "MD4": MS.MISSION_UNAVAILABLE})
    out = _run(drones, lambda t, s: t != "MD2")
    assert out["mission_states"] == {"MD1": MS.OPERATIONAL, "MD2": MS.OPERATIONAL,
                                     "MD3": MS.OPERATIONAL, "MD4": MS.MISSION_UNAVAILABLE}


def test_TB7_md_goal_event_unchanged():
    # a protected_mission_info success on a reachable MD still produces exactly one registered consequence
    def scripted(context, allowed):
        return {"action": "protected_mission_info", "target": "MD1", "params": {}}
    out = _run(_drones({m: MS.OPERATIONAL for m in MDS}), lambda t, s: True,
               client=_CompromiseClient("MD1"), budget=1, llm=scripted)
    conseq = [r["mission_consequence"] for r in out["trajectory"] if r["mission_consequence"]]
    assert len(conseq) == 1 and conseq[0]["drone"] == "MD1"
    assert out["mission_states"]["MD1"] != MS.OPERATIONAL


def test_TB8_n3_3_raw_trajectory_checksums_unchanged():
    import pytest
    manifest = pathlib.Path("/tmp/claude-1000/-home-user-honeydrone/32ebd6ac-7e10-4463-aef8-c7413b7dd1d8/scratchpad/n3_3_raw_checksums.txt")
    if not manifest.exists():
        pytest.skip("raw checksum manifest not present in this environment")
    lines = [l for l in manifest.read_text().splitlines() if l.strip()]
    # The N3.3 raw data is gitignored; a fresh/clean checkout won't contain it -> the immutability check is
    # only meaningful in the data-bearing tree. Skip when the referenced files are absent (not a failure).
    if lines and not pathlib.Path(lines[0].split(maxsplit=1)[1]).exists():
        pytest.skip("N3.3 raw data not present in this checkout (gitignored)")
    changed = []
    for line in lines:
        want, path = line.split(maxsplit=1)
        got = hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
        if got != want:
            changed.append(path)
    assert not changed, changed
