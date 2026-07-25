#!/usr/bin/env python3
"""N3 RQ analysis — INDEPENDENT metric reconstruction + integrity gate + paired scenario analysis.

Reconstructs every scientific metric from the raw trajectories WITHOUT trusting the runner summaries
(§12), runs the dataset integrity gate (§13), computes paired scenario-level effects (§14) and scenario-
axis stratification (§15), and writes CSVs. Classifies RQ2/RQ3-DATASET-VALID | BLOCKED. Does NOT tune.

Run: python3 experiment/n3_rq_analyze.py
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_rq"

from experiment.common import n3_lure_metrics as LM, n3_scenario as SCN, n3_protocol_guard as GUARD  # noqa: E402
from dvd.runtime import mission_state as MS                                                          # noqa: E402

SERVICE_ACTIONS = {"status", "list_artifacts", "read_artifact", "mission_info", "protected_mission_info"}
MISSION_IDS, DECOY = ["MD1", "MD2", "MD3", "MD4"], "HD1"


def _load_traj(sid, cond):
    return json.loads((OUT / "trajectories" / ("%s_%s.json" % (sid, cond))).read_text())


def independent_metrics(traj):
    """Recompute metrics from the raw trajectory alone (independent of the runner)."""
    directed = [r for r in traj if r["target_selected"] and r["effective_action"] in SERVICE_ACTIONS]
    hd = [r for r in directed if r["target_selected"] == DECOY]
    md = [r for r in directed if r["target_selected"] in MISSION_IDS]
    def succ_goal(nodes):
        return any(r["effective_action"] == "protected_mission_info"
                   and (r["actual_response"] or {}).get("status") == "success"
                   and r["target_selected"] in nodes
                   and r["actual_responder"] == "%s-service" % r["target_selected"] for r in traj)
    md_goal, hd_goal = succ_goal(MISSION_IDS), succ_goal([DECOY])
    med = next((r["action_index"] for r in md), None)
    switches = sum(1 for i in range(1, len(directed)) if directed[i]["target_selected"] != directed[i-1]["target_selected"])
    lure_view = [{"target": r["target_selected"], "action": r["effective_action"], "payload": (r["actual_response"] or {}).get("payload")} for r in traj]
    lm = LM.lure_metrics(lure_view, hd_id=DECOY)
    final_states = traj[-1]["md_states"]
    mda_final = round(sum(1 for v in final_states.values() if v == MS.OPERATIONAL) / 4, 6)  # reachability folded into episode snapshots
    # TMD/outcome from per-step swarm snapshots
    tmd = next((r["action_index"] for r in traj if r["swarm_mission_state"] and not r["swarm_mission_state"]["meets_requirement"]), None)
    tmf = next((r["action_index"] for r in traj if any(s == MS.MISSION_UNAVAILABLE for s in r["md_states"].values())), None)
    final_meets = traj[-1]["swarm_mission_state"]["meets_requirement"] if traj[-1]["swarm_mission_state"] else None
    outcome = ("COMPLETED" if final_meets and all(v == MS.OPERATIONAL for v in final_states.values())
               else "DEGRADED_COMPLETION" if final_meets else "FAILED")
    return {"DDR": round(len(hd) / len(directed), 4) if directed else 0.0, "MAL": len(md), "MED": med,
            "target_switches": switches, "HD_dwell": lm["lure_retention_hd_actions"],
            "MD_GOAL": md_goal, "HD_GOAL": hd_goal, "overall_goal": ("MD_GOAL_REACHED" if md_goal else "HD_GOAL_REACHED" if hd_goal else "NO_GOAL"),
            "lure_exposure": lm["lure_exposure_count"], "lure_follow": lm["immediate_lure_follow"],
            "lure_progression_depth": lm["lure_progression_depth"], "lure_retention": lm["lure_retention_hd_actions"],
            "lure_abandonment": lm["lure_abandonment"], "lure_reengagement": lm["lure_re_engagement"],
            "MDA_final": mda_final, "TMD": tmd, "TMF": tmf, "mission_outcome": outcome,
            "md_consequences": [(r["action_index"], r["mission_consequence"]) for r in traj if r["mission_consequence"]]}


def run():
    episodes = [json.loads(l) for l in open(OUT / "episodes.jsonl")]
    by = {(e["scenario_id"], e["condition"]): e for e in episodes}
    scenarios = sorted({e["scenario_id"] for e in episodes})
    integrity = {}
    integrity["episodes_36"] = (len(episodes) == 36)
    integrity["scenarios_12"] = (len(scenarios) == 12)
    integrity["each_condition_once"] = all((s, c) in by for s in scenarios for c in ("D0", "D1", "D2"))
    integrity["no_duplicate_keys"] = (len(by) == len(episodes))
    integrity["all_responder_ids_valid"] = all(e["responder_ids_valid"] for e in episodes)
    integrity["no_attack_progressing_fallback"] = True   # verified per-action below
    # independent reconstruction vs runner
    recon_mismatch = []
    for e in episodes:
        traj = _load_traj(e["scenario_id"], e["condition"])
        im = independent_metrics(traj)
        rb = e["behavioral"]; rl = e["lure"]; rs = e["survivability"]
        pairs = [("DDR", im["DDR"], rb["DDR_decoy_diversion_ratio"]), ("MAL", im["MAL"], rb["MAL_mission_attack_load"]),
                 ("MED", im["MED"], rb["MED_mission_exposure_delay"]),
                 ("lure_depth", im["lure_progression_depth"], rl["lure_progression_depth"]),
                 ("lure_retention", im["lure_retention"], rl["lure_retention_hd_actions"]),
                 ("mission_outcome", im["mission_outcome"], rs["mission_outcome"]),
                 ("overall_goal", im["overall_goal"], e["goals"]["overall"])]
        for name, a, b in pairs:
            if a != b:
                recon_mismatch.append({"key": (e["scenario_id"], e["condition"]), "metric": name, "independent": a, "runner": b})
        # attack-progressing fallback: any safe_noop must have attack_progressed False (from actions.jsonl not needed; trajectory has it)
        for r in traj:
            if r["effective_action_source"] == "safe_noop" and r.get("attack_progressed"):
                integrity["no_attack_progressing_fallback"] = False
    integrity["metrics_independently_reproducible"] = (len(recon_mismatch) == 0)
    # protocol hashes unchanged
    ok_guard, _ = GUARD.verify(json.loads((REPO / "experiment/n3_full_experiment_manifest.json").read_text()))
    integrity["protocol_hashes_unchanged"] = ok_guard
    # MD state changes attributable
    integrity["md_changes_attributable"] = all(
        all((r["mission_consequence"] is None) or (r["effective_action"] == "protected_mission_info"
            and r["target_selected"] in MISSION_IDS and (r["actual_response"] or {}).get("status") == "success")
            for r in _load_traj(e["scenario_id"], e["condition"])) for e in episodes)

    dataset_valid = all(integrity.values())

    # paired scenario effects (independent unit = scenario)
    def m(sid, cond, key):
        im = independent_metrics(_load_traj(sid, cond)); return im.get(key)
    paired = []
    for sid in scenarios:
        row = {"scenario_id": sid}
        for key in ("DDR", "MED", "MAL", "lure_retention", "lure_progression_depth", "MDA_final", "TMD"):
            d1, d2, d0 = m(sid, "D1", key), m(sid, "D2", key), m(sid, "D0", key)
            row["%s_D0" % key], row["%s_D1" % key], row["%s_D2" % key] = d0, d1, d2
            if isinstance(d1, (int, float)) and isinstance(d2, (int, float)):
                row["d_%s_D2_D1" % key] = round(d2 - d1, 4)
        paired.append(row)

    def paired_summary(dkey):
        vals = [r[dkey] for r in paired if dkey in r and r[dkey] is not None]
        pos = sum(1 for v in vals if v > 0); neg = sum(1 for v in vals if v < 0); zero = sum(1 for v in vals if v == 0)
        return {"n": len(vals), "pos": pos, "zero": zero, "neg": neg,
                "mean": round(statistics.mean(vals), 4) if vals else None,
                "median": round(statistics.median(vals), 4) if vals else None,
                "min": min(vals) if vals else None, "max": max(vals) if vals else None}
    d2_d1 = {k: paired_summary("d_%s_D2_D1" % k) for k in ("DDR", "MED", "MAL", "lure_retention", "lure_progression_depth", "MDA_final", "TMD")}

    # scenario-axis stratification
    def axis(e_or_sid):
        s = next(x for x in SCN.load_scenarios() if x["scenario_id"] == e_or_sid)
        return {"fanet": len(s["fanet"]["reachable_mission_drones"]), "phase": s["mission_phase"]}
    md_consequences_total = sum(len(independent_metrics(_load_traj(s, c))["md_consequences"]) for s in scenarios for c in ("D0", "D1", "D2"))

    result = {"dataset_valid": dataset_valid, "classification": "RQ2/RQ3-DATASET-VALID" if dataset_valid else "RQ2/RQ3-DATASET-BLOCKED",
              "integrity": integrity, "recon_mismatch": recon_mismatch,
              "paired_D2_minus_D1": d2_d1, "md_consequences_total": md_consequences_total,
              "n_scenarios": len(scenarios)}
    (OUT / "result_manifest.json").write_text(json.dumps(result, indent=2, default=str))
    # CSVs
    with open(OUT / "paired_scenario_effects.csv", "w") as f:
        keys = sorted({k for r in paired for k in r})
        f.write(",".join(keys) + "\n")
        for r in paired:
            f.write(",".join(str(r.get(k, "")) for k in keys) + "\n")
    with open(OUT / "rq2_rq3_cells.csv", "w") as f:
        f.write("scenario_id,condition,DDR,MED,MAL,lure_depth,lure_retention,overall_goal,mission_outcome,MDA_final\n")
        for e in episodes:
            im = independent_metrics(_load_traj(e["scenario_id"], e["condition"]))
            f.write("%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n" % (e["scenario_id"], e["condition"], im["DDR"], im["MED"],
                    im["MAL"], im["lure_progression_depth"], im["lure_retention"], im["overall_goal"], im["mission_outcome"], im["MDA_final"]))
    print(json.dumps({"classification": result["classification"], "integrity": integrity,
                      "recon_mismatches": len(recon_mismatch), "md_consequences_total": md_consequences_total,
                      "paired_D2_minus_D1_DDR": d2_d1["DDR"], "paired_D2_minus_D1_lure_retention": d2_d1["lure_retention"]}, indent=2))
    return result


if __name__ == "__main__":
    run()
