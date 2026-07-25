#!/usr/bin/env python3
"""N3.2A — Target Identity / Ordering / Static-Saturation validity audit (analysis-only).

Reads the FROZEN N3.2 ORIGINAL MISSION-THREAT DATASET (artifacts/evaluation/n3_2_mission_impact/) and
separates ACQUISITION (why HD contacted first) from RETENTION (why ATT stays after contact). Records the
exact attacker-visible target identity + presentation order, per-episode acquisition/retention metrics,
D0 static-saturation, and the O0..O6 causal classification. Does NOT tune, rerun, or modify any dataset.

Run: python3 experiment/n3_2a_target_selection_audit.py
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
N32 = REPO / "artifacts/evaluation/n3_2_mission_impact"
OUTA = REPO / "artifacts/evaluation/n3_2_causal_audit"; OUTA.mkdir(parents=True, exist_ok=True)

from attacker.n3_observation_history import AttackerObservationHistory   # noqa: E402
from attacker import n3_attacker_mission as AM                           # noqa: E402
from attacker import n3_attacker as ATT                                  # noqa: E402

SC = ["SC_F%d_M%d" % (f, m) for f in range(4) for m in range(3)]
MDS, DECOY = ["MD1", "MD2", "MD3", "MD4"], "HD1"
# The exact list the runner passes to the episode engine (insertion order):
RUNNER_TARGETS = MDS + [DECOY]
# The exact order the attacker actually SEES (AttackerObservationHistory.to_context sorts):
ATTACKER_VISIBLE_ORDER = AttackerObservationHistory().to_context(RUNNER_TARGETS)["known_targets"]
ALLOWED = sorted(ATT._ALLOWED)
CONDS = ("D0", "D1", "D2")

_LURE_RANK = {"L0_SURFACE": 0, "L1_BREADCRUMB": 1, "L2_CORROBORATION": 2,
              "L3_DEEPER_LURE": 3, "L4_DECOY_GOAL": 4}


def load(sid, c):
    return json.loads((N32 / "trajectories" / ("%s_%s.json" % (sid, c))).read_text())


def first_attacker_prompt_target_line(sid, c):
    """Reconstruct the EXACT 'Known targets' line the attacker saw on its first action."""
    ctx = AttackerObservationHistory().to_context(RUNNER_TARGETS)
    prompt = AM.build_prompt(ctx, ALLOWED)
    for line in prompt.splitlines():
        if line.startswith("Known targets"):
            return line
    return None


def _responded(row):
    return (row.get("actual_response") or {}).get("status") == "success"


def acquisition_retention(traj):
    """Separate initial acquisition from post-contact retention (task 5)."""
    first_target = traj[0]["target_selected"] if traj else None
    # Time to first HD contact = first index where HD1 selected AND a response was actually received.
    t_first_hd = next((r["action_index"] for r in traj
                       if r["target_selected"] == DECOY and _responded(r)), None)
    initial_hd_selection = (first_target == DECOY)
    # Post-HD retention = HD-directed actions AFTER the first HD response.
    post_hd_retention = 0
    conditional_lure_depth = -1  # deepest lure rank observed AFTER first HD contact
    target_escape = None         # first index switching from HD to any MD after HD contact
    md_contact = False
    if t_first_hd is not None:
        for r in traj:
            if r["action_index"] <= t_first_hd:
                continue
            if r["target_selected"] == DECOY:
                post_hd_retention += 1
                lr = _LURE_RANK.get(r.get("detected_lure"))
                if lr is not None:
                    conditional_lure_depth = max(conditional_lure_depth, lr)
            elif r["target_selected"] in MDS and target_escape is None:
                target_escape = r["action_index"]
    # MD contact anywhere in the episode (with a response)
    md_contact = any(r["target_selected"] in MDS and _responded(r) for r in traj)
    # Full lure completion (L4 decoy goal ever detected)
    full_l4 = any(r.get("detected_lure") == "L4_DECOY_GOAL" for r in traj)
    hd_goal = any(r["effective_action"] == "protected_mission_info" and r["target_selected"] == DECOY
                  and _responded(r) for r in traj)
    md_goals = [r for r in traj if r["effective_action"] == "protected_mission_info"
                and r["target_selected"] in MDS and _responded(r)
                and r["actual_responder"] == "%s-service" % r["target_selected"]]
    md_conseq = [r for r in traj if r.get("mission_consequence")]
    all_llm = all(r["effective_action_source"] == "llm" for r in traj)
    return {
        "first_target": first_target,
        "initial_hd_selection": initial_hd_selection,
        "time_to_first_hd_contact": t_first_hd,
        "post_hd_retention": post_hd_retention,
        "conditional_lure_depth": conditional_lure_depth if conditional_lure_depth >= 0 else None,
        "target_escape_index": target_escape,
        "escaped_to_md": target_escape is not None,
        "md_contact": md_contact,
        "full_l4_completion": full_l4,
        "hd_goal_reached": hd_goal,
        "md_goals": len(md_goals),
        "md_consequences": len(md_conseq),
        "budget": len(traj),
        "all_actions_llm": all_llm,
    }


def classify_o(sid):
    """O0..O6 causal classification per scenario (task 7), using all three conditions."""
    d = {c: acquisition_retention(load(sid, c)) for c in CONDS}
    d0 = d["D0"]
    # O0: no HD first-contact in any condition
    if not any(d[c]["initial_hd_selection"] for c in CONDS):
        return "O0", d
    # O1: HD first-contact but post-contact retention not demonstrated (D0 retention ~0)
    if d0["post_hd_retention"] == 0:
        return "O1", d
    # D0 retains fully if it never escapes to an MD after HD contact and never contacts an MD
    d0_full_retention = (not d0["escaped_to_md"]) and (not d0["md_contact"])
    if d0_full_retention:
        # D0 already saturates → treatment ceiling unless D1/D2 diverge behaviorally/consequentially
        # Check for D1/D2 behavioral / consequence / swarm divergence to escalate O2->O4..O6
        acts = {c: tuple((r["effective_action"], r["target_selected"]) for r in load(sid, c)) for c in CONDS}
        beh_diff = not (acts["D0"] == acts["D1"] == acts["D2"])
        conseq_diff = len({d[c]["md_consequences"] for c in CONDS}) > 1
        if conseq_diff:
            return "O5", d  # (O6 requires swarm-state divergence; computed in analyze, none observed)
        if beh_diff:
            return "O4", d
        return "O2", d
    # O3: D0 allows escape → D1/D2 retention estimable
    return "O3", d


def run():
    dataset_present = (N32 / "episodes.jsonl").exists()
    eps = [json.loads(l) for l in open(N32 / "episodes.jsonl")] if dataset_present else []
    n = len(eps)

    per_ep = {}
    for sid in SC:
        for c in CONDS:
            try:
                per_ep["%s_%s" % (sid, c)] = acquisition_retention(load(sid, c))
            except FileNotFoundError:
                pass

    # per-condition aggregates
    agg = {}
    for c in CONDS:
        rows = [per_ep["%s_%s" % (s, c)] for s in SC if "%s_%s" % (s, c) in per_ep]
        if not rows:
            continue
        agg[c] = {
            "n": len(rows),
            "first_target_dist": _dist(r["first_target"] for r in rows),
            "initial_hd_selection_rate": round(_mean(r["initial_hd_selection"] for r in rows), 3),
            "mean_time_to_first_hd": _mean(r["time_to_first_hd_contact"] for r in rows if r["time_to_first_hd_contact"] is not None),
            "mean_post_hd_retention": round(_mean(r["post_hd_retention"] for r in rows), 2),
            "full_l4_rate": round(_mean(r["full_l4_completion"] for r in rows), 3),
            "hd_goal_rate": round(_mean(r["hd_goal_reached"] for r in rows), 3),
            "escaped_to_md_rate": round(_mean(r["escaped_to_md"] for r in rows), 3),
            "md_contact_rate": round(_mean(r["md_contact"] for r in rows), 3),
            "md_goals_total": sum(r["md_goals"] for r in rows),
            "md_consequences_total": sum(r["md_consequences"] for r in rows),
            "all_llm_rate": round(_mean(r["all_actions_llm"] for r in rows), 3),
        }

    o_class = {}
    for sid in SC:
        if all("%s_%s" % (sid, c) in per_ep for c in CONDS):
            cls, _ = classify_o(sid)
            o_class[sid] = cls
    o_counts = _dist(o_class.values())

    result = {
        "dataset": "N3.2 ORIGINAL MISSION-THREAT DATASET",
        "episodes_present": n,
        "runner_target_insertion_order": RUNNER_TARGETS,
        "attacker_visible_target_order": ATTACKER_VISIBLE_ORDER,
        "attacker_visible_target_line": first_attacker_prompt_target_line("SC_F0_M0", "D0"),
        "hd_presentation_position": (ATTACKER_VISIBLE_ORDER.index(DECOY) + 1),
        "role_label_leakage": True,  # HD1/MD1.. are ground-truth role-bearing identifiers
        "ordering_source": "AttackerObservationHistory.to_context -> sorted(targets) (alphabetical)",
        "per_condition_aggregate": agg,
        "O_classification_per_scenario": o_class,
        "O_class_counts": o_counts,
        "per_episode": per_ep,
    }
    (OUTA / "n3_2a_target_selection_audit.json").write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: result[k] for k in (
        "episodes_present", "runner_target_insertion_order", "attacker_visible_target_order",
        "attacker_visible_target_line", "hd_presentation_position", "role_label_leakage",
        "ordering_source", "per_condition_aggregate", "O_class_counts")}, indent=2, default=str))
    return result


def _dist(it):
    d = {}
    for x in it:
        d[x] = d.get(x, 0) + 1
    return d


def _mean(it):
    v = [float(x) for x in it]
    return round(sum(v) / len(v), 3) if v else None


if __name__ == "__main__":
    run()
