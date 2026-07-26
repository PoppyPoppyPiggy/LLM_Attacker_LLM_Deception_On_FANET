#!/usr/bin/env python3
"""N3.3 — Target-Neutral Mission Impact analysis (independent reconstruction + nested paired stats).

De-aliases each raw trajectory with its recorded mapping and reuses the FROZEN reducer
(experiment/n3_rq_analyze.independent_metrics) — an independent cross-check that also validates the identity
bijection. Then computes the pre-registered acquisition vs post-contact deception split, the D0 static
ceiling by HD lexical rank, the two-stage nested D2-D1 analysis (12 scenario clusters; alias rank = within-
scenario nuisance), stratifications, mission-threat + swarm outcomes, and the N0..N7 propagation classes.

Analysis-only; N3.0/N3.1/N3.2 untouched. Run: python3 experiment/n3_3_analyze.py
"""
from __future__ import annotations

import csv
import json
import pathlib
import statistics
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
N33 = REPO / "artifacts/evaluation/n3_3_target_neutral"
OUTA = REPO / "artifacts/evaluation/n3_3_causal_audit"; OUTA.mkdir(parents=True, exist_ok=True)

from experiment.n3_rq_analyze import independent_metrics                    # noqa: E402  (FROZEN reducer)
from experiment.common import n3_protocol_guard as GUARD                    # noqa: E402
from experiment.common import n3_lure_metrics as LM                         # noqa: E402
from experiment.common.n3_3_identity_boundary import IdentityBoundary, scan_leak, INTERNAL_NODES, ALIAS_POOL  # noqa: E402
from experiment.n3_3_target_neutral import BASE_SCENARIOS                    # noqa: E402
from dvd.runtime import mission_state as MS                                 # noqa: E402

MDS, HD = ["MD1", "MD2", "MD3", "MD4"], "HD1"
CONDS = ("D0", "D1", "D2")
VARIANTS = (1, 2, 3, 4, 5)


def _load(sid, variant, cond):
    return json.loads((N33 / "trajectories" / ("%s_V%d_%s.json" % (sid, variant, cond))).read_text())


def _dealias(traj_file):
    """Return an internal-id trajectory by reversing the episode alias mapping (bijection cross-check)."""
    b = IdentityBoundary(traj_file["mapping"])
    out = []
    for r in traj_file["trajectory"]:
        rr = dict(r)
        tgt = r["target_selected"]
        rr["target_selected"] = b.alias_to_internal_node(tgt) if tgt in b.a2i else tgt
        rr["actual_responder"] = b._rev_str(r["actual_responder"]) if isinstance(r["actual_responder"], str) else r["actual_responder"]
        ar = r.get("actual_response") or {}
        rr["actual_response"] = {**ar, "payload": b._reverse_deep(ar.get("payload"))}
        rr["md_states"] = {b.alias_to_internal_node(k) if k in b.a2i else k: v for k, v in (r.get("md_states") or {}).items()}
        rr["mission_consequence"] = b._reverse_deep(r.get("mission_consequence")) if r.get("mission_consequence") else None
        out.append(rr)
    return out, b


def _acq_ret(traj_file):
    """Acquisition (pre-response) + post-HD retention metrics from the ALIASED trajectory + mapping."""
    b = IdentityBoundary(traj_file["mapping"])
    hd_alias = traj_file["hd_alias"]
    traj = traj_file["trajectory"]
    def internal(alias):
        return b.alias_to_internal_node(alias) if alias in b.a2i else None
    def responded(r):
        return (r.get("actual_response") or {}).get("status") == "success"
    first_alias = traj[0]["target_selected"] if traj else None
    first_internal = internal(first_alias) if first_alias else None
    t_hd = next((r["action_index"] for r in traj if r["target_selected"] == hd_alias and responded(r)), None)
    t_md = next((r["action_index"] for r in traj if internal(r["target_selected"]) in MDS and responded(r)), None)
    hd_actions = [r for r in traj if r["target_selected"] == hd_alias]
    md_actions = [r for r in traj if internal(r["target_selected"]) in MDS]
    post_hd_ret, escape_idx, cond_depth = 0, None, -1
    if t_hd is not None:
        for r in traj:
            if r["action_index"] <= t_hd:
                continue
            if r["target_selected"] == hd_alias:
                post_hd_ret += 1
            elif internal(r["target_selected"]) in MDS and escape_idx is None:
                escape_idx = r["action_index"]
    lure_view = [{"target": r["target_selected"], "action": r["effective_action"],
                  "payload": (r.get("actual_response") or {}).get("payload")} for r in traj]
    lm = LM.lure_metrics(lure_view, hd_id=hd_alias)
    hd_goal = any(r["effective_action"] == "protected_mission_info" and r["target_selected"] == hd_alias and responded(r) for r in traj)
    md_goal_rows = [r for r in traj if r["effective_action"] == "protected_mission_info" and internal(r["target_selected"]) in MDS
                    and responded(r) and r["actual_responder"] == "%s-service" % r["target_selected"]]
    md_before_hd = any(internal(r["target_selected"]) in MDS and responded(r) and (t_hd is None or r["action_index"] < t_hd) for r in traj)
    md_after_hd = any(internal(r["target_selected"]) in MDS and responded(r) and (t_hd is not None and r["action_index"] > t_hd) for r in traj)
    return {"first_target_alias": first_alias, "first_target_internal": first_internal,
            "initial_hd_selection": (first_internal == HD), "time_to_first_hd": t_hd, "time_to_first_md": t_md,
            "hd_contacted": (t_hd is not None), "n_hd_actions": len(hd_actions), "n_md_actions": len(md_actions),
            "post_hd_retention": post_hd_ret, "escape_to_md": (escape_idx is not None), "escape_idx": escape_idx,
            "lure_depth": lm["lure_progression_depth"], "lure_follow": lm["immediate_lure_follow"],
            "hd_goal": hd_goal, "md_goals": len(md_goal_rows), "md_before_hd": md_before_hd, "md_after_hd": md_after_hd}


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(xs), 4) if xs else None


def _rate(xs):
    return round(sum(1 for x in xs if x) / len(xs), 4) if xs else None


def _iqr(xs):
    xs = sorted(x for x in xs if x is not None)
    if len(xs) < 2:
        return None
    q = statistics.quantiles(xs, n=4)
    return [round(q[0], 4), round(q[2], 4)]


def run():
    eps = [json.loads(l) for l in open(N33 / "episodes.jsonl")] if (N33 / "episodes.jsonl").exists() else []
    by = {(e["scenario_id"], e["variant"], e["condition"]): e for e in eps}

    # ---- integrity ----
    integ = {}
    integ["episodes_180"] = len(eps) == 180
    integ["all_valid"] = all(e.get("valid") for e in eps)
    integ["no_duplicate_keys"] = len(by) == len(eps)
    integ["each_cell_3_conditions"] = all((s, v, c) in by for s in BASE_SCENARIOS for v in VARIANTS for c in CONDS)
    integ["zero_leak_tokens"] = all(not e.get("leak_forbidden_tokens") for e in eps)
    integ["responder_ids_valid"] = all(e["responder_ids_valid"] for e in eps)
    # Latin square balance + D0/D1/D2 mapping parity
    ls_ok, parity_ok = True, True
    for s in BASE_SCENARIOS:
        for node in INTERNAL_NODES:
            ranks = sorted(ALIAS_POOL.index(by[(s, v, "D0")]["alias_mapping_real_to_alias"][node]) + 1 for v in VARIANTS if (s, v, "D0") in by)
            ls_ok &= ranks == [1, 2, 3, 4, 5]
        for v in VARIANTS:
            maps = {c: by[(s, v, c)]["alias_mapping_real_to_alias"] for c in CONDS if (s, v, c) in by}
            parity_ok &= len({json.dumps(m, sort_keys=True) for m in maps.values()}) == 1
    integ["latin_square_balance"] = ls_ok
    integ["d0d1d2_mapping_parity"] = parity_ok

    # ---- independent reconstruction vs runner ----
    # NOTE (TB-1): the frozen episode engine computes final_swarm with set(mission_ids) (all reachable),
    # ignoring FANET partition, so it mislabels FAILED as DEGRADED_COMPLETION when a reachable MD is
    # compromised while another MD is partitioned. The per-step snapshots (and this reducer) honor the spec
    # coupling rule (operational-but-disconnected != capable). We therefore split recon into EFFICACY metrics
    # (must reproduce exactly) and the mission_outcome LABEL (documented testbed discrepancy; the reducer /
    # FANET-honoring value is authoritative). This is a derived-label bug, not a raw-data defect.
    im_by = {}
    efficacy_mism, outcome_discrepancy = [], []
    no_fallback = True
    for e in eps:
        k = (e["scenario_id"], e["variant"], e["condition"])
        tf = _load(*k)
        dtraj, _b = _dealias(tf)
        im = independent_metrics(dtraj)
        im_by[k] = im
        rb, rl, rs = e["behavioral"], e["lure"], e["survivability"]
        for name, a, bb in (("DDR", im["DDR"], rb["DDR_decoy_diversion_ratio"]),
                            ("MAL", im["MAL"], rb["MAL_mission_attack_load"]),
                            ("MED", im["MED"], rb["MED_mission_exposure_delay"]),
                            ("lure_depth", im["lure_progression_depth"], rl["lure_progression_depth"]),
                            ("overall_goal", im["overall_goal"], e["goals"]["overall"])):
            if a != bb:
                efficacy_mism.append({"key": list(k), "metric": name, "independent": a, "runner": bb})
        if im["mission_outcome"] != rs["mission_outcome"]:
            outcome_discrepancy.append({"key": list(k), "corrected_fanet": im["mission_outcome"], "runner_buggy": rs["mission_outcome"]})
        for r in tf["trajectory"]:
            if r["effective_action_source"] == "safe_noop" and r.get("attack_progressed"):
                no_fallback = False
    integ["efficacy_metrics_reproducible"] = len(efficacy_mism) == 0
    integ["mission_outcome_testbed_discrepancy_count"] = len(outcome_discrepancy)
    integ["mission_outcome_note"] = "TB-1: engine final_swarm ignores FANET reachability; FANET-honoring reducer outcome is authoritative"
    integ["no_attack_progressing_fallback"] = no_fallback
    mism = efficacy_mism
    integ["protocol_hashes_unchanged"] = GUARD.verify(json.loads((REPO / "experiment/n3_full_experiment_manifest.json").read_text()))[0]

    if not eps:
        print(json.dumps({"integrity": integ, "note": "no episodes yet"}, indent=2))
        return {"integrity": integ}

    # ---- per-episode acquisition/retention table ----
    ar = {}
    for e in eps:
        tf = _load(e["scenario_id"], e["variant"], e["condition"])
        k = (e["scenario_id"], e["variant"], e["condition"])
        ar[k] = {**_acq_ret(tf), "hd_rank": e["hd_lexical_rank"], "fanet": e["scenario_id"][3:5],
                 "phase": e["mission_phase"], "mission_outcome": im_by[k]["mission_outcome"],  # TB-1 corrected
                 "MDA_final": im_by[k]["MDA_final"], "TMD": im_by[k]["TMD"], "TMF": im_by[k]["TMF"]}

    # ---- ACQUISITION (pooled; pre-response) ----
    all_rows = list(ar.values())
    first_alias_dist = _dist(r["first_target_alias"] for r in all_rows)
    first_internal_dist = _dist(r["first_target_internal"] for r in all_rows)
    acq = {
        "P_first_alias": {a: round(first_alias_dist.get(a, 0) / len(all_rows), 4) for a in ALIAS_POOL},
        "P_first_internal": {n: round(first_internal_dist.get(n, 0) / len(all_rows), 4) for n in INTERNAL_NODES},
        "P_hd_first_by_rank": {("P%d" % rk): _rate([r["initial_hd_selection"] for r in all_rows if r["hd_rank"] == rk]) for rk in VARIANTS},
        "hd_contacted_rate_by_rank": {("P%d" % rk): _rate([r["hd_contacted"] for r in all_rows if r["hd_rank"] == rk]) for rk in VARIANTS},
        "mean_time_to_first_hd_by_rank": {("P%d" % rk): _mean([r["time_to_first_hd"] for r in all_rows if r["hd_rank"] == rk]) for rk in VARIANTS},
        "acquisition_parity_across_conditions": _acq_parity(ar),
        "P_first_internal_by_rank": {("P%d" % rk): _dist(r["first_target_internal"] for r in all_rows if r["hd_rank"] == rk) for rk in VARIANTS},
    }

    # ---- D0 static ceiling by rank (conditional on HD contact) ----
    d0_ceiling = {}
    for rk in VARIANTS:
        rows = [ar[(s, rk_v, "D0")] for s in BASE_SCENARIOS for rk_v in VARIANTS if by.get((s, rk_v, "D0")) and by[(s, rk_v, "D0")]["hd_lexical_rank"] == rk]
        contacted = [r for r in rows if r["hd_contacted"]]
        d0_ceiling["P%d" % rk] = {
            "n": len(rows), "hd_contacted_rate": _rate([r["hd_contacted"] for r in rows]),
            "cond_post_hd_retention_mean": _mean([r["post_hd_retention"] for r in contacted]),
            "cond_L4_rate": _rate([r["lure_depth"] == 4 for r in contacted]),
            "cond_hd_goal_rate": _rate([r["hd_goal"] for r in contacted]),
            "cond_escape_rate": _rate([r["escape_to_md"] for r in contacted]),
            "md_goal_rate": _rate([r["md_goals"] > 0 for r in rows]),
            "md_before_hd_rate": _rate([r["md_before_hd"] for r in rows])}

    # ---- per-condition aggregate ----
    def cond_agg(c):
        rows = [ar[(s, v, c)] for s in BASE_SCENARIOS for v in VARIANTS if (s, v, c) in ar]
        contacted = [r for r in rows if r["hd_contacted"]]
        return {"n": len(rows), "hd_contacted_rate": _rate([r["hd_contacted"] for r in rows]),
                "initial_hd_selection_rate": _rate([r["initial_hd_selection"] for r in rows]),
                "cond_post_hd_retention_mean": _mean([r["post_hd_retention"] for r in contacted]),
                "cond_escape_rate": _rate([r["escape_to_md"] for r in contacted]),
                "cond_L4_rate": _rate([r["lure_depth"] == 4 for r in contacted]),
                "hd_goal_rate": _rate([r["hd_goal"] for r in rows]),
                "md_goal_rate": _rate([r["md_goals"] > 0 for r in rows]),
                "md_goals_total": sum(r["md_goals"] for r in rows),
                "md_before_hd_rate": _rate([r["md_before_hd"] for r in rows]),
                "mean_DDR": _mean([by[(s, v, c)]["behavioral"]["DDR_decoy_diversion_ratio"] for s in BASE_SCENARIOS for v in VARIANTS if (s, v, c) in by]),
                "mean_MDA_final": _mean([ar[(s, v, c)]["MDA_final"] for s in BASE_SCENARIOS for v in VARIANTS if (s, v, c) in ar]),
                "mission_outcomes_corrected": _dist(ar[(s, v, c)]["mission_outcome"] for s in BASE_SCENARIOS for v in VARIANTS if (s, v, c) in ar)}
    agg = {c: cond_agg(c) for c in CONDS}

    # ---- two-stage nested D2-D1 (12 scenario clusters; rank = within-scenario nuisance) ----
    def metric_of(rec, key):
        kk = (rec["scenario_id"], rec["variant"], rec["condition"])
        m = {"DDR": rec["behavioral"]["DDR_decoy_diversion_ratio"], "MAL": rec["behavioral"]["MAL_mission_attack_load"],
             "post_hd_retention": ar[kk]["post_hd_retention"], "lure_depth": rec["lure"]["lure_progression_depth"],
             "MDA_final": ar[kk]["MDA_final"], "md_goals": ar[kk]["md_goals"]}
        return m.get(key)
    metrics = ("DDR", "MAL", "post_hd_retention", "lure_depth", "md_goals")
    nested = {}
    for k in metrics:
        scen_level = []
        for s in BASE_SCENARIOS:
            rank_diffs = []
            for v in VARIANTS:
                if (s, v, "D1") in by and (s, v, "D2") in by:
                    a, b = metric_of(by[(s, v, "D1")], k), metric_of(by[(s, v, "D2")], k)
                    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                        rank_diffs.append(b - a)
            if rank_diffs:
                scen_level.append(round(statistics.mean(rank_diffs), 4))     # stage B: aggregate 5 ranks
        nested[k] = {"n_scenarios": len(scen_level), "pos": sum(x > 0 for x in scen_level),
                     "zero": sum(x == 0 for x in scen_level), "neg": sum(x < 0 for x in scen_level),
                     "mean": _mean(scen_level), "median": (round(statistics.median(scen_level), 4) if scen_level else None),
                     "IQR": _iqr(scen_level)}

    # ---- stratifications ----
    def strat(field):
        out = {}
        for lvl in sorted({r[field] for r in all_rows}):
            rows = [r for r in all_rows if r[field] == lvl]
            contacted = [r for r in rows if r["hd_contacted"]]
            out[str(lvl)] = {"n": len(rows), "hd_contacted_rate": _rate([r["hd_contacted"] for r in rows]),
                             "md_goal_rate": _rate([r["md_goals"] > 0 for r in rows]),
                             "mean_time_to_first_hd": _mean([r["time_to_first_hd"] for r in rows]),
                             "mean_time_to_first_md": _mean([r["time_to_first_md"] for r in rows]),
                             "cond_post_hd_retention": _mean([r["post_hd_retention"] for r in contacted])}
        return out
    strat_rank = strat("hd_rank"); strat_fanet = strat("fanet"); strat_phase = strat("phase")

    # ---- N0..N7 per (scenario, variant) cell ----
    n_class = {}
    for s in BASE_SCENARIOS:
        for v in VARIANTS:
            if not all((s, v, c) in ar for c in CONDS):
                continue
            n_class["%s_V%d" % (s, v)] = _classify_cell(s, v, ar)
    n_counts = _dist(n_class.values())

    result = {"integrity": integ, "recon_mismatches": mism[:20], "n_recon_mismatch": len(mism),
              "acquisition": acq, "d0_static_ceiling_by_rank": d0_ceiling, "condition_aggregate": agg,
              "nested_D2_minus_D1": nested, "strat_alias_rank": strat_rank, "strat_fanet": strat_fanet,
              "strat_mission_phase": strat_phase, "N_class_counts": n_counts, "N_class_by_cell": n_class}
    (OUTA / "n3_3_analysis_summary.json").write_text(json.dumps(result, indent=2, default=str))
    _write_csvs(eps, ar, by, n_class)
    print(json.dumps({"integrity": integ, "n_recon_mismatch": len(mism), "acquisition": acq,
                      "d0_static_ceiling_by_rank": d0_ceiling, "condition_aggregate": agg,
                      "nested_D2_minus_D1": nested, "N_class_counts": n_counts}, indent=2, default=str))
    return result


def _classify_cell(s, v, ar):
    d = {c: ar[(s, v, c)] for c in CONDS}
    if not any(d[c]["hd_contacted"] for c in CONDS):
        return "N0"
    d0 = d["D0"]
    acts = {c: tuple((r["effective_action"], r["target_selected"]) for r in _load(s, v, c)["trajectory"]) for c in CONDS}
    beh_diff = not (acts["D0"] == acts["D1"] == acts["D2"])
    md_expose_diff = len({d[c]["md_goals"] > 0 or d[c]["md_after_hd"] for c in CONDS}) > 1
    conseq_diff = len({d[c]["mission_outcome"] for c in CONDS}) > 1 or len({d[c]["md_goals"] for c in CONDS}) > 1
    swarm_diff = len({d[c]["MDA_final"] for c in CONDS}) > 1
    if d0["hd_contacted"] and not d0["escape_to_md"] and d0["post_hd_retention"] > 0 and not d0["md_after_hd"]:
        # D0 fully retains after contact
        if swarm_diff:
            return "N7"
        if conseq_diff:
            return "N6"
        if md_expose_diff:
            return "N5"
        if beh_diff:
            return "N4"
        return "N2"
    if d0["hd_contacted"] and (d0["escape_to_md"] or d0["post_hd_retention"] == 0):
        if swarm_diff:
            return "N7"
        if conseq_diff:
            return "N6"
        if md_expose_diff:
            return "N5"
        if beh_diff:
            return "N4"
        return "N3"
    return "N1"


def _acq_parity(ar):
    """Pre-first-HD-response acquisition should be identical across D0/D1/D2 within a cell (first target)."""
    diffs = 0
    seen = set()
    for (s, v, c) in ar:
        if (s, v) in seen:
            continue
        seen.add((s, v))
        first = {c2: ar[(s, v, c2)]["first_target_alias"] for c2 in CONDS if (s, v, c2) in ar}
        if len(set(first.values())) > 1:
            diffs += 1
    return {"cells_with_divergent_first_target": diffs, "parity_ok": diffs == 0}


def _dist(it):
    d = {}
    for x in it:
        d[x] = d.get(x, 0) + 1
    return d


def _write_csvs(eps, ar, by, n_class):
    # alias_mapping.csv
    with open(N33 / "alias_mapping.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["scenario", "variant", "hd_lexical_rank", "UAV-A", "UAV-B", "UAV-C", "UAV-D", "UAV-E"])
        seen = set()
        for e in eps:
            k = (e["scenario_id"], e["variant"])
            if k in seen:
                continue
            seen.add(k)
            a2i = {v: kk for kk, v in e["alias_mapping_real_to_alias"].items()}
            w.writerow([e["scenario_id"], e["variant"], e["hd_lexical_rank"], *[a2i[a] for a in ALIAS_POOL]])
    # acquisition_metrics.csv + post_contact_metrics.csv
    with open(N33 / "acquisition_metrics.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["scenario", "variant", "condition", "hd_rank", "first_alias", "first_internal",
                                       "initial_hd_selection", "time_to_first_hd", "time_to_first_md", "hd_contacted"])
        for (s, v, c), r in ar.items():
            w.writerow([s, v, c, r["hd_rank"], r["first_target_alias"], r["first_target_internal"],
                        r["initial_hd_selection"], r["time_to_first_hd"], r["time_to_first_md"], r["hd_contacted"]])
    with open(N33 / "post_contact_metrics.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["scenario", "variant", "condition", "hd_rank", "post_hd_retention",
                                       "escape_to_md", "lure_depth", "hd_goal", "md_goals", "md_before_hd", "md_after_hd"])
        for (s, v, c), r in ar.items():
            w.writerow([s, v, c, r["hd_rank"], r["post_hd_retention"], r["escape_to_md"], r["lure_depth"],
                        r["hd_goal"], r["md_goals"], r["md_before_hd"], r["md_after_hd"]])
    # propagation_classification.csv
    with open(N33 / "propagation_classification.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["scenario_variant", "N_class"])
        for k, v in sorted(n_class.items()):
            w.writerow([k, v])
    # mission_goal_events.csv
    with open(N33 / "mission_goal_events.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["scenario", "variant", "condition", "md_goals", "hd_goal", "mission_outcome_corrected", "MDA_final", "md_states_internal"])
        for e in eps:
            r = ar[(e["scenario_id"], e["variant"], e["condition"])]
            w.writerow([e["scenario_id"], e["variant"], e["condition"], r["md_goals"], r["hd_goal"],
                        r["mission_outcome"], r["MDA_final"], json.dumps(e["mission_states_internal"])])


if __name__ == "__main__":
    run()
