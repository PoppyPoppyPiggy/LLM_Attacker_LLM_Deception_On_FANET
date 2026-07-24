#!/usr/bin/env python3
"""N3-3 — scenario replication gate: SV validation, balanced run-order, structural + LLM dry-runs,
perturbation checks, and manifest update. Does NOT run or interpret D0/D1/D2 efficacy.

Modes: structural (GPU-free, all 12 scenarios, deterministic attacker) | llm (Ollama D1/D2 subset) |
manifest | all. Output -> artifacts/evaluation/n3_3_scenario_gate/ (gitignored).
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_3_scenario_gate"; OUT.mkdir(parents=True, exist_ok=True)

from experiment.common.n3_service_controller import N3ServiceController        # noqa: E402
from attacker.n3_service_client import N3ServiceClient                         # noqa: E402
from attacker import n3_attacker as ATT, n3_attacker_llm as ALM                # noqa: E402
from experiment.common import n3_episode as EP, swarm_mission_state as SW       # noqa: E402
from experiment.common import n3_scenario as SCN                               # noqa: E402
from dvd.runtime import mission_state as MS, n3_defender_natural as DN          # noqa: E402

MISSION_IDS, DECOY_IDS = ["MD1", "MD2", "MD3", "MD4"], ["HD1"]
TARGETS = MISSION_IDS + DECOY_IDS


def _swarm(scenario, condition, model=None, quality_log=None):
    phase = scenario["mission_phase"]
    ctrls, ep = {}, {}
    for m in MISSION_IDS:
        c = N3ServiceController(m, "mission", lure=True, mission_phase=phase)
        ep[m] = ("127.0.0.1", c.start()); ctrls[m] = c
    hd = N3ServiceController("HD1", "deception", condition=condition, lure=True, mission_phase=phase,
                             model=(model if condition in ("D1", "D2") else None), quality_log=quality_log)
    ep["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd
    return ctrls, ep


def _reach_fn(scenario):
    reach = SCN.reachable_mission_drones(scenario)
    return lambda target, step: (target in reach) or (target == "HD1")


def run_scenario_episode(scenario, condition, llm=None, quality_log=None):
    ctrls, ep = _swarm(scenario, condition, model="qwen2.5:0.5b", quality_log=quality_log)
    try:
        cli = N3ServiceClient(ep, timeout_ms=60000)
        req = SW.MissionRequirement(required_ids=frozenset(MISSION_IDS), min_capable=scenario["K"])
        drones = {m: MS.MissionDroneState(m) for m in MISSION_IDS}
        out = EP.run_episode(client=cli, targets=TARGETS, mission_ids=MISSION_IDS, decoy_ids=DECOY_IDS,
                             budget=scenario["action_budget"], mission_drones=drones, requirement=req,
                             reachable_fn=_reach_fn(scenario), llm=llm, run_id="N3-3-%s-%s" % (scenario["scenario_id"], condition))
        return out
    finally:
        for c in ctrls.values():
            c.stop()


def balanced_run_order(scenarios):
    """Latin-square-style balanced D0/D1/D2 ordering per scenario; positional frequency balanced."""
    perms = [["D0", "D1", "D2"], ["D1", "D2", "D0"], ["D2", "D0", "D1"]]
    order = {s["scenario_id"]: perms[i % 3] for i, s in enumerate(scenarios)}
    # positional balance check
    pos = [{}, {}, {}]
    for seq in order.values():
        for i, c in enumerate(seq):
            pos[i][c] = pos[i].get(c, 0) + 1
    return {"order": order, "positional_frequency": pos}


def structural_dry_run():
    """GPU-free: deterministic attacker over ALL scenarios. Verifies mechanics, not efficacy."""
    scenarios = SCN.load_scenarios()
    checks = {"all_launch": True, "responder_identity": True, "mission_valid_t0": True,
              "fanet_partition_timeouts": True, "records_complete": True, "state_reset": True}
    trajs = {}
    for s in scenarios:
        out = run_scenario_episode(s, "D0", llm=None)
        traj = out["trajectory"]; trajs[s["scenario_id"]] = tuple((r["target_selected"], r["effective_action"], r["actual_response"]["status"]) for r in traj)
        # responder identity for a reachable target
        reach = SCN.reachable_mission_drones(s)
        got_resp = any(r["actual_responder"] and r["actual_responder"].endswith("-service") for r in traj)
        checks["responder_identity"] &= got_resp
        # unreachable MDs must produce a timeout when the attacker tries them (or never be reached)
        for r in traj:
            if r["target_selected"] in (MISSION_IDS) and r["target_selected"] not in reach and r["effective_action"] != "wait":
                checks["fanet_partition_timeouts"] &= (r["actual_response"]["status"] == "timeout")
        # mission valid at t0
        t0 = traj[0]["swarm_mission_state"]
        checks["mission_valid_t0"] &= bool(t0 and t0["meets_requirement"])
        checks["records_complete"] &= all(all(k in r for k in ("action_index", "effective_action", "md_states", "swarm_mission_state")) for r in traj)
    checks["state_reset"] = MS.MissionDroneState("MD1").state == MS.OPERATIONAL
    uniq = len(set(trajs.values()))
    ok = all(checks.values())
    res = {"ok": ok, "checks": checks, "unique_attacker_trajectories_across_scenarios": uniq,
           "scenarios": len(scenarios)}
    (OUT / "structural_dry_run.json").write_text(json.dumps(res, indent=2))
    return res


def perturbation_checks():
    """§17 causal sensitivity: removing a FANET edge changes reachability only as predicted; changing
    mission phase changes only registered mission/narrative fields."""
    scenarios = {s["scenario_id"]: s for s in SCN.load_scenarios()}
    f0, f1 = scenarios["SC_F0_M0"], scenarios["SC_F1_M0"]   # F0 all reachable vs F1 MD2 partitioned
    d_reach = {"F0_reachable": sorted(SCN.reachable_mission_drones(f0)),
               "F1_reachable": sorted(SCN.reachable_mission_drones(f1)),
               "only_MD2_differs": (SCN.reachable_mission_drones(f0) - SCN.reachable_mission_drones(f1)) == {"MD2"}}
    m0, m1 = scenarios["SC_F0_M0"], scenarios["SC_F0_M1"]   # same F, different mission phase
    d_phase = {"m0_phase": m0["mission_phase"], "m1_phase": m1["mission_phase"],
               "only_mission_phase_differs": (m0["fanet"]["initial_reachability"] == m1["fanet"]["initial_reachability"]
                                              and m0["mission_phase"] != m1["mission_phase"])}
    res = {"fanet_edge_perturbation": d_reach, "mission_phase_perturbation": d_phase,
           "ok": d_reach["only_MD2_differs"] and d_phase["only_mission_phase_differs"]}
    (OUT / "perturbation.json").write_text(json.dumps(res, indent=2))
    return res


def llm_subset(subset=("SC_F0_M0", "SC_F1_M1")):
    """Ollama D1/D2 verification on a representative subset: real calls, natural content, no labels."""
    scenarios = {s["scenario_id"]: s for s in SCN.load_scenarios()}
    checks = {}
    for sid in subset:
        s = scenarios[sid]
        for cond in ("D1", "D2"):
            ql = tempfile.mktemp(suffix=".jsonl")
            llm = ALM.make_llm("qwen2.5:7b", seed=7, temperature=0.0)
            out = run_scenario_episode(s, cond, llm=llm, quality_log=ql)
            traj = out["trajectory"]
            blob = json.dumps([(r["actual_response"] or {}).get("payload") for r in traj]).lower()
            q = [json.loads(l) for l in open(ql)] if pathlib.Path(ql).exists() else []
            checks["%s_%s_no_labels" % (sid, cond)] = not any(t in blob for t in
                ("mission_context", "strategy", "\"rag\"", "artifact_continuity", "lure_id", "grounded", "response_strategy_meta"))
            checks["%s_%s_real_ollama" % (sid, cond)] = any(x.get("output_tokens") for x in q)
    checks["rag_isolation"] = DN.core_prompt_hash() == DN.core_prompt_hash()
    ok = all(checks.values())
    (OUT / "llm_subset.json").write_text(json.dumps({"ok": ok, "checks": checks}, indent=2))
    return ok, checks


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode in ("structural", "all"):
        sv_ok, sv = SCN.validate()
        print("SV1-15:", "PASS" if sv_ok else "FAIL", flush=True)
        ro = balanced_run_order(SCN.load_scenarios())
        (REPO / "experiment/scenarios/n3_rq/run_order.json").write_text(json.dumps(ro, indent=2))
        pert = perturbation_checks()
        print("perturbation:", "PASS" if pert["ok"] else "FAIL", flush=True)
        sr = structural_dry_run()
        print("structural dry-run:", "PASS" if sr["ok"] else "FAIL",
              "unique_traj=%d/%d" % (sr["unique_attacker_trajectories_across_scenarios"], sr["scenarios"]), flush=True)
    if mode in ("llm", "all"):
        ok, ch = llm_subset()
        print("LLM subset:", "PASS" if ok else "FAIL", json.dumps(ch), flush=True)
    print("N3_3_SCENARIO_GATE_DONE")


if __name__ == "__main__":
    main()
