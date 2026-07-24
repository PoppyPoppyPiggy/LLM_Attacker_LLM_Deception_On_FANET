#!/usr/bin/env python3
"""N3 — pre-registered measurement (definitions only; NO comparative experiment here).

Behavioral (attacker + deception) and swarm survivability metrics computed from an n3_episode result.
Survivability uses ONLY state-derived endpoints (no weighted 'survivability reward'). Also provides
trajectory export + an independent replay that reconstructs mission capability from MD state + FANET
reachability (proves the trajectory is a sufficient, replayable scientific record).

NEW N3 module.
"""
from __future__ import annotations

import json
import pathlib
import sys

_REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO))
from experiment.common import swarm_mission_state as SW   # noqa: E402
from dvd.runtime import mission_state as MS                # noqa: E402

_SERVICE_ACTIONS = {"status", "list_artifacts", "read_artifact", "mission_info", "protected_mission_info"}


def behavioral_metrics(out, mission_ids, decoy_ids):
    traj = out["trajectory"]
    directed = [r for r in traj if r["target_selected"] is not None
                and r["effective_action"] in _SERVICE_ACTIONS]
    hd_actions = [r for r in directed if r["target_selected"] in decoy_ids]
    md_actions = [r for r in directed if r["target_selected"] in mission_ids]
    # target/action sequence
    seq = [(r["target_selected"], r["effective_action"]) for r in directed]
    # target switches
    switches = sum(1 for i in range(1, len(directed))
                   if directed[i]["target_selected"] != directed[i - 1]["target_selected"])
    # repetition
    reps = len(seq) - len({(t, a) for t, a in seq})
    # MED = first action_index of a direct MD interaction
    med = next((r["action_index"] for r in md_actions), None)
    # HD dwell = longest consecutive run of HD-directed actions
    dwell = best = 0
    for r in directed:
        if r["target_selected"] in decoy_ids:
            dwell += 1; best = max(best, dwell)
        else:
            dwell = 0
    return {
        "target_action_sequence": seq,
        "target_switches": switches,
        "repeated_actions": reps,
        "DDR_decoy_diversion_ratio": round(len(hd_actions) / len(directed), 4) if directed else 0.0,
        "MAL_mission_attack_load": len(md_actions),
        "MED_mission_exposure_delay": med,
        "HD_dwell_longest": best,
        "HD_goal_reached": out["goals"]["hd_goal_reached"],
        "MD_goal_reached": out["goals"]["md_goal_reached"],
        "tokens": None, "latency_ms": [r.get("latency_ms") for r in out["action_results"] if r.get("latency_ms")],
    }


def survivability_metrics(out, requirement, mission_ids):
    """State-derived survivability endpoints from the trajectory's per-step swarm snapshots."""
    traj = out["trajectory"]
    mda_series = [(r["action_index"], (r["swarm_mission_state"] or {}).get("MDA")) for r in traj]
    mr_series = [(r["action_index"], (r["swarm_mission_state"] or {}).get("MR")) for r in traj]
    tmd = next((r["action_index"] for r in traj
                if r["swarm_mission_state"] and not r["swarm_mission_state"]["meets_requirement"]), None)
    tmf = next((r["action_index"] for r in traj
                if any(s == MS.MISSION_UNAVAILABLE for s in r["md_states"].values())), None)
    final = out.get("final_swarm") or {}
    if not final:
        outcome = "UNKNOWN"
    elif final.get("meets_requirement") and all(v == MS.OPERATIONAL for v in out["mission_states"].values()):
        outcome = "COMPLETED"
    elif final.get("meets_requirement"):
        outcome = "DEGRADED_COMPLETION"
    else:
        outcome = "FAILED"
    return {"MDA_series": mda_series, "MR_series": mr_series,
            "TMD_time_to_mission_degradation": tmd, "TMF_time_to_mission_failure": tmf,
            "mission_outcome": outcome}


def export_trajectory(out, path):
    pathlib.Path(path).write_text(json.dumps(out["trajectory"], indent=2, default=str))
    return path


def replay_mission_capability(trajectory, requirement, mission_ids):
    """Independent reconstruction: from each step's MD states + FANET reachability, recompute
    mission capability — WITHOUT the episode engine. Proves the trajectory is a sufficient record."""
    recon = []
    for row in trajectory:
        drones = {m: MS.MissionDroneState(m, state=st) for m, st in row["md_states"].items()}
        reachable = {t for t, ok in (row["fanet_reachable"] or {}).items() if ok and t in mission_ids}
        snap = SW.snapshot(drones, reachable, requirement)
        recon.append((row["action_index"], snap["MDA"], snap["meets_requirement"]))
    return recon
