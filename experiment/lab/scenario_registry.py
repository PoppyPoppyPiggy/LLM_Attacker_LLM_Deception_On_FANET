#!/usr/bin/env python3
"""LAB-V1.1 increments J2/K — network-realization + scenario-context registries.

Canonical, machine-readable, PRE-DATA candidate registries built from REAL OMNeT runs:

  * 8 NETWORK REALIZATIONS = 4 profiles (N0/N1/N2/N3) x 2 pre-registered seeds. Each is a distinct OMNeT trace
    (seed diversity verified empirically). NO mission phase / defender / attacker / efficacy field.
  * 24 SCENARIO CONTEXTS = 8 realizations x 3 mission phases (ingress/survey_active/station_keeping). The three
    phases of a realization SHARE the same network trace (disclosed) and differ only in mission context
    (waypoint_progress, §9); phase does NOT alter the OMNeT topology.

Terminology (§10): network_realization_id != scenario_context_id. There are 8 distinct network realizations, NOT
24. Output: experiment/scenarios/lab_v1_1/ (tracked; candidate=true, scientific_frozen=false). No efficacy.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from experiment.lab import fanet_trace as FT          # noqa: E402
from dvd.runtime import r1b_honeydrone_defender as R1B  # noqa: E402

OUT = REPO / "experiment/scenarios/lab_v1_1"
PROVENANCE_VERSION = "lab-v1.1-registry-1.0"
REGISTERED_SEEDS = (0, 1)          # pre-registered, deterministic; NOT chosen from any outcome (§7)
PROFILES = ("N0", "N1", "N2", "N3")
PHASES = ("ingress", "survey_active", "station_keeping")
_PHASE_ID = {"ingress": "INGRESS", "survey_active": "SURVEY", "station_keeping": "STATION"}
MISSION_MDS = ("MD1", "MD2", "MD3", "MD4")
MISSION_K = 3                      # N=4, K=3 (frozen swarm requirement)
ADR0033 = {"t0_convergence_s": 10.0, "step_dt_s": 2.0, "budget": 16}


def _sim_times():
    return [ADR0033["t0_convergence_s"] + t * ADR0033["step_dt_s"] for t in range(ADR0033["budget"] + 1)]


def _characterize(trace_dir, profile):
    """Clean construct-discriminant from the real trace over the POST-WARMUP window (sim>=14, after flows start).
    next_hop_churn (N1 degradation) from route_trace; reachability transitions + max sustained-unreachable run
    (N2 churn vs N3 partition) from the delivery signal on ATT->HD1 and ATT->MD1."""
    td = pathlib.Path(trace_dir)
    rows = [json.loads(l) for l in (td / "route_trace.jsonl").read_text().splitlines() if l.strip()]

    def nexthop_churn(s, d):
        seq = [r["next_hop"] for r in sorted((x for x in rows if x["source"] == s and x["destination"] == d),
                                             key=lambda x: x["timestamp"]) if r_time(r) >= 14]
        return sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])

    def r_time(r):
        return r["timestamp"]

    def reach_profile(dst):
        steps = [FT.reachable_dynamic(td, "ATT", dst, st)["reachable"] for st in _sim_times() if st >= 14]
        states = [bool(r) for r in steps]
        transitions = sum(1 for i in range(1, len(states)) if states[i] != states[i - 1])
        run = mx = 0
        for r in states:
            run = run + 1 if not r else 0
            mx = max(mx, run)
        return {"transitions": transitions, "max_unreachable_run_s": round(mx * ADR0033["step_dt_s"], 1)}

    hd1 = reach_profile("HD1")
    md3 = reach_profile("MD3")                                        # N2 transient loss shows on the moving relay
    hd1_probes = FT._packet_outcomes(td).get(("ATT", "HD1"), [])
    return {
        "att_md1_nexthop_churn": nexthop_churn("ATT", "MD1"),         # N1 signal (path instability, MD1 edge)
        "att_md3_reach_transitions": md3["transitions"],              # N2 signal (transient loss + recovery)
        "att_md3_max_loss_s": md3["max_unreachable_run_s"],           # N2 transient (short) vs N3 sustained
        "att_hd1_max_partition_s": hd1["max_unreachable_run_s"],      # N3 signal (sustained partition)
        "att_hd1_delivered_probes": sum(1 for p in hd1_probes if p["delivered"]),
        "att_hd1_dropped_probes": sum(1 for p in hd1_probes if not p["delivered"]),
    }


def build_realizations(force=False):
    rows = []
    for prof in PROFILES:
        for ri, seed in enumerate(REGISTERED_SEEDS, start=1):
            d = FT.generate_profile(prof, seed, force=force)
            p = d["provenance"]
            rows.append({
                "network_realization_id": "NR-%s-R%d" % (prof, ri),
                "network_profile": prof, "construct": d["construct"], "realization_index": ri, "omnet_seed": seed,
                "omnet_version": p["omnet_version"], "inet_tag": p["inet_tag"], "inet_commit": p["inet_commit"],
                "ned_hash": p["ned"], "ini_hash": p["ini"], "ini_name": p["ini_name"], "base_ini_hash": p["base_ini"],
                "positions_hash": p["positions"], "raw_sca_hash": p["raw_sca"], "raw_rt_hash": p["raw_rt"],
                "normalized_trace_hash": p["normalized_trace"], "trace_id": d["trace_id"],
                "characterization": _characterize(d["trace_dir"], prof),
                "provenance_version": PROVENANCE_VERSION,
            })
    return rows


def build_contexts(realizations):
    ctx = []
    for r in realizations:
        for phase in PHASES:
            ctx.append({
                "scenario_context_id": "%s-%s-R%d" % (r["network_profile"], _PHASE_ID[phase], r["realization_index"]),
                "network_realization_id": r["network_realization_id"],
                "network_profile": r["network_profile"], "mission_phase": phase,
                "waypoint_progress": R1B._WAYPOINT_BY_PHASE[phase],
                "trace_id": r["trace_id"], "normalized_trace_hash": r["normalized_trace_hash"],
                "initial_md_states": {m: "OPERATIONAL" for m in MISSION_MDS},
                "initial_swarm": {"n": len(MISSION_MDS), "k_required": MISSION_K, "capable": len(MISSION_MDS),
                                  "meets_requirement": True},
                "initial_attacker_opportunity": {"controlled_contact_alias": "UAV-A", "autonomous_phase_start": 1},
                "t0_valid": True, "candidate": True, "scientific_frozen": False,
            })
    return ctx


def diversity_audit(realizations):
    """Prove the two realizations of each profile are genuinely distinct (§13)."""
    audit = {}
    by = {}
    for r in realizations:
        by.setdefault(r["network_profile"], []).append(r)
    for prof, rs in by.items():
        h = [x["normalized_trace_hash"] for x in rs]
        audit[prof] = {"seeds": [x["omnet_seed"] for x in rs], "normalized_hashes": h,
                       "distinct": len(set(h)) == len(h),
                       "characterizations": [x["characterization"] for x in rs]}
    return audit


def write_all(force=False):
    OUT.mkdir(parents=True, exist_ok=True)
    reals = build_realizations(force=force)
    ctx = build_contexts(reals)
    audit = diversity_audit(reals)
    (OUT / "network_realizations.json").write_text(json.dumps(
        {"provenance_version": PROVENANCE_VERSION, "registered_seeds": list(REGISTERED_SEEDS),
         "distinct_network_realizations": len(reals), "realizations": reals}, indent=1) + "\n")
    (OUT / "scenario_contexts.json").write_text(json.dumps(
        {"provenance_version": PROVENANCE_VERSION, "distinct_network_realizations": len(reals),
         "scenario_contexts": len(ctx), "note": "24 contexts = 8 realizations x 3 mission phases (phases share a trace)",
         "contexts": ctx}, indent=1) + "\n")
    (OUT / "diversity_audit.json").write_text(json.dumps(audit, indent=1) + "\n")
    return {"realizations": len(reals), "contexts": len(ctx),
            "all_pairs_distinct": all(v["distinct"] for v in audit.values())}


def load_realizations():
    p = OUT / "network_realizations.json"
    return json.loads(p.read_text())["realizations"] if p.exists() else []


def load_contexts():
    p = OUT / "scenario_contexts.json"
    return json.loads(p.read_text())["contexts"] if p.exists() else []


if __name__ == "__main__":
    print(json.dumps(write_all(force="--force" in sys.argv), indent=1))
