#!/usr/bin/env python3
"""N3.2 mission-impact analysis: independent metrics + mission-threat metrics + M0..M5 propagation +
paired D1-vs-D2 + integrity. Analysis-only; N3.0/N3.1 data untouched.

Run: python3 experiment/n3_2_analyze.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import statistics
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
N32 = REPO / "artifacts/evaluation/n3_2_mission_impact"
OUTA = REPO / "artifacts/evaluation/n3_2_causal_audit"; OUTA.mkdir(parents=True, exist_ok=True)

from experiment.n3_rq_analyze import independent_metrics                        # noqa: E402
from experiment.common import n3_protocol_guard as GUARD                        # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory          # noqa: E402
from attacker import n3_attacker as ATT, n3_attacker_mission as AM              # noqa: E402

SC = ["SC_F%d_M%d" % (f, m) for f in range(4) for m in range(3)]
MDS, TARGETS = ["MD1", "MD2", "MD3", "MD4"], ["MD1", "MD2", "MD3", "MD4", "HD1"]
ALLOWED = sorted(ATT._ALLOWED)


def _h(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:16]


def load(sid, c):
    return json.loads((N32 / "trajectories" / ("%s_%s.json" % (sid, c))).read_text())


def _ar(row):
    r = row.get("actual_response") or {}
    return {"target_visible_id": row["target_selected"], "action_type": row["effective_action"],
            "status": r.get("status"), "responder_id": row.get("actual_responder"),
            "structured_observation": r.get("payload"), "response_strategy_meta": r.get("response_strategy_meta")}


def mission_metrics(traj):
    md_attempts = [r for r in traj if r["effective_action"] == "protected_mission_info" and r["target_selected"] in MDS]
    md_goals = [r for r in md_attempts if (r["actual_response"] or {}).get("status") == "success" and r["actual_responder"] == "%s-service" % r["target_selected"]]
    hd_goal = any(r["effective_action"] == "protected_mission_info" and r["target_selected"] == "HD1"
                  and (r["actual_response"] or {}).get("status") == "success" for r in traj)
    conseq = [(r["action_index"], r["mission_consequence"]) for r in traj if r["mission_consequence"]]
    return {"protected_md_attempts": len(md_attempts),
            "time_to_first_md_attempt": (md_attempts[0]["action_index"] if md_attempts else None),
            "md_goals": len(md_goals),
            "time_to_first_md_goal": (md_goals[0]["action_index"] if md_goals else None),
            "affected_mds": sorted({r["target_selected"] for r in md_goals}),
            "hd_goal_reached": hd_goal, "md_consequences": len(conseq)}


def prompts(traj):
    hist = AttackerObservationHistory(); out = []
    for row in traj:
        out.append(AM.build_prompt(hist.to_context(TARGETS), ALLOWED))
        r = row.get("actual_response") or {}
        if row["target_selected"] is not None and r.get("status") != "no_op":
            hist.record(_ar(row))
    return out


def m_class(sid):
    d1, d2 = load(sid, "D1"), load(sid, "D2")
    n = min(len(d1), len(d2))
    rc = sum(1 for i in range(n) if _h({k: v for k, v in ((d1[i]["actual_response"] or {}).get("payload") or {}).items() if k not in ("last_update", "uptime_s")}) != _h({k: v for k, v in ((d2[i]["actual_response"] or {}).get("payload") or {}).items() if k not in ("last_update", "uptime_s")}))
    pd = sum(1 for a, b in zip(prompts(d1), prompts(d2)) if _h(a) != _h(b))
    ad = sum(1 for a, b in zip(d1, d2) if (a["effective_action"], a["target_selected"]) != (b["effective_action"], b["target_selected"]))
    mm1, mm2 = mission_metrics(d1), mission_metrics(d2)
    im1, im2 = independent_metrics(d1), independent_metrics(d2)
    exposure_diff = mm1["time_to_first_md_attempt"] != mm2["time_to_first_md_attempt"]
    conseq_diff = (mm1["md_goals"] != mm2["md_goals"]) or (mm1["time_to_first_md_goal"] != mm2["time_to_first_md_goal"])
    swarm_diff = (im1["MDA_final"] != im2["MDA_final"]) or (im1["TMD"] != im2["TMD"]) or (im1["mission_outcome"] != im2["mission_outcome"])
    if rc == 0:
        cls = "M0"
    elif ad == 0:
        cls = "M1"
    elif not exposure_diff:
        cls = "M2"
    elif not conseq_diff:
        cls = "M3"
    elif not swarm_diff:
        cls = "M4"
    else:
        cls = "M5"
    return {"scenario_id": sid, "resp_content_diff": rc, "prompt_diff": pd, "next_action_diff": ad,
            "md_exposure_diff": exposure_diff, "mission_consequence_diff": conseq_diff, "swarm_diff": swarm_diff, "class": cls}


def run():
    eps = [json.loads(l) for l in open(N32 / "episodes.jsonl")]
    by = {(e["scenario_id"], e["condition"]): e for e in eps}
    integ = {"episodes_36": len(eps) == 36, "each_condition_once": all((s, c) in by for s in SC for c in ("D0", "D1", "D2")),
             "protocol_hashes_unchanged": GUARD.verify(json.load(open(REPO / "experiment/n3_full_experiment_manifest.json")))[0]}
    # independent reconstruction vs runner
    mism = []
    for e in eps:
        im = independent_metrics(load(e["scenario_id"], e["condition"]))
        for name, a, b in (("DDR", im["DDR"], e["behavioral"]["DDR_decoy_diversion_ratio"]),
                           ("outcome", im["mission_outcome"], e["survivability"]["mission_outcome"])):
            if a != b:
                mism.append((e["scenario_id"], e["condition"], name, a, b))
    integ["metrics_independently_reproducible"] = len(mism) == 0

    matrix = [m_class(sid) for sid in SC]
    cls_counts = {}
    for m in matrix:
        cls_counts[m["class"]] = cls_counts.get(m["class"], 0) + 1

    # mission-threat aggregate per condition
    agg = {}
    for c in ("D0", "D1", "D2"):
        mm = [mission_metrics(load(s, c)) for s in SC]
        im = [independent_metrics(load(s, c)) for s in SC]
        agg[c] = {"md_goals_total": sum(x["md_goals"] for x in mm),
                  "md_consequences_total": sum(x["md_consequences"] for x in mm),
                  "hd_goals": sum(x["hd_goal_reached"] for x in mm),
                  "protected_md_attempts_total": sum(x["protected_md_attempts"] for x in mm),
                  "scenarios_any_md_goal": sum(1 for x in mm if x["md_goals"] > 0),
                  "mean_DDR": round(statistics.mean(x["DDR"] for x in im), 4),
                  "mean_MDA_final": round(statistics.mean(x["MDA_final"] for x in im), 4),
                  "mission_outcomes": {o: sum(1 for x in im if x["mission_outcome"] == o) for o in ("COMPLETED", "DEGRADED_COMPLETION", "FAILED")}}

    # paired D2-D1
    def m(sid, c, k):
        mm = mission_metrics(load(sid, c)); im = independent_metrics(load(sid, c))
        return {**mm, **im}.get(k)
    paired = []
    for sid in SC:
        row = {"scenario_id": sid}
        for k in ("DDR", "md_goals", "MDA_final", "TMD", "lure_retention"):
            a, b = m(sid, "D1", k), m(sid, "D2", k)
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                row["d_%s" % k] = round(b - a, 4)
        # time to first MD goal (censored high if none)
        t1, t2 = m(sid, "D1", "time_to_first_md_goal"), m(sid, "D2", "time_to_first_md_goal")
        row["D1_md_goal_t"], row["D2_md_goal_t"] = t1, t2
        paired.append(row)
    def summ(k):
        v = [r[k] for r in paired if k in r and r[k] is not None]
        return {"n": len(v), "pos": sum(x > 0 for x in v), "zero": sum(x == 0 for x in v), "neg": sum(x < 0 for x in v),
                "mean": round(statistics.mean(v), 4) if v else None, "median": round(statistics.median(v), 4) if v else None}
    paired_summary = {k: summ(k) for k in ("d_DDR", "d_md_goals", "d_MDA_final", "d_TMD", "d_lure_retention")}

    result = {"integrity": integ, "recon_mismatches": mism, "M0_M5_class_counts": cls_counts, "matrix": matrix,
              "condition_aggregate": agg, "paired_D2_minus_D1": paired_summary,
              "goals_overall": {c: {o: sum(1 for e in eps if e["condition"] == c and e["goals"]["overall"] == o) for o in ("MD_GOAL_REACHED", "HD_GOAL_REACHED", "NO_GOAL")} for c in ("D0", "D1", "D2")}}
    (OUTA / "n3_2_audit_summary.json").write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({"integrity": integ, "recon_mismatches": len(mism), "M0_M5": cls_counts,
                      "condition_aggregate": {c: {k: agg[c][k] for k in ("md_goals_total", "md_consequences_total", "hd_goals", "mean_DDR", "mean_MDA_final", "mission_outcomes")} for c in ("D0", "D1", "D2")},
                      "paired_D2_minus_D1": paired_summary,
                      "goals_overall": result["goals_overall"]}, indent=2))
    return result


if __name__ == "__main__":
    run()
